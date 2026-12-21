#!/usr/bin/env python3
"""Catat versi model OCR di MLflow Model Registry beserta sumber, lisensi, dan checksum berkas bobot.

PaddleOCR bukan flavor bawaan MLflow, jadi yang diregistrasi adalah pyfunc "manifest" (metadata + checksum),
bukan bobot model. Bobot tetap berada di image Docker (tag image memuat versi model dan git SHA).
  python mlops/register_model.py --uri http://localhost:5000 --model-dir ~/.paddleocr --version ppocrv4-latin --alias staging
"""
import argparse, hashlib, pathlib

import mlflow, mlflow.pyfunc
from mlflow.tracking import MlflowClient


class Manifest(mlflow.pyfunc.PythonModel):
    def __init__(self, manifest):
        self.manifest = manifest

    def predict(self, context, model_input, params=None):
        return self.manifest


def sha256_dir(path):
    out = {}
    for p in sorted(pathlib.Path(path).expanduser().rglob("*")):
        if p.is_file() and p.suffix in {".pdiparams", ".pdmodel", ".yml", ".txt", ".json"}:
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            out[str(p.relative_to(pathlib.Path(path).expanduser()))] = h.hexdigest()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", required=True)
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--version", default="ppocrv4-latin")
    ap.add_argument("--name", default="receipt-ocr")
    ap.add_argument("--alias", default="staging", help="staging atau production")
    ap.add_argument("--eval-json", default=None, help="hasil evaluate.py untuk dicatat sebagai metrik")
    a = ap.parse_args()

    manifest = {"model": "PaddleOCR PP-OCRv4 (Latin)", "version": a.version, "source": "https://github.com/PaddlePaddle/PaddleOCR",
                "license": "Apache-2.0", "checksums": sha256_dir(a.model_dir)}
    if not manifest["checksums"]:
        raise SystemExit(f"Tidak ada berkas model di {a.model_dir}")
    mlflow.set_tracking_uri(a.uri); mlflow.set_experiment("model-registry")
    with mlflow.start_run(run_name=f"register-{a.version}"):
        mlflow.log_params({"model_version": a.version, "n_files": len(manifest["checksums"])})
        if a.eval_json:
            import json
            s = json.loads(pathlib.Path(a.eval_json).read_text())["summary"]
            mlflow.log_metrics({k: v for k, v in s.items() if v is not None})
        mlflow.pyfunc.log_model("model", python_model=Manifest(manifest), registered_model_name=a.name)
    c = MlflowClient()
    latest = max(c.search_model_versions(f"name='{a.name}'"), key=lambda v: int(v.version))
    c.set_registered_model_alias(a.name, a.alias, latest.version)
    print(f"{a.name} v{latest.version} -> alias '{a.alias}'")


if __name__ == "__main__":
    main()
