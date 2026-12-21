#!/usr/bin/env python3
"""Profiling ocr-service pada 1/5/10 request bersamaan dan 3 ukuran gambar -> usulan requests/limits.

Mengukur CPU & RSS dari /metrics ocr-service (process_cpu_seconds_total, process_resident_memory_bytes), sampling tiap 0.5 dtk.
Jalankan dengan port-forward ke ocr-service (K8s) atau port 8001 (compose):
  kubectl -n receipt-ocr port-forward svc/ocr-service 8001:8001 &
  python experiments/profile.py --images experiments/samples
Jalankan pada pod TANPA limit CPU rendah (mis. limit 4 core) agar kebutuhan sebenarnya terukur, bukan kebutuhan yang sudah dipotong limit.
Catatan: RSS proses < working set cgroup (ada page cache, thread stack). Validasi dengan `kubectl top` / memory.current."""
import argparse, concurrent.futures as cf, glob, json, os, pathlib, re, statistics, threading, time

import requests

pct = lambda v, q: sorted(v)[min(len(v) - 1, int(len(v) * q / 100))] if v else float("nan")


def scrape(url):
    r = requests.get(f"{url}/metrics", timeout=(3, 10))
    r.raise_for_status()
    t = r.text
    g = lambda n: float(re.search(rf"^{n} ([0-9.e+]+)", t, re.M).group(1))
    return g("process_cpu_seconds_total"), g("process_resident_memory_bytes")


def run_cell(url, files, conc, reps):
    cpu_s, rss, stop = [], [], threading.Event()
    last = {}
    sample_errors = 0

    def sample():
        nonlocal sample_errors
        try:
            c1, m = scrape(url)
        except requests.RequestException:
            sample_errors += 1
            return
        t1 = time.time()
        if last:
            cpu_s.append((c1 - last["c"]) / max(t1 - last["t"], 1e-3))
        rss.append(m)
        last.update(c=c1, t=t1)

    def sampler():
        sample()
        while not stop.wait(0.5):
            sample()
    th = threading.Thread(target=sampler); th.start()
    lat, errs = [], 0

    def one(i):
        p = files[i % len(files)]
        t = time.perf_counter()
        try:
            r = requests.post(f"{url}/ocr", files={"file": (os.path.basename(p), open(p, "rb"), "image/jpeg")}, timeout=300)
            r.raise_for_status(); return time.perf_counter() - t, True
        except Exception:                                    # noqa: BLE001
            return time.perf_counter() - t, False
    with cf.ThreadPoolExecutor(conc) as ex:
        for dt, ok in ex.map(one, range(conc * reps)):
            lat.append(dt); errs += not ok
    stop.set(); th.join(); sample()      # sampel akhir menangkap sel yang lebih pendek dari 0,5 dtk
    return {"concurrency": conc, "n": len(lat), "errors": errs, "lat_p50": pct(lat, 50), "lat_p95": pct(lat, 95), "lat_p99": pct(lat, 99),
            "cpu_cores_p50": pct(cpu_s, 50), "cpu_cores_p95": pct(cpu_s, 95), "cpu_cores_max": max(cpu_s or [0]),
            "rss_peak_mib": max(rss or [0]) / 2**20, "cpu_samples": cpu_s}


def r50(x, step=50):
    return int(-(-x // step) * step)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8001")
    ap.add_argument("--images", default="experiments/samples")
    ap.add_argument("--concurrency", type=int, nargs="+", default=[1, 5, 10])
    ap.add_argument("--reps", type=int, default=6, help="request per worker per sel")
    ap.add_argument("--out", default="experiments/results")
    a = ap.parse_args()
    groups = {k: sorted(glob.glob(f"{a.images}/{k}_*.jp*g")) for k in "sml"}
    groups = {k: v for k, v in groups.items() if v} or {"all": sorted(glob.glob(f"{a.images}/*.jp*g") + glob.glob(f"{a.images}/*.png"))}
    cells = []
    requests.post(f"{a.url}/ocr", files={"file": open(next(iter(groups.values()))[0], "rb")}, timeout=300)   # warm-up
    for size, files in groups.items():
        for c in a.concurrency:
            cell = run_cell(a.url, files, c, a.reps); cell["size"] = size; cells.append(cell)
            print(f"{size:>3} conc={c:<2} p95={cell['lat_p95']:.2f}s cpu_p95={cell['cpu_cores_p95']:.2f} rss={cell['rss_peak_mib']:.0f}MiB err={cell['errors']}")
    active = [s for c in cells for s in c["cpu_samples"] if s > 0.05]
    if not active:
        raise SystemExit("Tidak ada sampel CPU aktif: beban terlalu singkat atau /metrics tidak terbaca. Perbanyak --reps atau pakai gambar nyata.")
    cpu_p50, cpu_p95 = pct(active, 50), pct(active, 95)
    rss_peak = max(c["rss_peak_mib"] for c in cells)
    cpu_p95_m = cpu_p95 * 1000
    scen = {
        "under": {"cpu_request_m": r50(cpu_p50 * 1000 * 0.5), "cpu_limit_m": r50(cpu_p95_m * 0.5), "mem_request_mi": int(rss_peak * 0.6), "mem_limit_mi": int(rss_peak * 0.8)},
        "right": {"cpu_request_m": r50(cpu_p50 * 1000), "cpu_limit_m": r50(cpu_p95_m * 1.15), "mem_request_mi": int(rss_peak), "mem_limit_mi": int(rss_peak * 1.3)},
        "over":  {"cpu_request_m": r50(cpu_p95_m * 1.15), "cpu_limit_m": r50(cpu_p95_m * 2.3), "mem_request_mi": int(rss_peak * 1.3), "mem_limit_mi": int(rss_peak * 2.6)},
    }
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for c in cells:
        c.pop("cpu_samples")
    (out / "profile.json").write_text(json.dumps({"cells": cells, "cpu_p50_cores": cpu_p50, "cpu_p95_cores": cpu_p95, "rss_peak_mib": rss_peak}, indent=2))
    (out / "scenarios.json").write_text(json.dumps(scen, indent=2))
    print(json.dumps(scen, indent=2))
    print("Skenario 'right' = nilai requests/limits untuk manifest K8s. Tulis angka & grafik profiling di laporan.")
