"""ocr-service: PaddleOCR (PP-OCRv4, aksara Latin) self-hosted sebagai service inferensi.
Endpoint: POST /ocr, GET /healthz, GET /readyz, GET /metrics.
OCR_ENGINE=stub memakai keluaran contoh (untuk uji alur tanpa model)."""
import io, logging, os, threading, time

import numpy as np
from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from PIL import Image, ImageOps
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

ENGINE = os.getenv("OCR_ENGINE", "paddle")
CONCURRENCY = int(os.getenv("OCR_CONCURRENCY", "1"))     # inferensi paralel per pod
CPU_THREADS = int(os.getenv("OCR_CPU_THREADS", "4"))     # thread BLAS/Paddle; > limit CPU => throttling
MODEL_VERSION = os.getenv("MODEL_VERSION", "ppocrv4-latin")
log = logging.getLogger("ocr-service")
state = {"run": None, "ready": False, "error": None}
sem = threading.BoundedSemaphore(CONCURRENCY)

B = (0.1, 0.25, 0.5, 1, 2, 3, 5, 8, 13, 21, 34, 60)
REQ = Counter("ocr_requests_total", "Jumlah request OCR", ["status"])
DUR = Histogram("ocr_request_duration_seconds", "Latensi request OCR (termasuk antre)", buckets=B)
INF = Histogram("ocr_inference_seconds", "Waktu inferensi saja", buckets=B)
INFLIGHT = Gauge("ocr_inflight_requests", "Request OCR yang sedang diproses/antre")


def stub_engine():
    rows = [("WARUNG BU SITI", 20), ("Jl. Merdeka No. 5", 50), ("05/03/2024 14:33", 80), ("NASI GORENG 2 x 15.000 30.000", 120),
            ("ES TEH 5.000", 150), ("SUBTOTAL 35.000", 190), ("TOTAL 35.000", 220), ("TUNAI 50.000", 250)]
    def run(_arr):
        return [{"text": t, "score": 0.95, "box": [[10, y], [400, y], [400, y + 20], [10, y + 20]]} for t, y in rows]
    return run


def paddle_engine():
    from paddleocr import PaddleOCR
    ocr = PaddleOCR(use_angle_cls=True, lang="en", ocr_version="PP-OCRv4", use_gpu=False,
                    show_log=False, cpu_threads=CPU_THREADS, enable_mkldnn=False,
                    det_model_dir=os.getenv("DET_MODEL_DIR", os.path.expanduser("~/.paddleocr/ch_PP-OCRv4_det_infer")))
    def run(arr_rgb):
        res = ocr.ocr(arr_rgb[:, :, ::-1], cls=True)       # Paddle/cv2 memakai BGR
        out = []
        for box, (txt, score) in (res[0] or []):
            out.append({"text": txt, "score": float(score), "box": [[float(x), float(y)] for x, y in box]})
        return out
    return run


def load():
    try:
        run = stub_engine() if ENGINE == "stub" else paddle_engine()
        run(np.full((64, 256, 3), 255, dtype=np.uint8))     # warm-up
        state["run"], state["ready"] = run, True
        log.info("model siap (engine=%s)", ENGINE)
    except Exception as e:                                   # noqa: BLE001
        state["error"] = str(e); log.exception("gagal memuat model")


app = FastAPI(title="receipt-ocr ocr-service")


@app.on_event("startup")
def startup():
    threading.Thread(target=load, daemon=True).start()       # /healthz langsung hidup; /readyz menunggu model


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    if not state["ready"]:
        raise HTTPException(503, state["error"] or "model sedang dimuat")
    return {"status": "ready"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/ocr")
def ocr(file: UploadFile = File(...)):
    if not state["ready"]:
        REQ.labels("503").inc(); raise HTTPException(503, "model belum siap")
    t0 = time.perf_counter()
    INFLIGHT.inc()
    try:
        try:
            img = ImageOps.exif_transpose(Image.open(io.BytesIO(file.file.read()))).convert("RGB")
        except Exception:                                    # noqa: BLE001
            REQ.labels("400").inc(); raise HTTPException(400, "gambar tidak valid")
        arr = np.asarray(img)
        with sem:
            t1 = time.perf_counter()
            lines = state["run"](arr)
            inf = time.perf_counter() - t1
        INF.observe(inf)
        REQ.labels("200").inc()
        return {"lines": lines, "width": img.width, "height": img.height, "engine": ENGINE,
                "model_version": MODEL_VERSION, "inference_ms": round(inf * 1000, 1)}
    except HTTPException:
        raise
    except Exception:                                        # noqa: BLE001
        REQ.labels("500").inc(); log.exception("inferensi gagal"); raise HTTPException(500, "inferensi gagal")
    finally:
        INFLIGHT.dec(); DUR.observe(time.perf_counter() - t0)
