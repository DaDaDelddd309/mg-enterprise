"""Interactive UX 测试 (W3 D5)."""
from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import time
from io import StringIO
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.interactive import (
    ProactiveAsk,
    SmartSuggest,
    UserInterrupt,
    get_interrupt,
    interruptible,
)
from mg.operators.undo import UndoOperator


def _make_undo() -> tuple[UndoOperator, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="interactive_undo_"))
    op = UndoOperator(snapshot_dir=tmp / "snaps", auto_use_git=False)
    return op, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


# ============================================================
# UserInterrupt
# ============================================================


def test_interrupt_basic() -> bool:
    """基础 interrupt."""
    intr = UserInterrupt()
    intr.reset()
    assert intr.check() is False
    intr._interrupted.set()
    assert intr.check() is True
    intr.reset()
    assert intr.check() is False
    print("  [PASS] test_interrupt_basic")
    return True


def test_interrupt_cleanup() -> bool:
    """Cleanup 回调."""
    intr = UserInterrupt()
    called = {"n": 0}
    def cb() -> None:
        called["n"] += 1
    intr.register_cleanup(cb)
    intr.cleanup()
    assert called["n"] == 1
    intr.cleanup()  # 多次也 OK
    assert called["n"] == 2
    print("  [PASS] test_interrupt_cleanup (2 calls)")
    return True


def test_interruptible_context() -> bool:
    """with interruptible() 上下文."""
    with interruptible() as intr:
        assert intr is not None
        assert intr.check() is False
    # 出上下文后 cleanup 应调
    print("  [PASS] test_interruptible_context (with)")
    return True


def test_interrupt_wait() -> bool:
    """wait 超时."""
    intr = UserInterrupt()
    intr.reset()
    start = time.time()
    result = intr.wait(timeout=0.1)
    elapsed = time.time() - start
    assert result is False
    assert 0.05 < elapsed < 0.3
    print(f"  [PASS] test_interrupt_wait (elapsed={elapsed:.3f}s)")
    return True


def test_get_interrupt_singleton() -> bool:
    """get_interrupt 单例."""
    i1 = get_interrupt()
    i2 = get_interrupt()
    assert i1 is i2
    print("  [PASS] test_get_interrupt_singleton")
    return True


# ============================================================
# ProactiveAsk
# ============================================================


def test_proactive_ask_result_ok_yes() -> bool:
    """结果 ok (y 输入)."""
    undo_op, tmp = _make_undo()
    try:
        asker = ProactiveAsk(undo_op=undo_op)
        # 模拟 y 输入
        old = sys.stdin
        sys.stdin = StringIO("y\n")
        fb = asker.ask_result_ok("shell", {"stdout": "hi"}, duration_ms=6000)
        sys.stdin = old
        assert fb is not None
        assert fb.fb_type.value == "thumbs_up"
    finally:
        _clean(tmp)
    print("  [PASS] test_proactive_ask_result_ok_yes")
    return True


def test_proactive_ask_result_no_with_undo() -> bool:
    """结果不 ok + undo (n + y)."""
    undo_op, tmp = _make_undo()
    try:
        asker = ProactiveAsk(undo_op=undo_op)
        target = tmp / "f.txt"
        target.write_text("v1")
        undo_op.snapshot([str(target)], description="v1")
        target.write_text("v2")
        # n (不 ok) + y (undo)
        old_stdin = sys.stdin
        sys.stdin = StringIO("n\ny\n")
        fb = asker.ask_result_ok("file", {"path": str(target)}, duration_ms=6000)
        sys.stdin = old_stdin
        assert fb is not None
        assert fb.fb_type.value == "thumbs_down"
        # 验证已撤销
        assert target.read_text(encoding="utf-8") == "v1"
    finally:
        _clean(tmp)
    print("  [PASS] test_proactive_ask_result_no_with_undo (v2 -> v1)")
    return True


def test_proactive_ask_too_fast_skipped() -> bool:
    """太快不询问."""
    asker = ProactiveAsk()
    # 1s 操作应被 skip (< 5s 阈值)
    fb = asker.ask_result_ok("shell", {}, duration_ms=1000)
    assert fb is None
    print("  [PASS] test_proactive_ask_too_fast_skipped (1s < 5s)")
    return True


def test_proactive_ask_retry_choice() -> bool:
    """失败时 retry 选项."""
    asker = ProactiveAsk()
    old_stdin = sys.stdin
    sys.stdin = StringIO("r\n")
    choice = asker.ask_retry_on_failure("shell", "timeout")
    sys.stdin = old_stdin
    assert choice == "retry"
    print("  [PASS] test_proactive_ask_retry_choice (r=retry)")
    return True


def test_proactive_ask_undo_choice() -> bool:
    """失败时 undo 选项."""
    asker = ProactiveAsk()
    old_stdin = sys.stdin
    sys.stdin = StringIO("u\n")
    choice = asker.ask_retry_on_failure("file", "permission denied")
    sys.stdin = old_stdin
    assert choice == "undo"
    print("  [PASS] test_proactive_ask_undo_choice (u=undo)")
    return True


def test_proactive_ask_continue_long_task() -> bool:
    """长任务 continue."""
    asker = ProactiveAsk()
    # 30s 以上才问
    r1 = asker.ask_continue_long_task(20, 10)
    assert r1 is True  # < 30s 默认继续
    print("  [PASS] test_proactive_ask_continue_long_task (< 30s auto)")
    return True


# ============================================================
# SmartSuggest
# ============================================================


def test_smart_suggest_error_permission() -> bool:
    """权限错误建议."""
    sg = SmartSuggest()
    sugg = sg.suggest_after_error("Permission denied", {})
    assert any("管理员" in s or "admin" in s.lower() for s in sugg)
    print(f"  [PASS] test_smart_suggest_error_permission ({len(sugg)} hints)")
    return True


def test_smart_suggest_error_network() -> bool:
    """网络错误建议."""
    sg = SmartSuggest()
    sugg = sg.suggest_after_error("Network timeout", {})
    assert any("网络" in s or "network" in s.lower() or "offline" in s.lower() for s in sugg)
    print(f"  [PASS] test_smart_suggest_error_network")
    return True


def test_smart_suggest_error_disk() -> bool:
    """磁盘错误建议."""
    sg = SmartSuggest()
    sugg = sg.suggest_after_error("Disk full", {})
    assert any("磁盘" in s or "disk" in s.lower() for s in sugg)
    print(f"  [PASS] test_smart_suggest_error_disk")
    return True


def test_smart_suggest_skill() -> bool:
    """Skill 推荐."""
    from mg.skills import SkillRegistry
    tmp = Path(tempfile.mkdtemp(prefix="sg_test_"))
    try:
        reg = SkillRegistry(skills_dir=tmp / "skills")
        reg.add("fix-x", "Auto fix X", triggers=["fix", "x"])
        sg = SmartSuggest()
        out = sg.suggest_for_skill("please fix x", reg)
        assert any("fix-x" in s for s in out)
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    print("  [PASS] test_smart_suggest_skill")
    return True


def test_smart_suggest_next_step() -> bool:
    """下一步建议."""
    sg = SmartSuggest()
    out_empty = sg.suggest_next_step([])
    assert len(out_empty) > 0
    out_file = sg.suggest_next_step([{"operator": "file"}])
    assert any("备份" in s or "back" in s.lower() for s in out_file)
    out_git = sg.suggest_next_step([{"operator": "git"}])
    assert any("push" in s.lower() or "分支" in s for s in out_git)
    print("  [PASS] test_smart_suggest_next_step (3 histories)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Interactive UX 测试 (W3 D5)")
    print("=" * 60)
    tests = [
        test_interrupt_basic,
        test_interrupt_cleanup,
        test_interruptible_context,
        test_interrupt_wait,
        test_get_interrupt_singleton,
        test_proactive_ask_result_ok_yes,
        test_proactive_ask_result_no_with_undo,
        test_proactive_ask_too_fast_skipped,
        test_proactive_ask_retry_choice,
        test_proactive_ask_undo_choice,
        test_proactive_ask_continue_long_task,
        test_smart_suggest_error_permission,
        test_smart_suggest_error_network,
        test_smart_suggest_error_disk,
        test_smart_suggest_skill,
        test_smart_suggest_next_step,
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
        print("[OK] All Interactive tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
