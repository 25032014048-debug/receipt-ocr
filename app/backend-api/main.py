"""backend-api: menerima unggahan nota, memanggil ocr-service, mengekstrak field, menyimpan riwayat."""
import csv, io, logging, os, secrets, time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Column, DateTime, Float, Integer, String, create_engine, func, text
from sqlalchemy.orm import declarative_base, sessionmaker

from receipt_parser import parse_receipt

OCR_URL = os.getenv("OCR_URL", "http://localhost:8001")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./receipts.db")
MAX_SIDE = int(os.getenv("MAX_SIDE", "1600"))
MAX_UPLOAD = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024
OCR_TIMEOUT = float(os.getenv("OCR_TIMEOUT", "60"))
LOW_CONF = float(os.getenv("LOW_CONF", "0.85"))
API_TOKEN = os.getenv("API_TOKEN", "")
log = logging.getLogger("backend-api")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()


class Receipt(Base):
    __tablename__ = "receipts"
    id = Column(Integer, primary_key=True)
    store = Column(String(200), default="")
    date = Column(String(10), nullable=True)
    total = Column(Float, nullable=True)
    items = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def as_dict(self):
        return {"id": self.id, "store": self.store, "date": self.date, "total": self.total,
                "items": self.items or [], "created_at": self.created_at.isoformat() if self.created_at else None}


class Item(BaseModel):
    name: str = Field(max_length=200)
    qty: float = 1
    price: float = 0


class ReceiptIn(BaseModel):
    store: str = Field("", max_length=200)
    date: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    total: float | None = None
    items: list[Item] = []


REQS = Counter("http_requests_total", "Jumlah request HTTP", ["method", "path", "status"])
LAT = Histogram("http_request_duration_seconds", "Latensi request HTTP", ["method", "path"],
                buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 8, 13, 21, 34, 60))
OCR_UP = Histogram("ocr_upstream_duration_seconds", "Latensi panggilan ke ocr-service",
                   buckets=(0.25, 0.5, 1, 2, 3, 5, 8, 13, 21, 34, 60))
OCR_ERR = Counter("ocr_upstream_errors_total", "Error panggilan ke ocr-service")


@asynccontextmanager
async def lifespan(app):
    for attempt in range(30):                       # tunggu database siap
        try:
            Base.metadata.create_all(engine); break
        except Exception as e:                      # noqa: BLE001
            log.warning("DB belum siap (%s), coba lagi", e); time.sleep(2)
    else:
        raise RuntimeError("database tidak tersedia")
    app.state.http = httpx.AsyncClient(timeout=OCR_TIMEOUT)
    yield
    await app.state.http.aclose()


app = FastAPI(title="receipt-ocr backend-api", lifespan=lifespan)
SKIP_METRICS = {"/healthz", "/readyz", "/metrics"}


@app.middleware("http")
async def api_auth_mw(request: Request, call_next):
    if API_TOKEN and request.url.path.startswith("/api/"):
        supplied = request.headers.get("authorization", "")
        expected = f"Bearer {API_TOKEN}"
        if not secrets.compare_digest(supplied, expected):
            return Response(status_code=401, content="Unauthorized")
    return await call_next(request)


@app.middleware("http")
async def metrics_mw(request: Request, call_next):
    t0, status = time.perf_counter(), 500
    try:
        resp = await call_next(request)
        status = resp.status_code
        return resp
    finally:
        route = request.scope.get("route")
        path = route.path if route else "unmatched"
        if path not in SKIP_METRICS:
            REQS.labels(request.method, path, str(status)).inc()
            LAT.labels(request.method, path).observe(time.perf_counter() - t0)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception as e:                          # noqa: BLE001
        raise HTTPException(503, f"database belum siap: {e}")
    return {"status": "ready"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def deskew(img):
    """Koreksi kemiringan kecil: pilih sudut dengan profil baris paling tajam."""
    g = ImageOps.invert(img.convert("L"))
    g.thumbnail((600, 600))
    def score(a):
        col = g.rotate(a, resample=Image.BILINEAR).resize((1, g.height), Image.BOX)
        return ImageStat.Stat(col).var[0]
    best = max(range(-8, 9), key=score)
    if best and score(best) > score(0) * 1.15:
        return img.rotate(best, resample=Image.BICUBIC, expand=True, fillcolor="white")
    return img


def prepare(data: bytes) -> tuple[bytes, int, int]:
    """Validasi, putar sesuai EXIF, kecilkan sisi terpanjang ke MAX_SIDE, simpan sebagai JPEG."""
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "File bukan gambar JPG/PNG yang valid.")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    img = deskew(img)
    out = io.BytesIO(); img.save(out, "JPEG", quality=90)
    return out.getvalue(), img.width, img.height


@app.post("/api/ocr")
async def ocr(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, f"Ukuran file maksimal {MAX_UPLOAD // 1024 // 1024} MB.")
    jpg, w, h = await run_in_threadpool(prepare, data)
    t0 = time.perf_counter()
    try:
        r = await request.app.state.http.post(f"{OCR_URL}/ocr", files={"file": ("receipt.jpg", jpg, "image/jpeg")})
        r.raise_for_status()
    except httpx.HTTPError as e:
        OCR_ERR.inc()
        raise HTTPException(502, f"ocr-service gagal: {e.__class__.__name__}")
    finally:
        OCR_UP.observe(time.perf_counter() - t0)
    payload = r.json()
    parsed = await run_in_threadpool(parse_receipt, payload["lines"], LOW_CONF)
    parsed["image"] = {"width": w, "height": h}
    parsed["ocr"] = {k: payload.get(k) for k in ("engine", "model_version", "inference_ms")}
    return parsed


@app.post("/api/receipts", status_code=201)
def create_receipt(body: ReceiptIn):
    with Session() as s:
        r = Receipt(store=body.store, date=body.date, total=body.total, items=[i.model_dump() for i in body.items])
        s.add(r); s.commit()
        return r.as_dict()


@app.get("/api/receipts")
def list_receipts():
    with Session() as s:
        return [r.as_dict() for r in s.query(Receipt).order_by(Receipt.id.desc()).limit(500)]


@app.get("/api/receipts/export.csv")
def export_csv():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "tanggal", "toko", "item", "qty", "harga", "total_nota"])
    with Session() as s:
        for r in s.query(Receipt).order_by(Receipt.id):
            for it in (r.items or [{}]):
                w.writerow([r.id, r.date or "", r.store, it.get("name", ""), it.get("qty", ""), it.get("price", ""), r.total if r.total is not None else ""])
    return StreamingResponse(iter(["\ufeff" + buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="rekap-nota.csv"'})


@app.get("/api/receipts/{rid}")
def get_receipt(rid: int):
    with Session() as s:
        r = s.get(Receipt, rid)
        if not r:
            raise HTTPException(404, "Nota tidak ditemukan.")
        return r.as_dict()


@app.delete("/api/receipts/{rid}", status_code=204)
def delete_receipt(rid: int):
    with Session() as s:
        r = s.get(Receipt, rid)
        if not r:
            raise HTTPException(404, "Nota tidak ditemukan.")
        s.delete(r); s.commit()
