#!/usr/bin/env bash
# Demonstrasi self-healing: hapus satu pod ocr-service, Deployment membuat penggantinya otomatis.
set -euo pipefail
NS=${NS:-receipt-ocr}; APP=${1:-ocr-service}
kubectl -n "$NS" get pods -l app="$APP"
POD=$(kubectl -n "$NS" get pod -l app="$APP" -o jsonpath='{.items[0].metadata.name}')
echo ">>> menghapus pod $POD"; kubectl -n "$NS" delete pod "$POD" --wait=false
sleep 2; kubectl -n "$NS" get pods -l app="$APP"
kubectl -n "$NS" wait --for=condition=ready pod -l app="$APP" --timeout=300s
echo ">>> pod pengganti siap:"; kubectl -n "$NS" get pods -l app="$APP"
