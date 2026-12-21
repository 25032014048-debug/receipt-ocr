"""Load test via frontend/nginx -> backend-api -> ocr-service. Beban bertahap, durasi tetap per tahap.
  locust -f experiments/locustfile.py --headless --host http://localhost:8080 --csv experiments/results/x/locust
Atur lewat env: LOAD_USERS="1,2,4,6,8" STAGE_SECONDS=60 IMAGES_DIR=experiments/samples"""
import glob, os, random

from locust import HttpUser, LoadTestShape, between, task

DIR = os.getenv("IMAGES_DIR", "experiments/samples")
FILES = [(os.path.basename(p), open(p, "rb").read()) for p in sorted(glob.glob(f"{DIR}/*.jp*g") + glob.glob(f"{DIR}/*.png"))]
if not FILES:
    raise SystemExit(f"Tidak ada gambar di {DIR}. Jalankan: python experiments/make_sample_images.py")


class ReceiptUser(HttpUser):
    wait_time = between(0.5, 1.5)

    @task
    def ocr(self):
        name, data = random.choice(FILES)
        self.client.post("/api/ocr", files={"file": (name, data, "image/jpeg")}, name="/api/ocr")


class StepLoad(LoadTestShape):
    users = [int(x) for x in os.getenv("LOAD_USERS", "1,2,4,6,8").split(",")]
    stage = int(os.getenv("STAGE_SECONDS", "60"))

    def tick(self):
        i = int(self.get_run_time() // self.stage)
        return (self.users[i], max(self.users[i], 2)) if i < len(self.users) else None
