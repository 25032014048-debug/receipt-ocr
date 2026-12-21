#!/usr/bin/env bash
# Uji H3: HPA aktif, beban tinggi konstan; catat jumlah replika dan kondisi HPA tiap 5 dtk. Pakai resource skenario "right".
set -euo pipefail
NS=${NS:-receipt-ocr}; BASE=${BASE:-http://localhost:8080}; OUT=experiments/results/hpa; mkdir -p "$OUT"
read -r CR MR CL ML < <(python3 -c "import json;d=json.load(open('experiments/results/scenarios.json'))['right'];print(d['cpu_request_m'],d['mem_request_mi'],d['cpu_limit_m'],d['mem_limit_mi'])")
kubectl -n "$NS" set resources deploy/ocr-service -c ocr-service --requests=cpu=${CR}m,memory=${MR}Mi --limits=cpu=${CL}m,memory=${ML}Mi
kubectl -n "$NS" scale deploy/ocr-service --replicas=1; kubectl -n "$NS" rollout status deploy/ocr-service --timeout=300s
kubectl apply -f k8s/31-ocr-hpa.yaml
echo "waktu,replika_siap,replika_diinginkan,cpu_util" > "$OUT/replicas.csv"
( while true; do
    echo "$(date +%s),$(kubectl -n $NS get deploy ocr-service -o jsonpath='{.status.readyReplicas}'),$(kubectl -n $NS get hpa ocr-service -o jsonpath='{.status.desiredReplicas}'),$(kubectl -n $NS get hpa ocr-service -o jsonpath='{.status.currentMetrics[0].resource.current.averageUtilization}')" >> "$OUT/replicas.csv"; sleep 5
  done ) & POLL=$!
trap 'kill $POLL 2>/dev/null' EXIT
LOAD_USERS=${LOAD_USERS:-"12,12,12,12,12"} STAGE_SECONDS=${STAGE_SECONDS:-90} \
  locust -f experiments/locustfile.py --headless --host "$BASE" --csv "$OUT/locust" --csv-full-history --exit-code-on-error 0 --only-summary
sleep 150   # amati scale-down
