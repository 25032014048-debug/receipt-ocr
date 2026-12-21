# Model, evaluasi, dan dokumentasi dataset

## Dokumentasi model (syarat bukti AI nomor 1)
| Item | Isi |
|---|---|
| Model | PaddleOCR PP-OCRv4: deteksi teks + pengenalan teks aksara Latin (`lang="en"`), pretrained, tanpa training |
| Sumber | github.com/PaddlePaddle/PaddleOCR, paket `paddleocr==2.7.3` (lihat `app/ocr-service/requirements.txt`) |
| Lisensi | Apache-2.0 (menurut proposal; **verifikasi ulang** di repo upstream sebelum laporan) |
| Pembanding | EasyOCR 1.7.2 (JaidedAI), pretrained; juga Apache-2.0 menurut proposal |
| Checksum | dihitung saat build image (`/srv/model-checksums.txt`) dan dicatat ke MLflow Model Registry lewat `mlops/register_model.py` |
| Alasan | CPU-friendly, model kecil, aksara Latin, lisensi permisif, mudah dibungkus HTTP, ada pembanding |

Catatan: model Latin `en` tidak punya kamus Indonesia khusus. Huruf/angka nota Indonesia tetap Latin, tetapi akurasi pada
nota Indonesia **belum terbukti**. Itu yang diukur dataset lokal.

## Dataset
1. **SROIE (ICDAR 2019)**, bagian test. Unduh manual (tidak dimasukkan repo), taruh di `model/data/sroie_test/`.
   Nota SROIE berbahasa Inggris/Melayu dari Malaysia, bukan Indonesia: pakai sebagai pembanding standar, bukan bukti kinerja untuk UMKM.
   Syarat penggunaan dan ketersediaan label test perlu diverifikasi di situs kompetisi.
2. **Dataset lokal** 50 sampai 100 nota di `model/data/local/` (format di docstring `evaluate.py`).
   Pedoman: minta izin pemilik toko; samarkan nama pelanggan, nomor telepon, nomor kartu; variasikan kondisi (jelas, buram, miring, pudar);
   catat sumber dan tanggal pengambilan di `model/data/local/SOURCES.md`. Versi data dikelola DVC (`mlops/README.md`).

## Menjalankan evaluasi
```bash
pip install -r model/requirements.txt
python model/evaluate.py --dataset local --root model/data/local --engine paddle  --mlflow-uri http://localhost:5000 --run-name paddle-resize
python model/evaluate.py --dataset local --root model/data/local --engine easyocr --mlflow-uri http://localhost:5000 --run-name easyocr-resize
python model/evaluate.py --dataset local --root model/data/local --engine paddle --preprocess resize+contrast --mlflow-uri http://localhost:5000
python model/evaluate.py --dataset sroie --root model/data/sroie_test --engine paddle --mlflow-uri http://localhost:5000
```
Metrik: CER, WER (hanya bila ada teks acuan), exact match toko/tanggal/total, F1 token nama toko, F1 item, latensi p50/p95/p99.
Hasil JSON per gambar di `model/results/` untuk analisis kegagalan.
Uji unit: `python -m pytest model/tests app/backend-api/tests`.
