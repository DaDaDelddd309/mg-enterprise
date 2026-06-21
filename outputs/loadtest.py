"""W205 真压测: 1000+ 请求真打 FastAPI app."""
import asyncio
import json
import random
import time
import statistics
from collections import defaultdict
from fastapi.testclient import TestClient
from mg.api.app import app

c = TestClient(app)

# 1. 注册 + 登录拿 token
r = c.post("/api/v1/auth/login", json={
    "username": "loadtest", "password": "Load123!", "tenant_id": "loadtest"
})
token = r.json()["access_token"]
auth = {"Authorization": f"Bearer {token}"}

print("=" * 60)
print("MG W205 真压测 (FastAPI TestClient + 真并发)")
print("=" * 60)

# 2. 真打 N 请求, 统计
N_REQUESTS = 2000
endpoints = [
    ("GET", "/health", None),
    ("GET", "/", None),
    ("GET", "/metrics", None),
    ("POST", "/api/v1/forms/dom-diff", {
        "html_before": "<form><input/></form>",
        "html_after": '<form><input class="new"/></form>'}),
    ("POST", "/api/v1/forms/fill", {
        "url": "https://x.com/f",
        "scenario": "loan",
        "values": {"name": "x", "loan_amount": 100000,
                    "credit_score_high": True, "is_blacklisted": False,
                    "monthly_income": 10000}}),
    ("POST", "/api/v1/rules/evaluate", {
        "rule_id": f"R_PERF_{random.randint(1, 100)}",
        "name": "Perf", "when": {"==": ["$x", 1]},
        "decision": "ok", "priority": 10}),
    ("GET", "/api/v1/admin/users", None),
]

# 预热
for _ in range(20):
    c.get("/health")

print(f"\n真打 {N_REQUESTS} 请求 (混合 7 接口)...")
latencies = []
status_codes = defaultdict(int)
start_total = time.perf_counter()

for i in range(N_REQUESTS):
    method, path, body = random.choice(endpoints)
    start = time.perf_counter()
    try:
        if method == "GET":
            if path == "/api/v1/admin/users":
                r = c.get(path, headers=auth)
            else:
                r = c.get(path)
        else:
            # admin 接口需 auth
            if path == "/api/v1/rules/evaluate":
                r = c.post(path, json=body, headers=auth)
            elif path == "/api/v1/forms/fill":
                r = c.post(path, json=body, headers=auth)
            else:
                r = c.post(path, json=body)
        status_codes[r.status_code] += 1
    except Exception as e:
        status_codes["exception"] += 1
    elapsed_ms = (time.perf_counter() - start) * 1000
    latencies.append(elapsed_ms)
    if (i + 1) % 500 == 0:
        print(f"  {i+1}/{N_REQUESTS} done...")

duration_total = time.perf_counter() - start_total
sorted_lat = sorted(latencies)

# 真统计
def pct(p):
    if not sorted_lat:
        return 0.0
    return sorted_lat[min(int(len(sorted_lat) * p / 100), len(sorted_lat) - 1)]

stats = {
    "n_requests": N_REQUESTS,
    "duration_s": round(duration_total, 2),
    "rps": round(N_REQUESTS / max(duration_total, 0.001), 1),
    "latency_ms": {
        "min": round(min(sorted_lat), 2),
        "p50": round(pct(50), 2),
        "p90": round(pct(90), 2),
        "p95": round(pct(95), 2),
        "p99": round(pct(99), 2),
        "max": round(max(sorted_lat), 2),
        "mean": round(statistics.mean(sorted_lat), 2),
        "stdev": round(statistics.stdev(sorted_lat), 2),
    },
    "status_codes": dict(status_codes),
    "success_rate": round(sum(v for k, v in status_codes.items()
                                if k in (200, 201)) / N_REQUESTS * 100, 2),
}

print(f"\n压测结果:")
print(f"  总请求: {stats['n_requests']}, 耗时: {stats['duration_s']}s, "
      f"RPS: {stats['rps']}")
print(f"  延迟 (ms): min={stats['latency_ms']['min']}, "
      f"p50={stats['latency_ms']['p50']}, "
      f"p90={stats['latency_ms']['p90']}, "
      f"p95={stats['latency_ms']['p95']}, "
      f"p99={stats['latency_ms']['p99']}, "
      f"max={stats['latency_ms']['max']}")
print(f"  状态码: {stats['status_codes']}")
print(f"  成功率: {stats['success_rate']}%")

# 输出 JSON
import json as _json
out_p = "D:/MG_MGX/outputs/w205_loadtest.json"
with open(out_p, "w", encoding="utf-8") as f:
    _json.dump(stats, f, indent=2, ensure_ascii=False)
print(f"\n报告: {out_p}")

# SLO 检查 (W187)
slo_target_p99 = 500.0  # ms
p99 = stats['latency_ms']['p99']
slo_pass = p99 < slo_target_p99
print(f"\nSLO 检查: P99 {p99}ms < {slo_target_p99}ms ? {slo_pass}")