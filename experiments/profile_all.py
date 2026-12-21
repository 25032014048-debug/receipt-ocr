#!/usr/bin/env python3
"""requests/limits SEMUA container dari pengukuran `kubectl top` selama beban.
ocr-service memakai experiments/results/scenarios.json (skenario right) dari profile.py."""
import argparse, json, pathlib, re, subprocess, time

ap = argparse.ArgumentParser()
ap.add_argument("--apply", action="store_true")
ap.add_argument("--seconds", type=int, default=300)
a = ap.parse_args()
R = pathlib.Path("experiments/results"); R.mkdir(parents=True, exist_ok=True)
load = subprocess.Popen(["locust", "-f", "experiments/locustfile.py", "--headless", "--host", "http://localhost:8080",
                         "--only-summary", "--exit-code-on-error", "0"])
data, end = {}, time.time() + a.seconds
while time.time() < end:
    # aktivitas pendukung agar mlflow/prometheus/grafana ikut terbebani: buka UI-nya selama profiling
    out = subprocess.run("kubectl -n receipt-ocr top pod --containers --no-headers".split(), capture_output=True, text=True).stdout
    for line in out.splitlines():
        _, c, cpu, mem = line.split()
        data.setdefault(c, []).append((int(cpu.rstrip("m")), int(mem.rstrip("Mi"))))
    time.sleep(15)
load.terminate()
res = {}
for c, v in data.items():
    cpu = sorted(x for x, _ in v); mem = max(y for _, y in v)
    p50, p95 = cpu[len(cpu) // 2], cpu[int(len(cpu) * .95)]
    res[c] = {"cpu_request_m": max(p50, 10), "cpu_limit_m": max(int(p95 * 1.5), 100),
              "mem_request_mi": mem, "mem_limit_mi": int(mem * 1.4), "samples": len(v)}
sj = R / "scenarios.json"
if sj.exists():
    res["ocr-service"] = json.loads(sj.read_text())["right"]
(R / "resources_all.json").write_text(json.dumps(res, indent=2))
print(json.dumps(res, indent=2))
if a.apply:
    for f in pathlib.Path("k8s").glob("*.yaml"):
        s = f.read_text()
        for c, r in res.items():
            new = (f"resources: {{ requests: {{ cpu: {r['cpu_request_m']}m, memory: {r['mem_request_mi']}Mi }}, "
                   f"limits: {{ cpu: {r['cpu_limit_m']}m, memory: {r['mem_limit_mi']}Mi }} }}")
            s = re.sub(rf"(- name: {c}\n(?:(?!- name: {c}\n)[\s\S])*?)resources: \{{.*\}}", lambda m: m[1] + new, s, count=1)
        f.write_text(s)
