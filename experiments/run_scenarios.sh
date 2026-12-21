#!/usr/bin/env bash
# Load test 3 skenario resource ocr-service (HPA dinonaktifkan), 3 kali ulangan tiap skenario.
# Prasyarat: make profile (membuat results/scenarios.json), cluster berjalan, `kubectl port-forward svc/frontend 8080:80` aktif.
set -euo pipefail
NS=${NS:-receipt-ocr}; BASE=${BASE:-http://localhost:8080}; REPEATS=${REPEATS:-3}; SCEN=${SCEN:-"under under_cpu right over"}
R=experiments/results; SJ=$R/scenarios.json
[ -f "$SJ" ] || { echo "Jalankan profiling dulu (make profile)"; exit 1; }
restarts() { kubectl -n "$NS" get pods -l app=ocr-service -o jsonpath='{range .items[*]}{.status.containerStatuses[0].restartCount}{"\n"}{end}' | awk '{s+=$1} END{print s+0}'; }
python3 - "$SJ" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
# under_cpu: CPU kurang, memori cukup, agar H1 (throttling) terukur terpisah dari OOM
d["under_cpu"]={**d["right"],"cpu_request_m":d["under"]["cpu_request_m"],"cpu_limit_m":d["under"]["cpu_limit_m"]}
json.dump(d,open(sys.argv[1],"w"),indent=2)
PY
kubectl -n "$NS" delete hpa ocr-service --ignore-not-found
for s in $SCEN; do
  read -r CR MR CL ML < <(python3 -c "import json;d=json.load(open('$SJ'))['$s'];print(d['cpu_request_m'],d['mem_request_mi'],d['cpu_limit_m'],d['mem_limit_mi'])")
  echo "=== skenario $s: cpu ${CR}m/${CL}m  mem ${MR}Mi/${ML}Mi ==="
  kubectl -n "$NS" set resources deploy/ocr-service -c ocr-service --requests=cpu=${CR}m,memory=${MR}Mi --limits=cpu=${CL}m,memory=${ML}Mi
  if ! kubectl -n "$NS" rollout status deploy/ocr-service --timeout=300s; then
    mkdir -p "$R/$s"    # simpan bukti OOMKilled, lanjut ke skenario berikutnya
    kubectl -n "$NS" describe pods -l app=ocr-service > "$R/$s/GAGAL_describe.txt"
    kubectl -n "$NS" get pods -l app=ocr-service -o json > "$R/$s/GAGAL_pods.json"
    continue
  fi
  for r in $(seq 1 "$REPEATS"); do
    out=$R/$s/run$r; mkdir -p "$out"; sleep 20
    rc0=$(restarts); t0=$(date +%s)
    locust -f experiments/locustfile.py --headless --host "$BASE" --csv "$out/locust" --exit-code-on-error 0 --only-summary
    t1=$(date +%s); rc1=$(restarts)
    printf '{"scenario":"%s","run":%s,"t0":%s,"t1":%s,"restarts":%s}\n' "$s" "$r" "$t0" "$t1" "$((rc1-rc0))" > "$out/window.json"
    kubectl -n "$NS" get pods -l app=ocr-service -o json > "$out/pods.json"
  done
done
echo "Selesai. Analisis: python experiments/analyze.py"
