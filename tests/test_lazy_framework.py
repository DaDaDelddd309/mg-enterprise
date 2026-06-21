"""
W30: 懒加载框架升级 (PEP 562) 测试.

测试目标:
  - import mg < 50ms
  - mg.<submodule> lazy 触发
  - 缓存命中
  - __dir__ 包含 lazy
  - AttributeError 干净抛出
  - 关键 API 仍可用
"""
from __future__ import annotations

import sys
import time
from pathlib import Path


# ============================================================================
# 测试 1: 启动时间 < 50ms
# ============================================================================

def test_import_time():
    """import mg 时间 < 50ms."""
    # 强制重新 import
    if "mg" in sys.modules:
        # 用子进程测冷启动
        import subprocess
        r = subprocess.run(
            [sys.executable, "-c",
             "import time; t0=time.time(); import mg; print(f'{(time.time()-t0)*1000:.2f}')"],
            capture_output=True, text=True, timeout=30,
            env={"PYTHONPATH": str(Path(__file__).resolve().parent.parent),
                 "PYTHONIOENCODING": "utf-8"},
            encoding="utf-8", errors="replace",
        )
        ms = float(r.stdout.strip())
        assert ms < 50, f"import mg took {ms:.1f}ms, expected < 50ms"
        print(f"  [OK] import mg = {ms:.2f}ms (< 50ms target)")
    else:
        t0 = time.time()
        import mg
        ms = (time.time() - t0) * 1000
        assert ms < 50, f"import mg took {ms:.1f}ms, expected < 50ms"
        print(f"  [OK] import mg = {ms:.2f}ms (< 50ms target)")


# ============================================================================
# 测试 2: 关键 API 即时可用
# ============================================================================

def test_eager_api():
    """Eager API (version/paths) 不需要 lazy."""
    import mg
    assert mg.__version__ == "0.1.0"
    assert mg.__author__ == "He Zong"
    assert mg.PROJECT_ROOT.exists()
    assert mg.OUTPUTS_DIR.exists()
    assert mg.CACHE_DIR.exists()
    assert callable(mg.get_version)
    assert mg.get_version() == "0.1.0"
    print("  [OK] eager API: version/author/paths/get_version")


# ============================================================================
# 测试 3: PEP 562 __getattr__ lazy 分发
# ============================================================================

def test_lazy_dispatch():
    """访问 mg.<submodule> 自动触发 import."""
    import mg
    # 第一次访问
    t0 = time.time()
    boot_mod = mg.boot
    elapsed1 = (time.time() - t0) * 1000
    assert boot_mod.__name__ == "mg.boot", f"got {boot_mod.__name__}"
    # 第二次访问命中缓存
    t0 = time.time()
    boot_mod2 = mg.boot
    elapsed2 = (time.time() - t0) * 1000
    assert boot_mod2 is boot_mod, "cache should return same object"
    assert elapsed2 < 1.0, f"cache hit took {elapsed2:.3f}ms, expected < 1ms"
    print(f"  [OK] lazy dispatch: 1st={elapsed1:.2f}ms, 2nd={elapsed2:.4f}ms (cache)")


# ============================================================================
# 测试 4: 多个 submodule 都能懒加载
# ============================================================================

def test_lazy_submodules():
    """测试 10+ 个 submodule 都能懒加载."""
    import mg
    targets = [
        "aegis", "architect", "autofix", "core", "cross_hook",
        "dashboard", "deploy", "i18n", "i18n_v2", "llm_review",
        "orchestration", "plugin", "report", "review", "role_audit",
        "skeleton_v2", "sse", "taint", "trend", "video_factory",
    ]
    for name in targets:
        mod = getattr(mg, name)
        assert mod.__name__.startswith("mg."), f"{name} -> {mod.__name__}"
    print(f"  [OK] {len(targets)} submodules all lazy-loadable")


# ============================================================================
# 测试 5: __dir__ 包含 lazy
# ============================================================================

def test_dir_includes_lazy():
    """dir(mg) 包含 lazy submodule."""
    import mg
    d = dir(mg)
    # 关键 lazy 都在
    for name in ["boot", "aegis", "architect", "deploy", "plugin"]:
        assert name in d, f"{name} not in dir(mg)"
    # eager 也在
    for name in ["PROJECT_ROOT", "__version__", "get_version"]:
        assert name in d, f"{name} not in dir(mg)"
    print(f"  [OK] dir(mg) has {len(d)} entries (eager + lazy)")


# ============================================================================
# 测试 6: AttributeError 干净
# ============================================================================

def test_unknown_attribute():
    """未知 attribute 抛 AttributeError."""
    import mg
    try:
        mg.this_does_not_exist_at_all
        assert False, "should have raised AttributeError"
    except AttributeError as e:
        assert "mg" in str(e), f"error message: {e}"
    print("  [OK] AttributeError clean raise")


# ============================================================================
# 测试 7: boot() 仍可用
# ============================================================================

def test_boot_still_works():
    """mg.boot.boot() 仍能跑 (与 W29 一致)."""
    import mg
    report = mg.boot.boot(background=False)
    assert report.total_ms >= 0
    assert len(report.lazy_modules) >= 60
    assert len(report.crashes_caught) == 0, f"crashes: {report.crashes_caught}"
    print(f"  [OK] boot() works: {report.total_ms}ms, {len(report.lazy_modules)} lazy")


# ============================================================================
# 测试 8: 缓存不污染 globals
# ============================================================================

def test_cache_consistency():
    """缓存与 sys.modules 一致."""
    import mg
    boot_mod = mg.boot
    sys_boot = sys.modules.get("mg.boot")
    assert boot_mod is sys_boot, "lazy cache should match sys.modules"
    print("  [OK] lazy cache == sys.modules['mg.boot']")


# ============================================================================
# 测试 9: 频繁访问不退化
# ============================================================================

def test_no_regression():
    """1000 次访问不退化."""
    import mg
    t0 = time.time()
    for _ in range(1000):
        _ = mg.boot
        _ = mg.aegis
        _ = mg.architect
    elapsed = (time.time() - t0) * 1000
    avg = elapsed / 3000
    assert avg < 0.1, f"avg access {avg:.3f}ms, expected < 0.1ms"
    print(f"  [OK] 3000 lazy access: {elapsed:.2f}ms total, {avg:.4f}ms avg")


# ============================================================================
# 测试 10: 不影响 _EAGER 重复
# ============================================================================

def test_eager_dedup():
    """_EAGER 不被 lazy 重新定义."""
    import mg
    # 拿几次都返回同一对象
    p1 = mg.PROJECT_ROOT
    p2 = mg.PROJECT_ROOT
    assert p1 is p2
    # 不会触发 lazy
    assert "PROJECT_ROOT" not in mg._lazy_cache
    print("  [OK] _EAGER not lazy-cached")


# ============================================================================
# 入口
# ============================================================================

def main() -> int:
    tests = [
        test_import_time,
        test_eager_api,
        test_lazy_dispatch,
        test_lazy_submodules,
        test_dir_includes_lazy,
        test_unknown_attribute,
        test_boot_still_works,
        test_cache_consistency,
        test_no_regression,
        test_eager_dedup,
    ]
    print("=" * 60)
    print("MG W30: 懒加载框架 (PEP 562) 测试")
    print("=" * 60)
    passed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W30 Lazy Framework tests passed")
        return 0
    print(f"[FAIL] {len(tests) - passed} tests failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
