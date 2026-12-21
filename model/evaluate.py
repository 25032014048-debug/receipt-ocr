#!/usr/bin/env python3
"""Evaluasi OCR + ekstraksi field pada data uji (SROIE atau dataset lokal), log ke MLflow.

Contoh:
  python model/evaluate.py --dataset local --root model/data/local --engine paddle --mlflow-uri http://localhost:5000
  python model/evaluate.py --dataset sroie --root model/data/sroie_test --engine easyocr --limit 100
  python model/evaluate.py --dataset local --root model/data/local --engine http --url http://localhost:8001

Format dataset lokal : <root>/images/<nama>.jpg|png  +  <root>/labels/<nama>.json
  {"store": "...", "date": "YYYY-MM-DD", "total": 43000, "items": [{"name": "...", "qty": 1, "price": 5000}], "text": "(opsional) teks penuh"}
Format SROIE         : gambar *.jpg + label *.txt (JSON entitas: company/date/total) + box *.txt (x1,y1,...,y4,teks);
                       dicari rekursif di <root> berdasarkan nama file, sehingga tata letak folder bebas.
"""
import argparse, io, json, pathlib, statistics, sys, time

import numpy as np
from PIL import Image, ImageOps

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend-api"))
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from metrics import cer, exact_amount, exact_text, items_f1, percentile, token_f1, wer  # noqa: E402
from receipt_parser import group_rows, parse_amount, parse_date, parse_receipt  # noqa: E402

IMG_EXT = {".jpg", ".jpeg", ".png"}


def load_local(root):
    root = pathlib.Path(root)
    out = []
    for img in sorted((root / "images").iterdir()):
        lab = root / "labels" / f"{img.stem}.json"
        if img.suffix.lower() in IMG_EXT and lab.exists():
            out.append((img, json.loads(lab.read_text(encoding="utf-8"))))
    return out


def load_sroie(root):
    root = pathlib.Path(root)
    ent, box, imgs = {}, {}, {}
    for p in root.rglob("*"):
        if p.suffix.lower() in IMG_EXT:
            imgs[p.stem] = p
        elif p.suffix.lower() == ".txt":
            txt = p.read_text(encoding="utf-8", errors="ignore")
            try:
                ent[p.stem] = json.loads(txt)
            except json.JSONDecodeError:
                box[p.stem] = "\n".join(",".join(l.split(",")[8:]) for l in txt.splitlines() if l.count(",") >= 8)
    out = []
    for stem, img in sorted(imgs.items()):
        if stem in ent:
            e = ent[stem]
            out.append((img, {"store": e.get("company", ""), "date": parse_date(e.get("date", "")) or "",
                              "total": parse_amount(e.get("total", "")), "items": None, "text": box.get(stem)}))
    return out


def make_engine(name, url):
    if name == "paddle":
        from paddleocr import PaddleOCR
        ocr = PaddleOCR(use_angle_cls=True, lang="en", ocr_version="PP-OCRv4", use_gpu=False, show_log=False,
                        det_model_dir=__import__("os").getenv("DET_MODEL_DIR"))
        def run(img):
            res = ocr.ocr(np.asarray(img)[:, :, ::-1], cls=True)
            return [{"text": t, "score": float(s), "box": b} for b, (t, s) in (res[0] or [])]
    elif name == "easyocr":
        import easyocr
        reader = easyocr.Reader(["en"], gpu=False)
        def run(img):
            return [{"text": t, "score": float(s), "box": [list(map(float, p)) for p in b]} for b, t, s in reader.readtext(np.asarray(img))]
    elif name == "http":
        import requests
        def run(img):
            buf = io.BytesIO(); img.save(buf, "JPEG", quality=90)
            r = requests.post(f"{url}/ocr", files={"file": ("r.jpg", buf.getvalue(), "image/jpeg")}, timeout=120)
            r.raise_for_status()
            return r.json()["lines"]
    else:
        raise SystemExit(f"engine tidak dikenal: {name}")
    return run


def preprocess(img, mode, max_side):
    img = ImageOps.exif_transpose(img).convert("RGB")
    if mode != "none":
        img.thumbnail((max_side, max_side))
    if mode == "resize+contrast":
        img = ImageOps.autocontrast(img, cutoff=1)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=["local", "sroie"], required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--engine", choices=["paddle", "easyocr", "http"], default="paddle")
    ap.add_argument("--url", default="http://localhost:8001")
    ap.add_argument("--preprocess", choices=["none", "resize", "resize+contrast"], default="resize")
    ap.add_argument("--max-side", type=int, default=1600)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--mlflow-uri", default=None)
    ap.add_argument("--experiment", default="ocr-evaluation")
    ap.add_argument("--run-name", default=None)
    ap.add_argument("--model-version", default="ppocrv4-latin")
    a = ap.parse_args()

    data = (load_local if a.dataset == "local" else load_sroie)(a.root)
    if a.limit:
        data = data[: a.limit]
    if not data:
        raise SystemExit("Tidak ada pasangan gambar+label ditemukan. Periksa --root dan format dataset.")
    run = make_engine(a.engine, a.url)

    per, lat = [], []
    for img_path, gt in data:
        img = preprocess(Image.open(img_path), a.preprocess, a.max_side)
        t0 = time.perf_counter(); lines = run(img); dt = time.perf_counter() - t0
        lat.append(dt)
        parsed = parse_receipt(lines)["fields"]
        rec = {"image": img_path.name, "latency_s": dt,
               "store_exact": exact_text(gt.get("store", ""), parsed["store"]["value"]),
               "store_f1": token_f1(gt.get("store", ""), parsed["store"]["value"]),
               "date_exact": bool(gt.get("date")) and gt["date"] == parsed["date"]["value"],
               "total_exact": exact_amount(gt.get("total"), parsed["total"]["value"]),
               "date_gt": bool(gt.get("date")), "date_pred": bool(parsed["date"]["value"]),
               "total_gt": gt.get("total") is not None, "total_pred": parsed["total"]["value"] is not None}
        if gt.get("items") is not None:
            rec["items_f1"] = items_f1(gt["items"], parsed["items"])
        if gt.get("text"):
            hyp = "\n".join(r["text"] for r in group_rows(lines))
            rec["cer"], rec["wer"] = cer(gt["text"], hyp), wer(gt["text"], hyp)
        per.append(rec)

    def avg(k):
        v = [float(r[k]) for r in per if k in r]
        return statistics.mean(v) if v else None
    summary = {"n_images": len(per),
               **{k: avg(k) for k in ("cer", "wer", "store_exact", "store_f1", "date_exact", "total_exact", "items_f1")},
               "latency_p50_s": percentile(lat, 50), "latency_p95_s": percentile(lat, 95), "latency_p99_s": percentile(lat, 99)}
    for k, pred in (("date", "date_pred"), ("total", "total_pred")):
        tp = sum(r[f"{k}_exact"] for r in per)
        n_pred = sum(r[pred] for r in per)
        n_gt = sum(r[f"{k}_gt"] for r in per)
        summary[f"{k}_f1"] = 2 * tp / (n_pred + n_gt) if n_pred + n_gt else None
    params = {"dataset": a.dataset, "engine": a.engine, "preprocess": a.preprocess, "max_side": a.max_side, "model_version": a.model_version}
    result = {"params": params, "summary": summary, "per_image": per}
    out = pathlib.Path(a.out or ROOT / "model" / "results" / f"{a.engine}_{a.dataset}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2))

    if a.mlflow_uri:
        import mlflow
        mlflow.set_tracking_uri(a.mlflow_uri); mlflow.set_experiment(a.experiment)
        with mlflow.start_run(run_name=a.run_name or f"{a.engine}-{a.dataset}"):
            mlflow.log_params(params)
            mlflow.log_metrics({k: v for k, v in summary.items() if v is not None})
            mlflow.log_artifact(str(out))


if __name__ == "__main__":
    main()
