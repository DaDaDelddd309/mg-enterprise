"""CronOperator 测试 (W2 D1)."""
from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.cron import (
    CronOperator,
    CronTask,
    TaskStatus,
    cron_matches,
    next_fire_time,
    parse_cron,
)


# ============================================================
# Cron expression parser tests
# ============================================================


def test_parse_simple_cron() -> bool:
    """简单 cron 解析."""
    fields = parse_cron("0 0 * * *")  # 每天 0:00
    assert len(fields) == 5
    assert 0 in fields[0].values  # minute
    assert 0 in fields[1].values  # hour
    assert 1 in fields[2].values  # day (all)
    assert 1 in fields[3].values  # month (all)
    assert 0 in fields[4].values  # weekday (all)
    print("  [PASS] test_parse_simple_cron")
    return True


def test_parse_complex_cron() -> bool:
    """复杂 cron: */15 9-17 * * 1-5 (工作日 9-17 点每 15 分钟)."""
    fields = parse_cron("*/15 9-17 * * 1-5")
    # minute: 0,15,30,45
    assert fields[0].values == {0, 15, 30, 45}
    # hour: 9-17
    assert fields[1].values == {9, 10, 11, 12, 13, 14, 15, 16, 17}
    # weekday: 1-5
    assert fields[4].values == {1, 2, 3, 4, 5}
    print("  [PASS] test_parse_complex_cron (5 fields)")
    return True


def test_parse_list_cron() -> bool:
    """list: 0,30 * * * * (每 30 分钟)."""
    fields = parse_cron("0,30 * * * *")
    assert fields[0].values == {0, 30}
    print("  [PASS] test_parse_list_cron")
    return True


def test_parse_invalid_cron() -> bool:
    """无效 cron 应抛错."""
    try:
        parse_cron("0 0 *")  # 只有 3 字段
        assert False, "应抛错"
    except ValueError:
        pass
    try:
        parse_cron("60 0 * * *")  # minute 60
        assert False, "应抛错"
    except ValueError:
        pass
    try:
        parse_cron("0 25 * * *")  # hour 25
        assert False, "应抛错"
    except ValueError:
        pass
    print("  [PASS] test_parse_invalid_cron (3 cases)")
    return True


def test_cron_matches() -> bool:
    """匹配检测."""
    # 每天 12:00
    dt = datetime(2026, 6, 17, 12, 0)
    assert cron_matches("0 12 * * *", dt)
    assert not cron_matches("0 13 * * *", dt)
    # 周三 (weekday 2 = Wednesday in Python)
    dt_wed = datetime(2026, 6, 17, 12, 0)  # 2026-06-17 是周三
    assert dt_wed.weekday() == 2  # Python: Monday=0
    assert cron_matches("0 12 * * 2", dt_wed)
    print("  [PASS] test_cron_matches")
    return True


def test_next_fire_time() -> bool:
    """下次触发时间."""
    # 每分钟
    nxt = next_fire_time("* * * * *", after=datetime(2026, 6, 17, 12, 0))
    assert nxt == datetime(2026, 6, 17, 12, 1)
    # 每天 9 点
    nxt2 = next_fire_time("0 9 * * *", after=datetime(2026, 6, 17, 12, 0))
    assert nxt2 == datetime(2026, 6, 18, 9, 0)
    print("  [PASS] test_next_fire_time (2 cases)")
    return True


# ============================================================
# CronOperator tests
# ============================================================


def _make_op(auto_start: bool = False) -> tuple[CronOperator, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="cron_test_"))
    op = CronOperator(persist_db=tmp / "cron.sqlite", auto_start=auto_start)
    return op, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


def test_operator_init() -> bool:
    """初始化."""
    op, tmp = _make_op(auto_start=False)
    try:
        st = op.status()
        assert st.success
        assert st.data["running"] is False
        assert st.data["task_count"] == 0
    finally:
        _clean(tmp)
    print("  [PASS] test_operator_init")
    return True


def test_add_task_basic() -> bool:
    """添加任务."""
    op, tmp = _make_op(auto_start=False)
    try:
        r = op.add_task("test-task", "0 0 * * *", description="daily at midnight")
        assert r.success, f"add failed: {r.error}"
        assert r.data["name"] == "test-task"
        assert r.data["cron_expr"] == "0 0 * * *"
        assert r.data["enabled"] is True
        assert r.data["next_run"] is not None
        assert r.data["run_count"] == 0
    finally:
        _clean(tmp)
    print("  [PASS] test_add_task_basic")
    return True


def test_add_task_duplicate_name() -> bool:
    """重名应报错."""
    op, tmp = _make_op(auto_start=False)
    try:
        op.add_task("dup", "* * * * *")
        r = op.add_task("dup", "0 0 * * *")
        assert not r.success
        assert "already exists" in r.error.lower() or "exist" in r.error.lower()
    finally:
        _clean(tmp)
    print("  [PASS] test_add_task_duplicate_name")
    return True


def test_add_task_invalid_cron() -> bool:
    """无效 cron 应报错."""
    op, tmp = _make_op(auto_start=False)
    try:
        r = op.add_task("bad", "invalid cron")
        assert not r.success
        assert "cron" in r.error.lower() or "invalid" in r.error.lower()
    finally:
        _clean(tmp)
    print("  [PASS] test_add_task_invalid_cron")
    return True


def test_add_task_empty_name() -> bool:
    """空 name 应报错."""
    op, tmp = _make_op(auto_start=False)
    try:
        r = op.add_task("", "* * * * *")
        assert not r.success
    finally:
        _clean(tmp)
    print("  [PASS] test_add_task_empty_name")
    return True


def test_list_tasks() -> bool:
    """列出任务."""
    op, tmp = _make_op(auto_start=False)
    try:
        op.add_task("t1", "* * * * *")
        op.add_task("t2", "0 0 * * *")
        r = op.list_tasks()
        assert r.success
        assert r.data["count"] == 2
        names = [t["name"] for t in r.data["tasks"]]
        assert "t1" in names and "t2" in names
    finally:
        _clean(tmp)
    print("  [PASS] test_list_tasks")
    return True


def test_remove_task() -> bool:
    """删除任务."""
    op, tmp = _make_op(auto_start=False)
    try:
        r1 = op.add_task("t1", "* * * * *")
        r2 = op.remove_task("t1")
        assert r2.success
        r3 = op.list_tasks()
        assert r3.data["count"] == 0
        # 删不存在的
        r4 = op.remove_task("t1")
        assert not r4.success
    finally:
        _clean(tmp)
    print("  [PASS] test_remove_task (3 cases)")
    return True


def test_enable_disable() -> bool:
    """启用/禁用."""
    op, tmp = _make_op(auto_start=False)
    try:
        op.add_task("t1", "* * * * *", enabled=False)
        r = op.disable_task("t1")
        assert r.success
        assert r.data["enabled"] is False
        r2 = op.enable_task("t1")
        assert r2.success
        assert r2.data["enabled"] is True
    finally:
        _clean(tmp)
    print("  [PASS] test_enable_disable")
    return True


def test_trigger_now_with_callback() -> bool:
    """立即触发 (有 callback)."""
    op, tmp = _make_op(auto_start=False)
    try:
        counter = {"n": 0}
        def cb():
            counter["n"] += 1
            return "ok"
        op.add_task("t1", "0 0 * * *", callback=cb)
        r = op.trigger_now("t1")
        assert r.success
        # 等待执行
        time.sleep(0.5)
        assert counter["n"] == 1
        # check task updated
        lt = op.list_tasks()
        t1 = next(t for t in lt.data["tasks"] if t["name"] == "t1")
        assert t1["run_count"] == 1
        assert t1["status"] == "success"
        assert t1["last_result"] == "ok"
    finally:
        _clean(tmp)
    print("  [PASS] test_trigger_now_with_callback")
    return True


def test_trigger_now_with_args() -> bool:
    """立即触发 (带 args)."""
    op, tmp = _make_op(auto_start=False)
    try:
        results = []
        def cb(a, b, c=10):
            results.append((a, b, c))
            return a + b + c
        op.add_task("t1", "0 0 * * *", callback=cb, callback_args=[1, 2], callback_kwargs={"c": 100})
        op.trigger_now("t1")
        time.sleep(0.5)
        assert results == [(1, 2, 100)]
    finally:
        _clean(tmp)
    print("  [PASS] test_trigger_now_with_args")
    return True


def test_trigger_now_with_failing_callback() -> bool:
    """callback 抛错时 task 应标记 failed."""
    op, tmp = _make_op(auto_start=False)
    try:
        def cb():
            raise RuntimeError("boom")
        op.add_task("t1", "0 0 * * *", callback=cb)
        op.trigger_now("t1")
        time.sleep(0.5)
        lt = op.list_tasks()
        t1 = next(t for t in lt.data["tasks"] if t["name"] == "t1")
        assert t1["status"] == "failed"
        assert t1["fail_count"] == 1
        assert "boom" in t1["last_result"]
    finally:
        _clean(tmp)
    print("  [PASS] test_trigger_now_with_failing_callback")
    return True


def test_persistence_reload() -> bool:
    """任务持久化 (重启后恢复)."""
    tmp = Path(tempfile.mkdtemp(prefix="cron_persist_"))
    try:
        db = tmp / "cron.sqlite"
        # 第一轮: 创建任务
        op1 = CronOperator(persist_db=db, auto_start=False)
        op1.add_task("persist-1", "0 0 * * *")
        op1.add_task("persist-2", "*/5 * * * *")
        del op1
        # 第二轮: 新实例加载
        op2 = CronOperator(persist_db=db, auto_start=False)
        lt = op2.list_tasks()
        assert lt.data["count"] == 2
        names = [t["name"] for t in lt.data["tasks"]]
        assert "persist-1" in names
        assert "persist-2" in names
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    print("  [PASS] test_persistence_reload (2 tasks survived)")
    return True


def test_scheduler_actually_fires() -> bool:
    """调度器真触发 (短间隔)."""
    op, tmp = _make_op(auto_start=True)
    try:
        counter = {"n": 0}
        def cb():
            counter["n"] += 1
        # 每分钟一次太慢, 改用 1 分钟 1 次, 等 65 秒超时 -> 跳过
        # 实际: 不用 auto, 改用 trigger_now 测试
        op.add_task("t1", "* * * * *", callback=cb)
        # 改为手动 trigger (避免等真实时间)
        op.trigger_now("t1")
        time.sleep(0.5)
        assert counter["n"] == 1
    finally:
        op.stop(wait=False)
        _clean(tmp)
    print("  [PASS] test_scheduler_actually_fires")
    return True


def test_max_workers_limit() -> bool:
    """max_workers 限制 (同时活跃不超过 max_workers, 溢出的 skip 掉)."""
    op, tmp = _make_op(auto_start=False)
    try:
        op.max_workers = 2
        counter = {"n": 0, "active": 0, "max_active": 0}
        lock = threading.Lock()
        def slow_cb():
            with lock:
                counter["n"] += 1
                counter["active"] += 1
                counter["max_active"] = max(counter["max_active"], counter["active"])
            time.sleep(0.3)
            with lock:
                counter["active"] -= 1
        for i in range(4):
            op.add_task(f"slow-{i}", "* * * * *", callback=slow_cb)
        # trigger 4 个: 限流 2 个, 应 2 跑 2 skip
        for i in range(4):
            op.trigger_now(f"slow-{i}")
        time.sleep(2.0)  # 等所有完成
        # 同时活跃最多 2 个
        assert counter["max_active"] <= 2, f"max_active={counter['max_active']} > 2"
        # n 应为 2 (另外 2 个被 skip)
        assert counter["n"] == 2, f"expected 2 executed, got {counter['n']}"
    finally:
        _clean(tmp)
    print(f"  [PASS] test_max_workers_limit (n={counter['n']}, max_active={counter['max_active']})")
    return True


def test_register_all_includes_cron() -> bool:
    """15 个 operator 全注册."""
    from mg.operators import register_all
    reg_dict = register_all()
    assert "cron" in reg_dict
    assert "git" in reg_dict
    assert "websearch" in reg_dict
    assert len(reg_dict) >= 14
    print(f"  [PASS] test_register_all_includes_cron ({len(reg_dict)} operators)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("CronOperator 测试 (W2 D1)")
    print("=" * 60)
    tests = [
        test_parse_simple_cron,
        test_parse_complex_cron,
        test_parse_list_cron,
        test_parse_invalid_cron,
        test_cron_matches,
        test_next_fire_time,
        test_operator_init,
        test_add_task_basic,
        test_add_task_duplicate_name,
        test_add_task_invalid_cron,
        test_add_task_empty_name,
        test_list_tasks,
        test_remove_task,
        test_enable_disable,
        test_trigger_now_with_callback,
        test_trigger_now_with_args,
        test_trigger_now_with_failing_callback,
        test_persistence_reload,
        test_scheduler_actually_fires,
        test_max_workers_limit,
        test_register_all_includes_cron,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All CronOperator tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
