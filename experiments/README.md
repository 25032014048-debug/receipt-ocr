# Eksperimen resource management

Urutan (semua angka requests/limits HARUS berasal dari langkah 2, bukan tebakan; lihat syarat A.3 UAS):

1. `make samples` atau taruh foto nota asli di `experiments/samples/` (nama `s_*.jpg`, `m_*.jpg`, `l_*.jpg` untuk kecil/sedang/besar).
2. Profiling: pasang ocr-service **dengan limit CPU longgar** (mis. 4 core), `kubectl -n receipt-ocr port-forward svc/ocr-service 8001:8001`,
   lalu `make profile` -> `results/profile.json`, `results/scenarios.json` (under/right/over). Salin skenario `right` ke `k8s/30-ocr-service.yaml`.
3. `kubectl -n receipt-ocr port-forward svc/frontend 8080:80` dan `... svc/prometheus 9090:9090`, lalu `make scenarios`
   (3 skenario x 3 ulangan, HPA dimatikan). Simpan bukti OS per skenario: `./experiments/cgroup_inspect.sh | tee results/cgroup_<skenario>.txt`.
4. `make hpa-test` (H3, HPA aktif) lalu `python experiments/analyze.py --prom http://localhost:9090 --mlflow-uri http://localhost:5000`.
5. Tutup aplikasi lain selama pengukuran; catat spesifikasi mesin dan kondisi di `results/CATATAN.md`.

Pertanyaan yang harus bisa dijawab dari data (bahan bab Analisis Sistem Operasi): berapa rasio `nr_throttled/nr_periods` per skenario dan
bagaimana kaitannya dengan p95/p99; di memori berapa `memory.events` mencatat `oom_kill`; apa isi `cpu.max` dan `memory.max` pod
dibanding `requests/limits` di manifest; namespace apa saja yang dipisahkan (`/proc/self/ns`).
