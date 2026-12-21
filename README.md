# Catat Nota: OCR nota/struk untuk UMKM (UAS Sistem Operasi 2026/2027, Kelompok 2)

Aplikasi web yang membaca foto nota dengan model OCR **self-hosted** (PaddleOCR PP-OCRv4), mengekstrak toko/tanggal/item/total,
lalu pengguna mengoreksi, menyimpan, dan mengekspor CSV. Dijalankan sebagai beberapa service di Docker dan Kubernetes.
Detail masalah, model, dan rencana eksperimen: lembar jawab proposal (`docs/`).

## Struktur (template UAS B.1)
| Folder | Isi |
|---|---|
| `app/frontend` | React + Vite, disajikan Nginx non-root |
| `app/backend-api` | FastAPI: unggah, panggil OCR, parser field, PostgreSQL, ekspor CSV, `/metrics` |
| `app/ocr-service` | FastAPI + PaddleOCR: `/ocr`, `/healthz`, `/readyz`, `/metrics` |
| `model` | evaluasi (CER/WER/F1/latensi), dokumentasi model & dataset |
| `docker` | Dockerfile per service (multi-stage, non-root), `docker-compose.yml`, Prometheus/Grafana |
| `k8s` | Manifest (Deployment, Service, ConfigMap/Secret, PVC, probe, HPA), skrip self-healing & smoke test |
| `mlops` | registrasi model MLflow, panduan DVC |
| `experiments` | profiling, load test Locust, skenario resource, analisis, inspeksi cgroup |
| `docs` | arsitektur, kerangka bab Analisis OS (taruh laporan dan slide di sini) |
| `.github/workflows` | CI/CD opsional |

## Jalankan lokal (Docker Compose)
```bash
cp docker/.env.example docker/.env   # isi password, REGISTRY
make up                              # build + jalankan; build image OCR butuh internet (unduh bobot model)
# Aplikasi http://localhost:8080  | MLflow :5000 | Prometheus :9090 | Grafana lewat /grafana/ di aplikasi (atau :3000)
pip install pillow && make smoke     # smoke test
```
Tanpa model (uji alur saja): `OCR_ENGINE=stub` di `docker/.env` (keluaran OCR contoh).

## Pakai UI Streamlit dengan OCR lokal (tanpa hosting berbayar)
Streamlit Community Cloud hanya meng-host UI; ia tidak bisa mengakses Docker di komputer Anda melalui `localhost`. Untuk memakai OCR Paddle tanpa biaya hosting, jalankan Compose di komputer yang sama dengan Streamlit:

```bash
cp docker/.env.example docker/.env   # isi password lokal, set OCR_ENGINE=paddle
make up                              # tunggu ocr-service siap
source .venv/bin/activate
pip install -r requirements.txt
set -lx BACKEND_API_URL http://localhost:8080
set -lx BACKEND_API_TOKEN (grep '^API_TOKEN=' docker/.env | cut -d= -f2-)
streamlit run app.py --server.port 8502
```

Buka `http://localhost:8502`. `localhost:8080` adalah frontend Docker yang meneruskan request ke backend API. URL ini hanya berlaku di komputer Anda; jangan masukkan ke Secrets Streamlit Cloud. Untuk UI publik dengan OCR, backend Paddle dan database juga harus di-host pada server yang menyediakan CPU/RAM cukup.

## Deploy UI ke Streamlit Community Cloud
UI Streamlit ada di `app.py`. Deploy repository ini ke [share.streamlit.io](https://share.streamlit.io), pilih branch dan file utama `app.py`; dependency dibaca dari `requirements.txt` di root.

Streamlit Cloud hanya menjalankan UI. Untuk demo gratis, backend dapat tetap berjalan di komputer lokal dan dibuka sementara dengan Cloudflare Quick Tunnel. Quick Tunnel tidak butuh akun/domain, tetapi URL berubah setiap kali tunnel berhenti dan komputer harus tetap menyala. Backend dilindungi Bearer token; jangan bagikan token.

Pastikan `API_TOKEN` di `docker/.env` berisi nilai acak kuat (buat dengan `openssl rand -hex 32`), lalu rebuild API bila nilainya berubah. Jalankan tunnel:

```bash
cloudflared tunnel --no-autoupdate --url http://localhost:8080
```

Salin URL `https://....trycloudflare.com` dari terminal. Di **App settings → Secrets** Streamlit Cloud, isi kedua nilai berikut (pakai URL tunnel dan nilai `API_TOKEN` yang sama dengan `docker/.env`):

```toml
BACKEND_API_URL = "https://nama-tunnel.trycloudflare.com"
BACKEND_API_TOKEN = "token-yang-sama-dengan-API_TOKEN"
```

URL tunnel diarahkan ke frontend Docker pada port 8080, yang meneruskan `/api` ke backend-api. Jangan menaruh token di URL atau source code. Jika tunnel berhenti/restart, salin URL baru ke Secrets dan restart app Streamlit. Untuk menjalankan UI lokal, atur `BACKEND_API_URL=http://localhost:8080` dan `BACKEND_API_TOKEN` ke nilai dari `docker/.env` sebelum `streamlit run app.py`.

## Kubernetes (minikube)
```bash
make minikube-start                       # driver docker + metrics-server
make build OWNER=<user-github>            # atau make push (docker login ghcr.io; paket public)
make load-images OWNER=<user-github>      # bila tidak memakai registry
POSTGRES_PASSWORD=... GRAFANA_ADMIN_PASSWORD=... make secrets
make deploy OWNER=<user-github>
kubectl -n receipt-ocr get pods,svc,hpa   # demonstrasi status cluster
make selfheal                             # demonstrasi self-healing
```

## Peta syarat UAS -> bukti
| Syarat | Bukti di repo | Perintah demonstrasi |
|---|---|---|
| AI: model pretrained self-hosted, dokumentasi, inferensi & evaluasi, hasil uji | `app/ocr-service`, `model/README.md`, `model/evaluate.py` | `python model/evaluate.py ...` |
| Docker: multi-stage, non-root, tanpa secret, compose, registry, ukuran image | `docker/*.Dockerfile`, `docker-compose.yml` | `make up`, `make push`, `make size` |
| Kubernetes: >= 3 service, Deployment+Service+ConfigMap/Secret, probe, HPA, self-healing | `k8s/` | `kubectl get ...`, `make selfheal` |
| MLOps: tracking, versioning model+data, deployment berulang, monitoring | MLflow, DVC, `Makefile`, Grafana | UI MLflow, `make deploy`, dashboard |
| Resource management: requests/limits dari profiling, load test 2-3 konfigurasi, p95/p99, CPU/mem, throttling/OOM | `experiments/` | `make profile scenarios analyze` |
| Analisis OS >= 3 konsep dengan data | `docs/ANALISIS_OS.md`, `experiments/cgroup_inspect.sh` | `./experiments/cgroup_inspect.sh` |

## Yang belum teruji dan harus Anda verifikasi (jujur)
- Build image `ocr-service` (PaddleOCR 2.7.3 + PaddlePaddle 2.6.2, Python 3.10) dan inferensi PP-OCRv4 **belum dijalankan** oleh pembuat repo; hanya alur dengan `OCR_ENGINE=stub` yang diuji.
  Image ini kemungkinan besar besar (beberapa ratus MB hingga > 1 GB): catat ukurannya.
- Seluruh Dockerfile, compose, manifest K8s, dan Makefile belum dijalankan di Docker/minikube (hanya sintaks YAML/bash dan logika skrip dicek).
- Akurasi parser pada nota nyata belum diukur; heuristik dasar diuji pada contoh sintetis.
- Dashboard Grafana: panel CPU/memori/throttling memakai label Kubernetes, jadi kosong pada compose (cAdvisor compose memakai label lain).

## Deviasi kecil dari proposal (catat di laporan akhir, aturan C.2)
1. `backend-api` tidak membawa PaddleOCR (di proposal tertulis "FastAPI, PaddleOCR"): inferensi hanya di `ocr-service`, sesuai alur data proposal.
2. MLflow menyimpan eksperimen evaluasi dan hasil load test (`analyze.py --mlflow-uri`), sedangkan metrik container (CPU/memori/throttling) dikumpulkan Prometheus lewat cAdvisor; proposal menulis MLflow mengumpulkan metrik container.
3. Halaman monitoring admin menyematkan Grafana (viewer anonim) dan **belum memakai autentikasi**.
4. Model registry mencatat manifest (metadata + checksum), bukan bobot, karena PaddleOCR bukan flavor MLflow.

## Lisensi
MIT (`LICENSE`). Model & library pihak ketiga memiliki lisensinya sendiri (lihat `model/README.md`).
