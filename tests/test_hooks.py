"""Hooks System 测试 (W2 D3)."""
from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.hooks import (
    HookContext,
    HookEvent,
    HookManager,
    HookResult,
    emit,
    get_manager,
    install_builtin_hooks,
    register,
)


def test_manager_singleton() -> bool:
    """HookManager 是单例."""
    m1 = get_manager()
    m2 = get_manager()
    assert m1 is m2
    print("  [PASS] test_manager_singleton")
    return True


def test_register_and_emit_sync() -> bool:
    """同步 hook 注册 + 触发."""
    mgr = get_manager()
    mgr.clear()
    counter = {"n": 0}
    def my_hook(ctx: HookContext) -> None:
        counter["n"] += 1
    mgr.register(HookEvent.PRE_TOOL, my_hook, priority=100, name="test_sync")
    result = emit(HookEvent.PRE_TOOL, {"tool": "shell"})
    assert result.cancelled is False
    assert counter["n"] == 1
    print("  [PASS] test_register_and_emit_sync")
    return True


def test_decorator() -> bool:
    """@register 装饰器."""
    mgr = get_manager()
    mgr.clear()
    counter = {"n": 0}
    @register(HookEvent.PRE_STEP, priority=50, name="test_deco")
    def my_deco_hook(ctx: HookContext) -> None:
        counter["n"] += 1
    emit(HookEvent.PRE_STEP, {"step": "test"})
    assert counter["n"] == 1
    print("  [PASS] test_decorator")
    return True


def test_priority_order() -> bool:
    """priority 顺序执行 (越小越先)."""
    mgr = get_manager()
    mgr.clear()
    order: list[str] = []
    def h1(ctx: HookContext) -> None:
        order.append("p100")
    def h2(ctx: HookContext) -> None:
        order.append("p10")
    def h3(ctx: HookContext) -> None:
        order.append("p50")
    mgr.register(HookEvent.PRE_TOOL, h1, priority=100, name="p100")
    mgr.register(HookEvent.PRE_TOOL, h2, priority=10, name="p10")
    mgr.register(HookEvent.PRE_TOOL, h3, priority=50, name="p50")
    emit(HookEvent.PRE_TOOL, {})
    assert order == ["p10", "p50", "p100"], f"wrong order: {order}"
    print("  [PASS] test_priority_order (10, 50, 100)")
    return True


def test_cancel_via_return() -> bool:
    """hook 返回 cancel 字典 -> 取消操作."""
    mgr = get_manager()
    mgr.clear()
    def blocker(ctx: HookContext) -> dict[str, Any]:
        return {"cancel": True, "reason": "blocked by policy"}
    mgr.register(HookEvent.PRE_TOOL, blocker, priority=1, name="blocker")
    result = emit(HookEvent.PRE_TOOL, {"tool": "shell"})
    assert result.cancelled is True
    assert "policy" in result.reason
    print("  [PASS] test_cancel_via_return")
    return True


def test_cancel_stops_subsequent() -> bool:
    """cancel 后 后续 hook 不执行."""
    mgr = get_manager()
    mgr.clear()
    after = {"n": 0}
    def blocker(ctx: HookContext) -> dict[str, Any]:
        return {"cancel": True, "reason": "block"}
    def after_hook(ctx: HookContext) -> None:
        after["n"] += 1
    mgr.register(HookEvent.PRE_TOOL, blocker, priority=1, name="blocker")
    mgr.register(HookEvent.PRE_TOOL, after_hook, priority=2, name="after")
    emit(HookEvent.PRE_TOOL, {})
    assert after["n"] == 0, "after_hook should not run"
    print("  [PASS] test_cancel_stops_subsequent")
    return True


def test_modify_via_return() -> bool:
    """hook 返回 modify 字典 -> 修改 data."""
    mgr = get_manager()
    mgr.clear()
    def modifier(ctx: HookContext) -> dict[str, Any]:
        return {"modify": {"added": "value"}}
    mgr.register(HookEvent.PRE_TOOL, modifier, priority=1, name="modifier")
    result = emit(HookEvent.PRE_TOOL, {"original": "data"})
    assert result.modified_data is not None
    assert result.modified_data["added"] == "value"
    print("  [PASS] test_modify_via_return")
    return True


def test_async_hook() -> bool:
    """异步 hook 不阻塞."""
    mgr = get_manager()
    mgr.clear()
    started = {"t": 0.0}
    finished = {"t": 0.0}
    def slow(ctx: HookContext) -> None:
        started["t"] = time.time()
        time.sleep(0.5)
        finished["t"] = time.time()
    mgr.register(HookEvent.PRE_TOOL, slow, priority=100, async_run=True, name="slow")
    t0 = time.time()
    result = emit(HookEvent.PRE_TOOL, {})
    elapsed = time.time() - t0
    # 异步: emit 立即返回, 不应等 0.5s
    assert elapsed < 0.2, f"emit blocked: {elapsed}s"
    assert result.async_dispatched == 1
    # 等异步完成
    time.sleep(1.0)
    assert finished["t"] > 0
    assert (finished["t"] - started["t"]) >= 0.4
    print(f"  [PASS] test_async_hook (emit={elapsed:.3f}s, slow={finished['t']-started['t']:.3f}s)")
    return True


def test_hook_error_isolated() -> bool:
    """hook 抛错不阻断主流程."""
    mgr = get_manager()
    mgr.clear()
    counter = {"n": 0}
    def bad(ctx: HookContext) -> None:
        raise RuntimeError("boom")
    def good(ctx: HookContext) -> None:
        counter["n"] += 1
    mgr.register(HookEvent.PRE_TOOL, bad, priority=1, name="bad")
    mgr.register(HookEvent.PRE_TOOL, good, priority=2, name="good")
    result = emit(HookEvent.PRE_TOOL, {})
    assert result.cancelled is False
    assert counter["n"] == 1
    stats = mgr.stats()
    assert stats["errors"] >= 1
    print(f"  [PASS] test_hook_error_isolated (errors={stats['errors']})")
    return True


def test_unregister() -> bool:
    """注销 hook."""
    mgr = get_manager()
    mgr.clear()
    counter = {"n": 0}
    def hook(ctx: HookContext) -> None:
        counter["n"] += 1
    mgr.register(HookEvent.PRE_TOOL, hook, priority=100, name="unreg_test")
    emit(HookEvent.PRE_TOOL, {})
    assert counter["n"] == 1
    removed = mgr.unregister("unreg_test")
    assert removed == 1
    emit(HookEvent.PRE_TOOL, {})
    assert counter["n"] == 1  # 不再触发
    print("  [PASS] test_unregister")
    return True


def test_list_hooks() -> bool:
    """列出 hook."""
    mgr = get_manager()
    mgr.clear()
    def h1(ctx: HookContext) -> None:
        pass
    def h2(ctx: HookContext) -> None:
        pass
    mgr.register(HookEvent.PRE_TOOL, h1, priority=1, name="h1")
    mgr.register(HookEvent.POST_TOOL, h2, priority=2, name="h2")
    all_hooks = mgr.list_hooks()
    assert len(all_hooks) == 2
    pre_only = mgr.list_hooks(HookEvent.PRE_TOOL)
    assert len(pre_only) == 1
    assert pre_only[0]["name"] == "h1"
    print(f"  [PASS] test_list_hooks (2 total, 1 pre)")
    return True


def test_builtin_hooks_install() -> bool:
    """内置 hook 安装 (AEGIS + audit)."""
    mgr = get_manager()
    mgr.clear()
    n = install_builtin_hooks()
    assert n >= 3, f"expected >=3 built-in, got {n}"
    # 验证 AEGIS hook 阻挡危险命令
    result = emit(HookEvent.PRE_TOOL, {"tool": "shell", "args": {"cmd": "rm -rf /"}})
    # AEGIS 应当 cancel
    assert result.cancelled is True
    assert "AEGIS" in result.reason or "dangerous" in result.reason.lower()
    print(f"  [PASS] test_builtin_hooks_install ({n} installed, AEGIS blocks rm -rf)")
    return True


def test_builtin_audit_log() -> bool:
    """内置 audit log 写入文件."""
    from mg.hooks import _get_audit_log_path
    log_path = _get_audit_log_path()
    if log_path.exists():
        log_path.unlink()
    mgr = get_manager()
    mgr.clear()
    install_builtin_hooks()
    emit(HookEvent.PRE_TOOL, {"tool": "test_audit"})
    time.sleep(0.2)
    # 检查文件
    assert log_path.exists()
    content = log_path.read_text(encoding="utf-8")
    assert "test_audit" in content
    print(f"  [PASS] test_builtin_audit_log ({log_path.name} written)")
    return True


def test_hook_in_real_pipeline() -> bool:
    """真实场景: hook 拦截 + 修改参数."""
    mgr = get_manager()
    mgr.clear()
    # 模拟 1 个 operator 调 hook
    seen: list[dict[str, Any]] = []
    def pre(ctx: HookContext) -> None:
        seen.append({"phase": "pre", "tool": ctx.data.get("tool")})
    def post(ctx: HookContext) -> None:
        seen.append({"phase": "post", "tool": ctx.data.get("tool")})
    mgr.register(HookEvent.PRE_TOOL, pre, priority=1, name="real_pre")
    mgr.register(HookEvent.POST_TOOL, post, priority=1, name="real_post")
    # 模拟 operator 调用
    emit(HookEvent.PRE_TOOL, {"tool": "shell", "args": ["echo", "hi"]})
    # 模拟 operator 完成
    emit(HookEvent.POST_TOOL, {"tool": "shell", "result": "hi\n"})
    assert len(seen) == 2
    assert seen[0]["phase"] == "pre"
    assert seen[1]["phase"] == "post"
    assert seen[0]["tool"] == "shell"
    print("  [PASS] test_hook_in_real_pipeline (2 events)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Hooks System 测试 (W2 D3)")
    print("=" * 60)
    tests = [
        test_manager_singleton,
        test_register_and_emit_sync,
        test_decorator,
        test_priority_order,
        test_cancel_via_return,
        test_cancel_stops_subsequent,
        test_modify_via_return,
        test_async_hook,
        test_hook_error_isolated,
        test_unregister,
        test_list_hooks,
        test_builtin_hooks_install,
        test_builtin_audit_log,
        test_hook_in_real_pipeline,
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
        print("[OK] All Hooks tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
