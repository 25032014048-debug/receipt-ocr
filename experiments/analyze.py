#!/usr/bin/env python3
"""Gabungkan hasil Locust + metrik Prometheus per skenario -> summary.csv/.md + grafik; opsional log ke MLflow.
  kubectl -n receipt-ocr port-forward svc/prometheus 9090:9090 &
  python experiments/analyze.py --prom http://localhost:9090 [--mlflow-uri http://localhost:5000]"""
import argparse, json, pathlib

import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests

SEL = 'namespace="receipt-ocr",pod=~"ocr-service.*",container="ocr-service"'


def prom(base, q, t):
    try:
        r = requests.get(f"{base}/api/v1/query", params={"query": q, "time": t}, timeout=10).json()["data"]["result"]
        return float(r[0]["value"][1]) if r else float("nan")
    except Exception:                                        # noqa: BLE001
        return float("nan")


ap = argparse.ArgumentParser()
ap.add_argument("--results", default="experiments/results")
ap.add_argument("--prom", default=None)
ap.add_argument("--mlflow-uri", default=None)
a = ap.parse_args()
R = pathlib.Path(a.results)
rows = []
for w in sorted(R.glob("*/run*/window.json")):
    win = json.loads(w.read_text()); d = w.parent
    st = pd.read_csv(d / "locust_stats.csv"); agg = st[st["Name"] == "Aggregated"].iloc[0]
    dur = int(win["t1"] - win["t0"]); t1 = win["t1"]
    row = {"skenario": win["scenario"], "run": win["run"], "p50_ms": agg["50%"], "p95_ms": agg["95%"], "p99_ms": agg["99%"],
           "rps": agg["Requests/s"], "requests": agg["Request Count"], "failures": agg["Failure Count"],
           "error_rate": agg["Failure Count"] / max(agg["Request Count"], 1), "restarts": win["restarts"]}
    if a.prom:
        row["cpu_avg_cores"] = prom(a.prom, f"sum(rate(container_cpu_usage_seconds_total{{{SEL}}}[{dur}s]))", t1)
        row["mem_max_MiB"] = prom(a.prom, f"max(max_over_time(container_memory_working_set_bytes{{{SEL}}}[{dur}s]))", t1) / 2**20
        row["throttle_ratio"] = prom(a.prom, f"sum(increase(container_cpu_cfs_throttled_periods_total{{{SEL}}}[{dur}s])) / sum(increase(container_cpu_cfs_periods_total{{{SEL}}}[{dur}s]))", t1)
        row["oom_events"] = prom(a.prom, f"sum(increase(container_oom_events_total{{{SEL}}}[{dur}s]))", t1)
    rows.append(row)
if not rows:
    raise SystemExit(f"Tidak ada hasil di {R}/<skenario>/run*/")
df = pd.DataFrame(rows); df.to_csv(R / "summary_runs.csv", index=False)
order = [s for s in ("under", "under_cpu", "right", "over") if s in set(df["skenario"])]
g = df.groupby("skenario").agg(["mean", "std"]).reindex(order)
g.to_csv(R / "summary.csv")
(R / "summary.md").write_text(df.groupby("skenario").mean(numeric_only=True).reindex(order).round(3).to_markdown())
print(df.groupby("skenario").mean(numeric_only=True).reindex(order).round(3).to_string())

for cols, title, fn in ((["p50_ms", "p95_ms", "p99_ms"], "Latensi per skenario (ms, rerata 3 run, bar = std)", "latency.png"),
                        (["throttle_ratio", "error_rate"], "Rasio throttling dan error per skenario", "throttle_error.png")):
    cols = [c for c in cols if c in df.columns]
    if not cols:
        continue
    ax = g[[(c, "mean") for c in cols]].droplevel(1, axis=1).plot.bar(yerr=[g[(c, "std")].values for c in cols], figsize=(7, 4), capsize=3)
    ax.set_title(title); ax.set_xlabel("skenario"); plt.xticks(rotation=0); plt.tight_layout(); plt.savefig(R / fn, dpi=150); plt.close()

if a.mlflow_uri:
    import mlflow
    mlflow.set_tracking_uri(a.mlflow_uri); mlflow.set_experiment("resource-management")
    for r in rows:
        with mlflow.start_run(run_name=f"{r['skenario']}-run{r['run']}"):
            mlflow.log_param("skenario", r["skenario"])
            mlflow.log_metrics({k: v for k, v in r.items() if isinstance(v, (int, float)) and v == v and k not in ("run",)})
    for f in ("summary.csv", "summary.md", "latency.png", "throttle_error.png"):
        if (R / f).exists():
            with mlflow.start_run(run_name="ringkasan"):
                mlflow.log_artifact(str(R / f))
print("grafik & tabel di", R)
