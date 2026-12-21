# Arsitektur sistem

```mermaid
flowchart LR
  U[Pemilik UMKM\nbrowser] -->|HTTP| F[frontend\nReact + Nginx :8080]
  F -->|/api| B[backend-api\nFastAPI :8000]
  F -->|/grafana| G[grafana :3000]
  B -->|POST /ocr| O[ocr-service\nPaddleOCR PP-OCRv4 :8001\nHPA]
  B -->|SQL| P[(postgres)]
  P2[prometheus] -.scrape /metrics.-> B
  P2 -.scrape /metrics.-> O
  P2 -.scrape cadvisor.-> K[kubelet / cAdvisor]
  G --> P2
  E[model/evaluate.py\nexperiments/analyze.py] -->|log| M[mlflow\ntracking + registry]
```
Render ke PNG untuk laporan (mis. mermaid.live) atau pakai gambar dari proposal.

## Alur data
1. Pengguna unggah foto di frontend. 2. Frontend kirim ke `POST /api/ocr` (backend-api).
3. backend-api validasi, putar sesuai EXIF, kecilkan (sisi terpanjang <= 1600 px), kirim ke ocr-service.
4. ocr-service: deteksi + pengenalan teks, kembalikan teks, kotak, skor. 5. backend-api ekstrak field (`receipt_parser.py`), tandai yang berkepercayaan rendah.
6. Pengguna koreksi, `POST /api/receipts` menyimpan ke PostgreSQL; `GET /api/receipts/export.csv` untuk rekap.

## Pemetaan layanan
| Service | Port | Probe | Metrik |
|---|---|---|---|
| frontend | 8080 | `/healthz` | - |
| backend-api | 8000 | `/healthz`, `/readyz` (cek DB) | `http_requests_total`, `http_request_duration_seconds`, `ocr_upstream_*` |
| ocr-service | 8001 | `/healthz`, `/readyz` (model termuat) | `ocr_requests_total`, `ocr_request_duration_seconds`, `ocr_inference_seconds`, proses CPU/RSS |
| postgres | 5432 | `pg_isready` | - |
| mlflow | 5000 | `/health` | - |
| prometheus / grafana | 9090 / 3000 | `/-/ready` / `/api/health` | cAdvisor: CPU, memori, throttling, OOM |
