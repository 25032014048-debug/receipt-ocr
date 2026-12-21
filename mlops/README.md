# MLOps: experiment tracking, versioning, deployment, monitoring

| Syarat UAS | Implementasi | Bukti |
|---|---|---|
| Experiment tracking | MLflow (service di cluster/compose), `model/evaluate.py --mlflow-uri` dan `experiments/analyze.py --mlflow-uri` | tangkapan layar UI MLflow (`:5000`) |
| Versioning data | DVC (`.dvc` di Git) | `git log` + `dvc status` |
| Versioning model | Model Registry (`register_model.py`, alias staging/production) + tag image `<versi-model>-<git-sha>` | UI MLflow, `docker images` |
| Deployment terdokumentasi | `Makefile` (build, push, deploy, test, loadtest) | README root |
| Monitoring | Prometheus + Grafana (`docker/grafana/receipt-ocr.json`) | dashboard |

## Setup DVC (sekali)
```bash
pip install "dvc[s3]"   # atau dvc saja bila remote berupa folder lokal
dvc init && git commit -m "init dvc"
dvc add model/data/local model/data/sroie_test
git add model/data/*.dvc model/data/.gitignore .dvc && git commit -m "versi data uji v1"
dvc remote add -d storage /path/ke/folder/bersama   # drive bersama/NAS/bucket; jangan commit data mentah ke Git
dvc push
```
Setiap perubahan dataset: `dvc add` ulang, commit file `.dvc`, `dvc push`. Pipeline evaluasi ada di `dvc.yaml` (`dvc repro`).

## Alur versi model
1. `python model/evaluate.py ... --mlflow-uri http://localhost:5000`
2. `python mlops/register_model.py --uri http://localhost:5000 --model-dir ~/.paddleocr --alias staging --eval-json model/results/paddle_local.json`
3. Setelah lolos target, pindahkan alias ke `production` (UI MLflow atau jalankan ulang dengan `--alias production`).
4. `make build push MODEL_VERSION=ppocrv4-latin` menghasilkan tag `ppocrv4-latin-<git-sha>`.
