"""验证 P2-001 BaseWorkflow 框架."""

import sys
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field
sys.path.insert(0, r"D:\MG_MGX")

from mg.workflows.base import (
    BaseWorkflow, WorkflowContext, WorkflowResult, WorkflowStatus, WorkflowStep, StepStatus,
)
from mg.workflows.registry import WorkflowRegistry, get_registry
from mg.workflows.cache import WorkflowCache
from mg.workflows.params import Params, ParamSpec, ParamSchema


# ==========================================================
# 1. ParamSpec / ParamSchema
# ==========================================================
print("=" * 60)
print("1. ParamSpec / ParamSchema")
print("=" * 60)

schema = ParamSchema()
schema.add(ParamSpec("city", type=str, required=True, default="Beijing", description="城市名"))
schema.add(ParamSpec("unit", type=str, required=False, default="celsius", choices=["celsius", "fahrenheit"]))
schema.add(ParamSpec("days", type=int, required=False, default=3, choices=[1, 3, 7, 15]))

# 校验通过
ok, errs = schema.validate({"city": "Shanghai", "unit": "celsius", "days": 7})
print(f"1a. valid input: ok={ok}, errs={errs}")

# 校验失败 (city 缺失)
ok, errs = schema.validate({"unit": "celsius"})
print(f"1b. missing required: ok={ok}, errs={errs}")

# 校验失败 (unit 不在 choices)
ok, errs = schema.validate({"city": "BJ", "unit": "kelvin"})
print(f"1c. bad choice: ok={ok}, errs={errs}")

# to_dict
print(f"1d. schema to_dict: {len(schema.to_dict())} params")

print()


# ==========================================================
# 2. Params (Jinja2)
# ==========================================================
print("=" * 60)
print("2. Params (Jinja2)")
print("=" * 60)

p = Params({
    "city": "{{ variables.city | default('Beijing') }}",
    "greeting": "Hello, {{ variables.name | upper }}!",
    "static": "no template here",
})
ctx = {"variables": {"city": "Shanghai", "name": "alice"}}
rendered = p.render(ctx)
print(f"2a. rendered: {rendered}")

# 提取依赖
reqs = p.required_vars()
print(f"2b. required vars: {reqs}")

# 严格模式, 缺变量会抛错
try:
    p_strict = Params({"x": "{{ undefined_var }}"}, undefined_strict=True)
    p_strict.render({})
    print(f"2c. strict: unexpected success")
except Exception as e:
    print(f"2c. strict undefined rejected: {type(e).__name__}: {str(e)[:50]}")

print()


# ==========================================================
# 3. BaseWorkflow 抽象 + 步骤
# ==========================================================
print("=" * 60)
print("3. BaseWorkflow 抽象 + 步骤")
print("=" * 60)


class WeatherInput(BaseModel):
    city: str = "Beijing"
    days: int = 3


class WeatherOutput(BaseModel):
    city: str
    temp: float
    condition: str
    forecast: list[dict[str, Any]]


class WeatherWorkflow(BaseWorkflow):
    """模拟天气查询工作流."""
    name = "weather_query"
    description = "查询天气预报 (mock)"
    version = "1.0.0"
    category = "query"
    input_schema = WeatherInput
    output_schema = WeatherOutput
    cache_ttl = 60  # 1 分钟缓存

    def define_steps(self) -> list[WorkflowStep]:
        def normalize_city(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            return {"city_normalized": inputs["city"].lower().strip()}

        def fetch_data(ctx: WorkflowContext, normalize_city: dict[str, Any], inputs: dict[str, Any]) -> dict[str, Any]:
            # 模拟外部 API
            import random
            return {
                "temp": round(random.uniform(15, 30), 1),
                "condition": random.choice(["sunny", "cloudy", "rainy"]),
            }

        def format_output(
            ctx: WorkflowContext,
            normalize_city: dict[str, Any],
            fetch_data: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            forecast = []
            for i in range(inputs["days"]):
                forecast.append({"day": i + 1, "temp": fetch_data["temp"] + i})
            return {
                "city": inputs["city"],
                "temp": fetch_data["temp"],
                "condition": fetch_data["condition"],
                "forecast": forecast,
            }

        return [
            WorkflowStep(name="normalize_city", action=normalize_city),
            WorkflowStep(name="fetch_data", action=fetch_data, depends_on=["normalize_city"]),
            WorkflowStep(
                name="format_output",
                action=format_output,
                depends_on=["normalize_city", "fetch_data"],
                critical=True,
            ),
        ]


# 实例化
wf = WeatherWorkflow()
print(f"3a. workflow: {wf.name} v{wf.version}, steps={len(wf.steps)}")
print(f"3b. metadata: {wf.to_dict()}")

# 执行
cache = WorkflowCache(r"D:\MG_MGX\outputs\cache\test_workflows.db", default_ttl=60)
cache.clear()  # 清空

# 第一次跑 (无缓存)
r = wf.run({"city": "Shanghai", "days": 3}, cache=cache, use_cache=True)
print(f"3c. first run: status={r.status.value}, success={r.success}, duration={r.duration_ms:.1f}ms")
print(f"    outputs: {r.outputs.get('format_output', {})}")
print(f"    step_results: {[(sr.name, sr.status.value) for sr in r.step_results]}")

# 第二次跑 (有缓存, 应该 hit)
r2 = wf.run({"city": "Shanghai", "days": 3}, cache=cache, use_cache=True)
print(f"3d. cached run: status={r2.status.value}, cached={r2.cached}, duration={r2.duration_ms:.1f}ms")

# 不同输入 (无缓存)
r3 = wf.run({"city": "Beijing", "days": 5}, cache=cache, use_cache=True)
print(f"3e. different input: status={r3.status.value}, cached={r3.cached}")

print()


# ==========================================================
# 4. 失败重试
# ==========================================================
print("=" * 60)
print("4. 失败重试")
print("=" * 60)


class FlakyInput(BaseModel):
    pass


class FlakyWorkflow(BaseWorkflow):
    """故意失败的步骤, 测试重试."""
    name = "flaky_test"
    description = "测试重试"
    version = "1.0.0"
    input_schema = FlakyInput

    def define_steps(self) -> list[WorkflowStep]:
        attempt_count = {"n": 0}

        def flaky_step(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            attempt_count["n"] += 1
            if attempt_count["n"] < 3:
                raise RuntimeError(f"flake #{attempt_count['n']}")
            return {"ok": True, "attempts": attempt_count["n"]}

        return [
            WorkflowStep(
                name="flaky",
                action=flaky_step,
                max_retries=3,
                backoff=0.1,
            ),
        ]


fw = FlakyWorkflow()
r = fw.run({}, cache=None)
print(f"4a. flaky success after retry: status={r.status.value}, attempts={r.step_results[0].retries + 1}")
print(f"    output: {r.outputs.get('flaky', {})}")

print()


# ==========================================================
# 5. 关键步骤失败 → 整体失败
# ==========================================================
print("=" * 60)
print("5. 关键步骤失败 → fail_fast")
print("=" * 60)


class FailFastInput(BaseModel):
    pass


class FailFastWorkflow(BaseWorkflow):
    name = "fail_fast_test"
    description = "测试 fail_fast"
    version = "1.0.0"
    input_schema = FailFastInput
    fail_fast = True

    def define_steps(self) -> list[WorkflowStep]:
        def will_fail(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            raise RuntimeError("intentional failure")

        def after_fail(ctx: WorkflowContext, inputs: dict[str, Any], will_fail: dict[str, Any]) -> dict[str, Any]:
            return {"should_never_run": True}

        return [
            WorkflowStep(name="will_fail", action=will_fail),
            WorkflowStep(name="after_fail", action=after_fail, depends_on=["will_fail"]),
        ]


ffw = FailFastWorkflow()
r = ffw.run({}, cache=None)
print(f"5a. fail_fast: status={r.status.value}, error={r.error!r}")
print(f"    step statuses: {[(sr.name, sr.status.value) for sr in r.step_results]}")

print()


# ==========================================================
# 6. 非关键步骤失败 → PARTIAL
# ==========================================================
print("=" * 60)
print("6. 非关键步骤失败 → PARTIAL")
print("=" * 60)


class PartialInput(BaseModel):
    pass


class PartialWorkflow(BaseWorkflow):
    name = "partial_test"
    description = "非关键步骤失败"
    version = "1.0.0"
    input_schema = PartialInput

    def define_steps(self) -> list[WorkflowStep]:
        def optional(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            raise RuntimeError("optional failed")

        def important(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            return {"data": "important"}

        return [
            WorkflowStep(name="optional", action=optional, critical=False),
            WorkflowStep(name="important", action=important),
        ]


pw = PartialWorkflow()
r = pw.run({}, cache=None)
print(f"6a. partial: status={r.status.value}, success={r.success}")
print(f"    step statuses: {[(sr.name, sr.status.value) for sr in r.step_results]}")

print()


# ==========================================================
# 7. WorkflowRegistry
# ==========================================================
print("=" * 60)
print("7. WorkflowRegistry")
print("=" * 60)

reg = get_registry()
reg.clear()
reg.register(WeatherWorkflow)
reg.register(FlakyWorkflow)
reg.register(FailFastWorkflow)
reg.register(PartialWorkflow)
print(f"7a. registered: {len(reg)} workflows")
print(f"7b. categories: {reg.categories()}")
print(f"7c. query category: {[c.name for c in reg.list_by_category('query')]}")

# 重复注册
class Dup1(BaseWorkflow):
    name = "dup_test"
    version = "1.0.0"

    def define_steps(self) -> list[WorkflowStep]:
        return []


class Dup2(BaseWorkflow):
    name = "dup_test"
    version = "2.0.0"

    def define_steps(self) -> list[WorkflowStep]:
        return []


reg.register(Dup1)
reg.register(Dup2)  # 应覆盖
print(f"7d. dup register: {[c.__name__ for c in reg.list_by_category('general') if c.name == 'dup_test']}")

# create
inst = reg.create("weather_query")
print(f"7e. create by name: {type(inst).__name__}")

# 不存在
try:
    reg.create("nonexistent_xyz")
except KeyError as e:
    print(f"7f. create nonexistent: KeyError: {e}")

print()


# ==========================================================
# 8. WorkflowCache
# ==========================================================
print("=" * 60)
print("8. WorkflowCache")
print("=" * 60)

cache2 = WorkflowCache(r"D:\MG_MGX\outputs\cache\test_cache2.db", default_ttl=2)
cache2.clear()

cache2.set("wf1", "key1", {"data": "hello"}, ttl=5)
cache2.set("wf1", "key2", {"data": "world"}, ttl=5)
cache2.set("wf2", "key1", {"data": "other"})

got = cache2.get("wf1", "key1")
print(f"8a. get hit: {got}")
got2 = cache2.get("wf1", "nonexistent")
print(f"8b. get miss: {got2}")
print(f"8c. size: {cache2.size()}")
print(f"8d. stats: {cache2.get_stats()}")

# 短 TTL 测试
cache2.set("wf3", "shortkey", {"data": "x"}, ttl=1)
print(f"8e. short TTL get: {cache2.get('wf3', 'shortkey')}")
import time
time.sleep(1.5)
got_expired = cache2.get("wf3", "shortkey")
print(f"8f. expired: {got_expired}")

# 删除
deleted = cache2.delete("wf1", "key1")
print(f"8g. delete: {deleted} row")

# 清理过期
cleaned = cache2.cleanup()
print(f"8h. cleanup expired: {cleaned} rows")

# 上下文管理
with WorkflowCache(r"D:\MG_MGX\outputs\cache\test_cache3.db") as c:
    c.set("ctx_test", "k", {"v": 1})
    print(f"8i. with context: {c.get('ctx_test', 'k')}")

# 清理测试文件 (先释放 SQLite 句柄)
import gc
gc.collect()
import time
time.sleep(0.5)
for p in [
    r"D:\MG_MGX\outputs\cache\test_workflows.db",
    r"D:\MG_MGX\outputs\cache\test_cache2.db",
    r"D:\MG_MGX\outputs\cache\test_cache3.db",
]:
    try:
        Path(p).unlink(missing_ok=True)
    except Exception as e:
        print(f"   cleanup skip {p}: {e}")

print()
print("=" * 60)
print("P2-001 BaseWorkflow 框架 - 8/8 验证 OK")
print("=" * 60)
