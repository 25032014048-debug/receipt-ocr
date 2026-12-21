#!/usr/bin/env python3
"""Hasilkan docker/grafana/receipt-ocr.json. Panel CPU/memori/throttling memakai label Kubernetes (namespace, pod)."""
import json, pathlib

NS = 'namespace="receipt-ocr",pod=~"ocr-service.*",container="ocr-service"'
PANELS = [
    ("Request per detik (backend-api)", "reqps", [('sum(rate(http_requests_total{job="backend-api"}[1m])) by (path)', "{{path}}")]),
    ("Latensi /api/ocr p95 & p99 (backend)", "s", [
        ('histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{job="backend-api",path="/api/ocr"}[1m])) by (le))', "p95"),
        ('histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket{job="backend-api",path="/api/ocr"}[1m])) by (le))', "p99")]),
    ("Latensi ocr-service p95 & p99 (termasuk antre)", "s", [
        ('histogram_quantile(0.95, sum(rate(ocr_request_duration_seconds_bucket[1m])) by (le))', "p95"),
        ('histogram_quantile(0.99, sum(rate(ocr_request_duration_seconds_bucket[1m])) by (le))', "p99")]),
    ("Tingkat error (5xx / total, backend)", "percentunit", [
        ('sum(rate(http_requests_total{job="backend-api",status=~"5.."}[1m])) / sum(rate(http_requests_total{job="backend-api"}[1m]))', "error rate")]),
    ("CPU ocr-service (core)", "short", [(f"sum(rate(container_cpu_usage_seconds_total{{{NS}}}[1m])) by (pod)", "{{pod}}")]),
    ("Memori working set ocr-service", "bytes", [(f"sum(container_memory_working_set_bytes{{{NS}}}) by (pod)", "{{pod}}")]),
    ("Rasio CPU throttling ocr-service", "percentunit", [
        (f"sum(rate(container_cpu_cfs_throttled_periods_total{{{NS}}}[1m])) / sum(rate(container_cpu_cfs_periods_total{{{NS}}}[1m]))", "throttled / periods")]),
    ("OOM kill & restart ocr-service", "short", [
        (f"sum(increase(container_oom_events_total{{{NS}}}[5m]))", "oom (5m)"),
        ('count(up{job="ocr-service"} == 1)', "replika aktif")]),
]
panels = []
for i, (title, unit, targets) in enumerate(PANELS):
    panels.append({"id": i + 1, "title": title, "type": "timeseries", "datasource": {"type": "prometheus", "uid": "prometheus"},
                   "gridPos": {"h": 8, "w": 12, "x": 12 * (i % 2), "y": 8 * (i // 2)},
                   "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
                   "targets": [{"refId": chr(65 + j), "expr": e, "legendFormat": l} for j, (e, l) in enumerate(targets)]})
dash = {"uid": "receipt-ocr", "title": "receipt-ocr", "schemaVersion": 39, "version": 1, "refresh": "10s",
        "time": {"from": "now-30m", "to": "now"}, "panels": panels}
out = pathlib.Path(__file__).resolve().parents[1] / "docker" / "grafana" / "receipt-ocr.json"
out.write_text(json.dumps(dash, indent=2)); print("ditulis", out)
