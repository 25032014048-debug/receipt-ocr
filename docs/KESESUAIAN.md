# Status terhadap UAS dan proposal (kode tersedia bukan berarti bukti tersedia)
| Syarat | Kode | Bukti yang masih harus dibuat |
|---|---|---|
| AI self-hosted + evaluasi | ada | benchmark PaddleOCR vs EasyOCR, SROIE + 50-100 nota lokal |
| Docker multi-stage non-root, compose | ada (image resmi dipakai untuk postgres/prometheus/grafana) | build, push GHCR, `make size` |
| K8s >=3 service, probe, HPA, self-healing | ada | `make deploy`, tangkapan kubectl, `make selfheal` |
| MLOps | ada | `make dvc-init`, run MLflow, registry, dashboard |
| requests/limits dari profiling | skrip ada; angka manifest MASIH SEMENTARA | `make profile`, `make profile-all`, `make scenarios analyze`, `make hpa-test` |
| Analisis OS >=3 konsep | kerangka | isi dari data |
| Laporan 6 bagian, slide, repo + akses dosen | belum | tim |

## Perubahan kecil terhadap proposal (catat di laporan, C.2)
- Inferensi hanya di ocr-service; backend-api tidak membawa PaddleOCR.
- Metrik container dikumpulkan Prometheus/cAdvisor, bukan MLflow.
- MLflow diisi skrip evaluasi/analisis, bukan oleh ocr-service (beda dengan panah di diagram).
- Prometheus tidak men-scrape frontend (beda dengan diagram).
- Tambahan skenario `under_cpu` untuk memisahkan efek CPU dari OOM.
- Detektor ch_PP-OCRv4 (multibahasa) + pengenal en_PP-OCRv4.
