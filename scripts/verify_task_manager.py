"""验证 P5 - TaskManager (Secretary 调度中枢)."""

import sys
import time
import shutil
import tempfile
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")

from mg.secretary import (
    Task, TaskState, TaskStep, StepStatus, TaskStatus,
    TaskManager, TaskExecutor, IntentParser, ParsedIntent,
)


# ==========================================================
# 1. Task 数据类
# ==========================================================
print("=" * 60)
print("1. Task dataclass")
print("=" * 60)

t = Task(
    id="t001", name="测试任务", intent="验证",
    steps=[TaskStep(name="step1", action="noop")],
    priority=4,
)
print(f"Task: id={t.id}, name={t.name}, state={t.state.value}, is_done={t.is_done}")
print(f"to_dict keys: {list(t.to_dict().keys())}")


# ==========================================================
# 2. IntentParser
# ==========================================================
print("\n" + "=" * 60)
print("2. IntentParser (50+ 规则)")
print("=" * 60)

parser = IntentParser()
print(f"Total rules: {len(parser.list_supported())}")

test_phrases = [
    "北京天气怎么样",
    "查 SF1234567890 快递",
    "600519 股票",
    "上海到北京 航班 2026-06-20",
    "杭州 3 日游",
    "github anthropics/anthropic-sdk-python",
    "我想要 B 站视频",
    "整理桌面",
    "压缩图片",
    "画个柱状图",
    "未知意图 xyz",
]

for phrase in test_phrases:
    intent = parser.parse(phrase)
    print(f"  {phrase:30s} -> {intent.category}/{intent.action} (conf={intent.confidence:.1f}, kw={intent.matched_keywords})")


# ==========================================================
# 3. TaskManager
# ==========================================================
print("\n" + "=" * 60)
print("3. TaskManager")
print("=" * 60)

tmpdir = Path(tempfile.mkdtemp(prefix="mg_task_"))
tm = TaskManager(store_path=str(tmpdir / "tasks.jsonl"))
print(f"  loaded: {len(tm.list_recent())} tasks (首次)")
print(f"  stats: {tm.stats()}")

# 创建任务 (简单: 单步, action=workflow)
print("\n  --- 3.1 创建 + 提交 (真跑 workflow) ---")
task = tm.create_task(
    name="查北京天气",
    intent="weather_query",
    steps=[
        TaskStep(
            name="fetch_weather",
            action="weather_query",
            action_type="workflow",
            inputs={"city": "北京", "days": 3},
        ),
    ],
    priority=4,
    max_duration=10.0,
)
print(f"  created: {task.id} ({task.name}), steps={len(task.steps)}")

# 提交 (同步)
t0 = time.perf_counter()
tm.submit(task)
duration = (time.perf_counter() - t0) * 1000
print(f"  submitted: state={task.state.value}, duration={duration:.0f}ms")
if task.result:
    print(f"  result keys: {list(task.result.keys())}")

# 4. 多步任务 (依赖)
print("\n  --- 3.2 多步任务 (依赖) ---")
task2 = tm.create_task(
    name="CSV 统计 + 画图",
    intent="data_pipeline",
    steps=[
        TaskStep(name="stats", action="csv_stats", action_type="workflow",
                 inputs={"csv": r"D:\MG_MGX\scripts\verify_data_workflows.py",
                         "columns": [], "include_corr": False}),
        TaskStep(name="viz", action="data_viz", action_type="workflow",
                 inputs={"csv": r"D:\MG_MGX\scripts\verify_data_workflows.py",
                         "chart_type": "line", "x": "age", "y": "score",
                         "output": str(tmpdir / "viz.png"), "title": "test"},
                 depends_on=["stats"]),
    ],
    priority=3,
    max_duration=15.0,
)
tm.submit(task2)
print(f"  task2 state: {task2.state.value}")
for s in task2.steps:
    print(f"    step {s.name}: {s.status.value} ({s.duration_ms:.0f}ms)")
    if s.output and isinstance(s.output, dict):
        print(f"      output keys: {list(s.output.keys())[:3]}")

# 5. 失败步骤
print("\n  --- 3.3 失败步骤 (PARTIAL) ---")
task3 = tm.create_task(
    name="一半失败",
    intent="test",
    steps=[
        TaskStep(name="good", action="weather_query", action_type="workflow",
                 inputs={"city": "北京", "days": 3}),
        TaskStep(name="bad", action="nonexistent_workflow", action_type="workflow",
                 inputs={}),
    ],
)
tm.submit(task3)
print(f"  task3 state: {task3.state.value}")
for s in task3.steps:
    print(f"    {s.name}: {s.status.value} err={s.error[:50] if s.error else 'none'}")

# 6. 取消
print("\n  --- 3.4 取消 ---")
task4 = tm.create_task("cancel_test", "test", [TaskStep(name="x", action="weather_query", action_type="workflow", inputs={"city": "上海", "days": 1})])
task4.state = TaskState.CANCELLED
print(f"  cancel: {tm.cancel(task4.id)} (should be False, already done)")

# 7. 统计
print("\n  --- 3.5 统计 ---")
print(f"  stats: {tm.stats()}")
print(f"  recent: {len(tm.list_recent())}")
print(f"  success: {len(tm.list_by_state(TaskState.SUCCESS))}")
print(f"  failed: {len(tm.list_by_state(TaskState.FAILED))}")
print(f"  partial: {len(tm.list_by_state(TaskState.PARTIAL))}")

# 8. 持久化
print("\n  --- 3.6 持久化 ---")
log_lines = list((tmpdir / "tasks.jsonl").read_text(encoding="utf-8").splitlines())
print(f"  task log lines: {len(log_lines)}")
print(f"  first line keys: {list(__import__('json').loads(log_lines[0]).keys())[:6]}")

# 9. Skeleton 任务
print("\n  --- 3.7 Skeleton 任务 ---")
task5 = tm.create_task(
    name="旅游计划",
    intent="travel",
    steps=[
        TaskStep(name="plan", action="travel_plan_3days", action_type="skeleton",
                 inputs={"destination": "西安", "days": 3, "budget": "中等", "preferences": "历史"}),
    ],
)
tm.submit(task5)
print(f"  task5 state: {task5.state.value}")
if task5.steps[0].output:
    print(f"  content preview: {task5.steps[0].output[:200]}")

# 关闭
tm.shutdown()

# 清理
import gc
gc.collect()
time.sleep(0.3)
try:
    shutil.rmtree(tmpdir, ignore_errors=True)
except Exception:
    get_logger(__name__).debug("swallowed", exc_info=True)
print("\n" + "=" * 60)
print("P5 TaskManager OK")
print("=" * 60)
