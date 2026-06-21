"""QA-R2-3 并发压测 - 主动找崩塌点."""

import sys
import time
import threading
import gc
import psutil
sys.path.insert(0, r"D:\MG_MGX")


def section(name: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {name}")
    print("=" * 60)


# 触发所有 workflow 自动注册
import mg.workflows.query.weather
import mg.workflows.query.express
import mg.workflows.query.stock
import mg.workflows.query.exchange_rate
import mg.workflows.query.news
import mg.workflows.query.ip_whois
import mg.workflows.query.flight
import mg.workflows.query.github_repo

from mg.workflows.registry import WorkflowRegistry
reg = WorkflowRegistry()


# ==========================================================
section("1. 50 workflow 同时执行 (ThreadPool)")

import concurrent.futures
import traceback

def run_wf(name: str) -> dict:
    cls = reg.get(name)
    if cls is None:
        return {"name": name, "ok": False, "err": "not in registry"}
    try:
        inst = cls()
        # 构造最小 inputs
        schema = getattr(inst, "input_schema", None)
        inputs: dict = {}
        if schema is not None and hasattr(schema, "model_fields"):
            for fname, finfo in schema.model_fields.items():
                if finfo.default is not None:
                    inputs[fname] = finfo.default
                elif fname in ("city", "text", "url", "query"):
                    inputs[fname] = "北京"
        result = inst.run(inputs)
        return {
            "name": name,
            "ok": result.status.value in ("success", "cached", "partial"),
            "status": result.status.value,
            "took_ms": result.duration_ms,
        }
    except Exception as e:
        return {"name": name, "ok": False, "err": f"{type(e).__name__}: {e}"[:100]}

# 选 18 个真注册的 workflow 并发
wf_names = list(reg.list_all().keys())[:18]
t0 = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=18) as ex:
    futures = [ex.submit(run_wf, n) for n in wf_names]
    results = [f.result() for f in concurrent.futures.as_completed(futures)]
dt = time.time() - t0
ok = sum(1 for r in results if r.get("ok"))
print(f"  18 并发执行: {dt:.2f}s, 成功 {ok}/{len(results)}")
for r in results:
    s = r.get("status") or r.get("err", "?")
    print(f"    {r['name']:20s} {s}")


# ==========================================================
section("2. 200 个并发 task (ThreadPool stress)")

tasks = []
for i in range(200):
    name = wf_names[i % len(wf_names)]
    tasks.append(name)
t0 = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=20) as ex:
    futures = [ex.submit(run_wf, n) for n in tasks]
    results = [f.result(timeout=30) for f in concurrent.futures.as_completed(futures)]
dt = time.time() - t0
ok = sum(1 for r in results if r.get("ok"))
print(f"  200 并发 task: {dt:.2f}s, 成功 {ok}/{len(results)}")


# ==========================================================
section("3. StreamWriter 200 线程 stress (修复后回归)")

from mg.utils import StreamWriter
sw = StreamWriter(console=None, buffer_size=100)
errors = []
def writer(i: int) -> None:
    try:
        for _ in range(50):
            sw.write(f"[{i}]")
        sw.close()
    except Exception as e:
        errors.append(e)
threads = [threading.Thread(target=writer, args=(i,)) for i in range(200)]
t0 = time.time()
for t in threads: t.start()
for t in threads: t.join()
dt = time.time() - t0
print(f"  200 thread x 50 write + close: {dt:.2f}s, errors={len(errors)}")
print(f"  stats: {sw.stats}")


# ==========================================================
section("4. TTLCache 并发 (200 线程 set/get)")

from mg.utils import TTLCache
cache = TTLCache(max_size=1000, ttl_seconds=60.0)
def cache_stress(i: int) -> None:
    for j in range(100):
        cache.set(f"k_{i}_{j}", j)
        cache.get(f"k_{i}_{j}")
threads = [threading.Thread(target=cache_stress, args=(i,)) for i in range(200)]
t0 = time.time()
for t in threads: t.start()
for t in threads: t.join()
dt = time.time() - t0
print(f"  200 thread x 100 set+get: {dt:.2f}s")
print(f"  stats: {cache.stats()}")


# ==========================================================
section("5. IntentParser 100 并发 (锁安全)")

from mg.secretary import IntentParser
p = IntentParser()
queries = [f"北京 {kw} 怎么 {i}" for i, kw in enumerate(["天气", "新闻", "汇率", "机票", "股票"] * 20)]
errors = []
def parse_one(q: str) -> None:
    try:
        p.parse(q)
    except Exception as e:
        errors.append((q, e))
threads = [threading.Thread(target=parse_one, args=(q,)) for q in queries]
t0 = time.time()
for t in threads: t.start()
for t in threads: t.join()
dt = time.time() - t0
print(f"  100 thread parse: {dt:.2f}s, errors={len(errors)}")


# ==========================================================
section("6. WorkflowCache 并发 (200 线程同时查)")

from mg.workflows.cache import WorkflowCache
try:
    cache = WorkflowCache()
    def cache_query(i: int) -> None:
        try:
            cache.get(f"key_{i}")
        except Exception as e:
            errors.append(e)
    threads = [threading.Thread(target=cache_query, args=(i,)) for i in range(200)]
    t0 = time.time()
    for t in threads: t.start()
    for t in threads: t.join()
    dt = time.time() - t0
    print(f"  200 thread cache query: {dt:.2f}s")
    print(f"  stats: {cache.stats() if hasattr(cache, 'stats') else 'N/A'}")
except Exception as e:
    print(f"  [ERR] {e}")


# ==========================================================
section("7. GUI 模拟 2000 tick (mock)")

# 不开 textual, 测 MGApp 后台任务逻辑
from mg.gui.app import MGApp
import asyncio

async def _gui_stress() -> None:
    app = MGApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        # 模拟 2000 次后台刷新
        t0 = time.time()
        for _ in range(200):
            await pilot.pause(0.01)  # 0.01s 间隔
            app._refresh_header()
            app._refresh_workspace()
        dt = time.time() - t0
        print(f"  200 ticks * (header+workspace refresh): {dt:.2f}s")
        # 切 9 个视图各 5 次
        for v in ["tasks", "workflows", "skeletons", "personas", "operators", "detective", "monitor", "history", "settings"]:
            for _ in range(5):
                app._load_view(v)
        print(f"  9 视图 x 5 切换: done")
        print(f"  total elapsed: {time.time() - t0:.2f}s")

try:
    asyncio.run(asyncio.wait_for(_gui_stress(), timeout=30))
except Exception as e:
    print(f"  [ERR] {e}")


# ==========================================================
section("8. 进程内存监控")

proc = psutil.Process()
mem = proc.memory_info().rss / 1024 / 1024
gc.collect()
mem_after_gc = proc.memory_info().rss / 1024 / 1024
print(f"  进程内存: {mem:.1f}MB")
print(f"  gc.collect() 后: {mem_after_gc:.1f}MB")
print(f"  线程数: {proc.num_threads()}")


print("\n" + "=" * 60)
print("QA-R2-3 done")
print("=" * 60)
