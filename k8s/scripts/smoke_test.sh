#!/usr/bin/env bash
# Smoke test: health check + satu request OCR lewat frontend (nginx -> backend-api -> ocr-service).
# Compose: BASE=http://localhost:8080 | K8s: kubectl -n receipt-ocr port-forward svc/frontend 8080:80 (atau `minikube service frontend -n receipt-ocr --url`)
set -euo pipefail
BASE=${BASE:-http://localhost:8080}
IMG=${IMG:-/tmp/receipt-smoke.jpg}
[ -f "$IMG" ] || python3 "$(dirname "$0")/../../experiments/make_sample_images.py" --out "$(dirname "$IMG")/smoke" --n 1 --copy-to "$IMG"
echo "[1/3] frontend /healthz";  curl -fsS "$BASE/healthz"; echo
echo "[2/3] backend  /api/receipts"; curl -fsS "$BASE/api/receipts" >/dev/null && echo ok
echo "[3/3] OCR satu gambar";    curl -fsS -F "file=@$IMG" "$BASE/api/ocr" | python3 -c "import sys,json; d=json.load(sys.stdin); print('toko:', d['fields']['store']['value'], '| total:', d['fields']['total']['value'], '| item:', len(d['fields']['items']))"
echo "SMOKE TEST LULUS"
