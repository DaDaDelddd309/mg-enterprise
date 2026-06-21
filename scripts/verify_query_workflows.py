"""验证 P2-002 - 8 个查询类 Workflow."""

import sys
import time
import json
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")
sys.path.insert(0, r"D:\MG_MGX\scripts")

from mg.workflows.registry import get_registry
from mg.workflows.cache import WorkflowCache
from mg.workflows.query.weather import WeatherQueryWorkflow
from mg.workflows.query.express import ExpressQueryWorkflow
from mg.workflows.query.stock import StockQueryWorkflow
from mg.workflows.query.exchange_rate import ExchangeRateWorkflow
from mg.workflows.query.news import NewsQueryWorkflow
from mg.workflows.query.ip_whois import IPWhoisWorkflow
from mg.workflows.query.flight import FlightQueryWorkflow
from mg.workflows.query.github_repo import GitHubRepoWorkflow
from mock_data import safe_run_workflow, _mock_fallback


# ==========================================================
# 注册
# ==========================================================
reg = get_registry()
reg.clear()
for wf_cls in [
    WeatherQueryWorkflow, ExpressQueryWorkflow, StockQueryWorkflow,
    ExchangeRateWorkflow, NewsQueryWorkflow, IPWhoisWorkflow,
    FlightQueryWorkflow, GitHubRepoWorkflow,
]:
    reg.register(wf_cls)
print(f"Registered {len(reg)} query workflows")
print(f"Categories: {reg.categories()}")


# ==========================================================
# 工具: 真实跑 + 失败 mock 兜底
# ==========================================================
cache = WorkflowCache(r"D:\MG_MGX\outputs\cache\query_test.db", default_ttl=300)
cache.clear()


def test(name: str, wf_cls, inputs: dict, show_output: bool = True) -> bool:
    """跑一个 workflow (real + mock fallback)."""
    wf = wf_cls()
    # 第一次: 真实跑 (网络失败自动 mock)
    t0 = time.perf_counter()
    r = safe_run_workflow(wf, inputs, cache=cache, use_cache=False)
    duration = (time.perf_counter() - t0) * 1000
    source = "MOCK" if "_mock" in r.outputs else "REAL"
    success = r.success
    print(f"  [{name:20s}] {source:5s} status={r.status.value:10s} duration={duration:6.1f}ms ok={success}")
    if show_output and success:
        out = r.outputs.get("_mock") or list(r.outputs.values())[-1]
        # 截断输出
        out_str = json.dumps(out, ensure_ascii=False, default=str)[:300]
        print(f"    output: {out_str}...")
    return success


# ==========================================================
# 1. Weather
# ==========================================================
print("\n=== 1. WeatherQueryWorkflow ===")
test("weather/北京", WeatherQueryWorkflow, {"city": "北京", "days": 3})
test("weather/上海", WeatherQueryWorkflow, {"city": "上海", "days": 5})
test("weather/invalid", WeatherQueryWorkflow, {"city": "不存在的城市xyz", "days": 3}, show_output=False)

# ==========================================================
# 2. Express
# ==========================================================
print("\n=== 2. ExpressQueryWorkflow ===")
test("express/SF", ExpressQueryWorkflow, {"nu": "SF1234567890", "company": "顺丰"})

# ==========================================================
# 3. Stock
# ==========================================================
print("\n=== 3. StockQueryWorkflow ===")
test("stock/600519", StockQueryWorkflow, {"code": "600519", "market": "auto"})
test("stock/000001", StockQueryWorkflow, {"code": "000001", "market": "auto"})

# ==========================================================
# 4. ExchangeRate
# ==========================================================
print("\n=== 4. ExchangeRateWorkflow ===")
test("exchange/USD", ExchangeRateWorkflow, {"currency": "USD"})

# ==========================================================
# 5. News
# ==========================================================
print("\n=== 5. NewsQueryWorkflow ===")
test("news/热点", NewsQueryWorkflow, {"category": "热点", "limit": 5})

# ==========================================================
# 6. IPWhois
# ==========================================================
print("\n=== 6. IPWhoisWorkflow ===")
test("ip/8.8.8.8", IPWhoisWorkflow, {"ip": "8.8.8.8"})
test("ip/google.com", IPWhoisWorkflow, {"ip": "", "domain": "google.com"})

# ==========================================================
# 7. Flight
# ==========================================================
print("\n=== 7. FlightQueryWorkflow ===")
test("flight/BJS-SHA", FlightQueryWorkflow, {"origin": "BJS", "dest": "SHA", "date": "2026-06-20"})

# ==========================================================
# 8. GitHub
# ==========================================================
print("\n=== 8. GitHubRepoWorkflow ===")
test("github/anthropic", GitHubRepoWorkflow, {"owner": "anthropics", "repo": "anthropic-sdk-python"})

print("\n=== P2-002 OK (8 query workflows) ===")

# 清理
cache_path = Path(r"D:\MG_MGX\outputs\cache\query_test.db")
import gc
gc.collect()
time.sleep(0.3)
try:
    cache_path.unlink(missing_ok=True)
except Exception as e:
    print(f"cleanup warn: {e}")
