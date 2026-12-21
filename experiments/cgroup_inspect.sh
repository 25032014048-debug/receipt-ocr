#!/usr/bin/env bash
# Bukti konsep OS: cgroup v2 (cpu.max, cpu.stat, memory.max, memory.events) dan namespaces dari dalam pod ocr-service.
# Jalankan SETIAP skenario lalu simpan keluarannya untuk bab Analisis Sistem Operasi:  ./experiments/cgroup_inspect.sh | tee experiments/results/cgroup_<skenario>.txt
set -euo pipefail
NS=${NS:-receipt-ocr}
POD=$(kubectl -n "$NS" get pod -l app=ocr-service -o jsonpath='{.items[0].metadata.name}')
echo "pod: $POD   waktu: $(date -Is)"
kubectl -n "$NS" get pod "$POD" -o jsonpath='{.spec.containers[0].resources}{"\n"}'
kubectl -n "$NS" exec "$POD" -- sh -c '
echo "--- versi cgroup (cgroup2fs = v2)"; stat -fc %T /sys/fs/cgroup
for f in cpu.max cpu.stat memory.max memory.current memory.peak memory.events pids.max; do echo "--- $f"; cat /sys/fs/cgroup/$f 2>/dev/null || echo "(tidak ada)"; done
echo "--- namespaces proses ini"; ls -l /proc/self/ns | awk "{print \$9,\$10,\$11}"
echo "--- PID 1 dan uid"; tr "\0" " " </proc/1/cmdline; echo; id'
echo "--- Catatan: cpu.max = <quota_us> <period_us>; nr_throttled/nr_periods = rasio throttling; memory.events oom_kill > 0 = OOM killer bekerja"
# Compose/Docker: docker inspect receipt-ocr-ocr-service-1 --format 'NanoCpus={{.HostConfig.NanoCpus}} Memory={{.HostConfig.Memory}} OOMKilled={{.State.OOMKilled}}'
