"""QA-R2-2 边界条件攻击 - 主动找崩塌点."""

import sys
import time
sys.path.insert(0, r"D:\MG_MGX")


def section(name: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {name}")
    print("=" * 60)


# ==========================================================
section("1. Workflow input_schema 边界 (缺必填 / 类型错 / 极端值)")

# 触发所有 workflow 自动注册
import mg.workflows.query.weather
import mg.workflows.query.express
import mg.workflows.query.stock
import mg.workflows.query.exchange_rate
import mg.workflows.query.news
import mg.workflows.query.ip_whois
import mg.workflows.query.flight
import mg.workflows.query.github_repo
import mg.workflows.resource.wechat_article
import mg.workflows.resource.douyin
import mg.workflows.resource.xiaohongshu
import mg.workflows.auto.form_fill
import mg.workflows.auto.login
import mg.workflows.auto.web_screenshot
import mg.workflows.media.watermark
import mg.workflows.data.csv_stats
import mg.workflows.data.duplicate_finder
import mg.workflows.data.sqlite_query

from mg.workflows.registry import WorkflowRegistry
reg = WorkflowRegistry()
print(f"  [setup] workflows registered: {len(reg.list_all())}")

# 1.1 缺 city
print("\n  1.1 weather_query 缺 city 字段:")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({})  # 空 inputs
    print(f"    [OK] status={r.status} took={r.duration_ms}ms")
except Exception as e:
    print(f"    [RAISE] {type(e).__name__}: {e}")

# 1.2 city 为空
print("\n  1.2 weather_query city='' :")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({"city": ""})
    print(f"    [OK] status={r.status} took={r.duration_ms}ms")
except Exception as e:
    print(f"    [RAISE] {type(e).__name__}: {e}")

# 1.3 city 为 None
print("\n  1.3 weather_query city=None :")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({"city": None})
    print(f"    [OK] status={r.status} took={r.duration_ms}ms")
except Exception as e:
    print(f"    [RAISE] {type(e).__name__}: {e}")

# 1.4 city 超长 (10000 chars)
print("\n  1.4 weather_query city=10000 chars :")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({"city": "A" * 10000})
    print(f"    [OK] status={r.status} took={r.duration_ms}ms")
except Exception as e:
    print(f"    [RAISE] {type(e).__name__}: {e}")

# 1.5 days 越界
print("\n  1.5 weather_query days=999 :")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({"city": "北京", "days": 999})
    print(f"    [OK] status={r.status} took={r.duration_ms}ms")
except Exception as e:
    print(f"    [RAISE] {type(e).__name__}: {e}")

# 1.6 days 负数
print("\n  1.6 weather_query days=-5 :")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({"city": "北京", "days": -5})
    print(f"    [OK] status={r.status} took={r.duration_ms}ms")
except Exception as e:
    print(f"    [RAISE] {type(e).__name__}: {e}")

# 1.7 city 是 list/dict
print("\n  1.7 weather_query city=[1,2,3] :")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({"city": [1, 2, 3]})
    print(f"    [OK] status={r.status} took={r.duration_ms}ms")
except Exception as e:
    print(f"    [RAISE] {type(e).__name__}: {e}")


# ==========================================================
section("2. IntentParser 边界 (空 / 超长 / 特殊字符)")

from mg.secretary import IntentParser
p = IntentParser()

inputs = [
    ("empty", ""),
    ("whitespace", "   \n\t  "),
    ("100k chars", "A" * 100000),
    ("emoji", "\U0001F603\U0001F4A9\U0001F600"),
    ("SQL inject", "'; DROP TABLE users; --"),
    ("unicode", "\u4e2d\u6587 \u0420\u0443\u0441\u0441\u043a\u0438\u0439 \U0001F1E9\U0001F1EA"),
    ("control char", "test\x00\x01\x02\x03"),
    ("newlines", "line1\nline2\n\n\nline5"),
    ("url encoded", "%E5%8C%97%E4%BA%AC"),
]
for label, q in inputs:
    try:
        i = p.parse(q)
        print(f"  {label:20s}: category={i.category} action={i.action} conf={i.confidence:.2f}")
    except Exception as e:
        print(f"  {label:20s}: [RAISE] {type(e).__name__}: {e}")


# ==========================================================
section("3. TTLCache 边界")

from mg.utils import TTLCache

# 3.1 0 size
print("  3.1 max_size=0 :", end=" ")
try:
    c = TTLCache(max_size=0, ttl_seconds=10)
    c.set("k", "v")
    print(f"got={c.get('k')}")  # 应该 None
except Exception as e:
    print(f"[RAISE] {e}")

# 3.2 负 TTL
print("  3.2 ttl=-1 :", end=" ")
try:
    c = TTLCache(max_size=10, ttl_seconds=-1)
    c.set("k", "v")
    print(f"got={c.get('k')}")  # 应该 None
except Exception as e:
    print(f"[RAISE] {e}")

# 3.3 极端 key (1MB string)
print("  3.3 key 1MB string :", end=" ")
try:
    c = TTLCache(max_size=10, ttl_seconds=10)
    big = "x" * (1024 * 1024)
    c.set(big, "v")
    print(f"got={c.get(big)} len={len(c._data)}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 3.4 key 是 None
print("  3.4 key=None :", end=" ")
try:
    c = TTLCache(max_size=10, ttl_seconds=10)
    c.set(None, "v")
    print(f"got={c.get(None)}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 3.5 key 是 dict (不可 hash)
print("  3.5 key=dict (unhashable) :", end=" ")
try:
    c = TTLCache(max_size=10, ttl_seconds=10)
    c.set({"a": 1}, "v")
    print(f"got={c.get({'a': 1})}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")


# ==========================================================
section("4. StreamWriter 并发")

from mg.utils import StreamWriter, LiveProgress
import threading

# 4.1 100 线程同时写
sw = StreamWriter(console=None, buffer_size=1)
errors: list[Exception] = []
def writer(i: int) -> None:
    try:
        for _ in range(100):
            sw.write(f"[{i}]")
    except Exception as e:
        errors.append(e)
threads = [threading.Thread(target=writer, args=(i,)) for i in range(100)]
t0 = time.time()
for t in threads: t.start()
for t in threads: t.join()
print(f"  4.1 100 线程各写 100 chunk: {time.time()-t0:.2f}s errors={len(errors)}")
if errors:
    print(f"      first error: {errors[0]}")
print(f"      stats: {sw.stats}")


# ==========================================================
section("5. Performance 层边界")

from mg.utils import parallel_map, Pipeline, Coalescer, memoize_ttl

# 5.1 parallel_map 空
print("  5.1 parallel_map([]) :", end=" ")
r = parallel_map(lambda x: x*2, [], max_workers=4)
print(f"result={r}")

# 5.2 parallel_map 异常
print("  5.2 parallel_map 1/3 raise :")
def may_fail(x: int):
    if x == 1:
        raise ValueError(f"intentional at {x}")
    return x * 2
results = parallel_map(may_fail, [0, 1, 2], max_workers=2)
print(f"      results: {results} (期望 [0, ValueError, 4])")

# 5.3 Pipeline 步 raise
print("  5.3 Pipeline 1/3 step raise :")
p = Pipeline(skip_errors=True).step(lambda x: x*2).step(lambda x: 1/x if x == 0 else x).step(lambda x: x+1)
r = p.run([1, 2, 0, 4])
print(f"      skip_errors=True: {r}")

p2 = Pipeline(skip_errors=False).step(lambda x: x*2).step(lambda x: 1/x if x == 0 else x).step(lambda x: x+1)
try:
    r2 = p2.run([1, 2, 0, 4])
    print(f"      skip_errors=False: NO RAISE result={r2}")
except Exception as e:
    print(f"      skip_errors=False: [EXPECTED RAISE] {type(e).__name__}: {e}")

# 5.4 memoize 不可 hash
print("  5.4 memoize_ttl unhashable :", end=" ")
try:
    @memoize_ttl(ttl_seconds=1.0)
    def f(x): return x
    r = f({"a": 1})
    print(f"got {r}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")


# ==========================================================
section("6. Persona / Renderer 边界")

import mg.persona.classic
from mg.persona.classic import WarmSeniorPersona
from mg.persona.renderer import PersonaRenderer
from mg.persona.registry import PersonaRegistry

persona_reg = PersonaRegistry()
persona_reg.clear()
p_inst = WarmSeniorPersona()
persona_reg.register(p_inst)
renderer = PersonaRenderer(p_inst)
renderer = PersonaRenderer(p_inst)

# 6.1 空 msg
print("  6.1 persona render('') :", end=" ")
try:
    r = renderer.render("")
    print(f"len={len(r)}")
except Exception as e:
    print(f"[RAISE] {e}")

# 6.2 1MB msg
print("  6.2 persona render 1MB :", end=" ")
try:
    r = renderer.render("x" * (1024 * 1024))
    print(f"len={len(r)}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 6.3 None
print("  6.3 persona render(None) :", end=" ")
try:
    r = renderer.render(None)
    print(f"len={len(r)}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")


# ==========================================================
section("7. TaskManager 边界")

from mg.secretary import TaskManager
tm = TaskManager()

# 7.1 submit 极端 query
print("  7.1 submit empty query :", end=" ")
try:
    t = tm.create_task(name="t1", intent="", steps=[])
    print(f"id={t.id[:8] if t else None}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 7.2 submit 1MB query
print("  7.2 submit 1MB query :", end=" ")
try:
    t = tm.create_task(name="x" * (1024 * 1024), intent="test", steps=[])
    print(f"id={t.id[:8] if t else None}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 7.3 list_recent 极端 limit
print("  7.3 list_recent(limit=10**9) :", end=" ")
try:
    r = tm.list_recent(limit=10**9)
    print(f"got {len(r)} tasks")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 7.4 list_recent 负数
print("  7.4 list_recent(limit=-1) :", end=" ")
try:
    r = tm.list_recent(limit=-1)
    print(f"got {len(r)} tasks")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")


# ==========================================================
section("8. 真 workflow cache miss/hit 路径")

# 8.1 weather_query cache miss
print("  8.1 weather_query 第一次 (cache miss) :", end=" ")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({"city": "test_miss", "days": 1})
    print(f"ok status={r.status.value if hasattr(r.status, 'value') else r.status}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}"[:200])

# 8.2 第二次 (cache hit)
print("  8.2 weather_query 第二次 (cache hit) :", end=" ")
try:
    cls = reg.get("weather_query")
    inst = cls()
    r = inst.run({"city": "test_hit", "days": 1})
    print(f"ok status={r.status.value if hasattr(r.status, 'value') else r.status} cached={r.cached}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}"[:200])


# ==========================================================
section("9. encoding layer 边界")

from mg.utils import safe_str, safe_repr, safe_print, MGConsole

# 9.1 None
print("  9.1 safe_str(None) :", end=" ")
try:
    r = safe_str(None)
    print(f"got {r!r}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 9.2 bytes
print("  9.2 safe_str(b'\\x00\\x01') :", end=" ")
try:
    r = safe_str(b"\x00\x01")
    print(f"got {r!r}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 9.3 自定义 object
class Foo: pass
print("  9.3 safe_str(Foo()) :", end=" ")
try:
    r = safe_str(Foo())
    print(f"got {r!r}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}")

# 9.4 circular ref
print("  9.4 safe_repr(circular) :", end=" ")
try:
    d = {}
    d["self"] = d
    r = safe_repr(d, max_depth=3)
    print(f"got {r}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}"[:100])

# 9.5 very deep nesting
print("  9.5 safe_repr(depth=20) :", end=" ")
try:
    d = {}
    cur = d
    for i in range(20):
        cur["next"] = {}
        cur = cur["next"]
    r = safe_repr(d, max_depth=5)
    print(f"got {r}")
except Exception as e:
    print(f"[RAISE] {type(e).__name__}: {e}"[:100])


print("\n" + "=" * 60)
print("QA-R2-2 done")
print("=" * 60)
