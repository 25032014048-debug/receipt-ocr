# Bab Analisis Sistem Operasi (kerangka; isi dengan DATA EKSPERIMEN ANDA)

Aturan UAS A.2: tiap konsep wajib dikaitkan dengan data hasil eksperimen kelompok. Jangan menulis angka sebelum eksperimen dijalankan.

## 1. Penjadwalan CPU (CFS) dan CPU throttling
- Teori singkat: `cpu.max` = `quota period` (cgroup v2); CFS bandwidth control menahan container saat kuota per period habis.
  Limit `500m` dengan period 100 ms = kuota 50 ms per 100 ms.
- Data: tabel `experiments/results/summary.md` (p95/p99 dan `throttle_ratio` per skenario), `cgroup_<skenario>.txt` (`cpu.max`, `nr_throttled`, `throttled_usec`).
- Dibahas: hubungan throttle_ratio dengan lonjakan p95/p99; mengapa `OCR_CPU_THREADS` > limit CPU memperburuk throttling (thread banyak menghabiskan kuota lebih cepat); mengapa `requests` memengaruhi `cpu.weight` (bagi-bagi saat rebutan) sedangkan `limits` memengaruhi `cpu.max`.
- Jawab dengan data: apakah H1 terbukti? berapa kali lipat p95 naik dari right ke under?

## 2. Manajemen memori dan OOM killer
- Teori: `memory.max`, `memory.high`, reclaim, `memory.events` (`oom`, `oom_kill`), status pod `OOMKilled` (exit code 137).
- Data: `memory.peak`/`memory.current` dari profiling per ukuran gambar dan konkurensi; kejadian `container_oom_events_total`, `restarts` di summary.
- Dibahas: pada limit berapa OOM terjadi; apakah pemicu utamanya resolusi gambar atau konkurensi (catatan: backend-api mengecilkan gambar sebelum ke ocr-service, sehingga H2 lebih tepat diuji dengan gambar besar langsung ke ocr-service, seperti `profile.py`).
- Jawab dengan data: apakah H2 terbukti, dan dengan margin berapa?

## 3. cgroups dan namespaces
- Teori: requests/limits K8s diterjemahkan runtime container menjadi `cpu.weight`, `cpu.max`, `memory.max`; isolasi proses lewat namespace `pid`, `mnt`, `net`, `uts`, `ipc`, `cgroup`.
- Data: `cgroup_inspect.sh` (nilai berkas cgroup dibandingkan dengan manifest, daftar `/proc/self/ns`, PID 1 di dalam container), `docker inspect` (NanoCpus, Memory) untuk compose.
- Dibahas: bukti bahwa limit di manifest = nilai di `/sys/fs/cgroup`; bukti bahwa PID 1 container bukan PID 1 host (pid namespace); apa yang dibagi (kernel) dan tidak dibagi antar container.

## 4. (Opsional) Proses dan sinyal
- Self-healing: `kubectl delete pod` mengirim SIGTERM lalu SIGKILL setelah grace period; Deployment membuat pod baru. Tangkap waktu pemulihan dari `selfheal_demo.sh`.

## Temuan, keterbatasan, ancaman validitas
Tulis jujur: spesifikasi laptop, proses lain yang berjalan, jumlah ulangan (3), sebaran (std), apa yang tidak bisa disimpulkan.
