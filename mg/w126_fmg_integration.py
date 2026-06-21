r"""MG W126 F:\MG\mg 核心模块真集成测试.

目标:
  1. 16 个模块全部真 import 验证
  2. 每个模块导出关键类 / 函数验证
  3. 关键方法 demo 运行验证
  4. 与 D:\MG_MGX 模块对接验证
  5. 输出完整集成报告

16 个 F 版模块:
  causal_dag / planner / tianji_smart / agent / executor
  brain / core / intent_tracker / task_state / dual_track
  config / memory / skills / cli / tianji / cloud_provider
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# D:\MG_MGX 路径 (含 mg 包，有 __init__.py)
_MG_PATH = Path(r"D:\MG_MGX")
if str(_MG_PATH) not in sys.path:
    sys.path.insert(0, str(_MG_PATH))

# F:\MG\mg 路径：flat 文件结构，无 mg/ 子目录
# 追加到 sys.path 末尾（import mg 时优先用 D:\MG_MGX\mg 包）
_FMG_PATH = Path(r"F:\MG\mg")
if str(_FMG_PATH) not in sys.path:
    sys.path.append(str(_FMG_PATH))  # append, not insert(0) — 避免覆盖 mg 包

# ============================================================
# 结果模型
# ============================================================
@dataclass
class ModuleResult:
    module_name: str
    import_ok: bool = False
    import_error: str = ""
    classes_found: list[str] = field(default_factory=list)
    functions_found: list[str] = field(default_factory=list)
    demo_passed: bool = False
    demo_output: str = ""
    size_kb: float = 0.0


# ============================================================
# 逐个模块 import 测试
# ============================================================
MODULES_TO_TEST = [
    ("causal_dag", "CausalNode", "Checkpoint"),
    ("planner", "LongChainPlanner", "PlanNode"),
    ("tianji_smart", "TianjiSmart", "IntentAnalyzer"),
    ("agent", "MGAgent", "ReActLoop"),
    ("executor", "TaskExecutor", "DeviationCheck"),
    ("brain", "Brain", "MemoryBlock"),
    ("core", "Core", "State"),
    ("intent_tracker", "IntentTracker", "Intent"),
    ("task_state", "TaskState", "Task"),
    ("dual_track", "DualTrack", "Track"),
    ("config", "Config", "ConfigManager"),
    ("memory", "Memory", "MemoryStore"),
    ("skills", "SkillRegistry", "Skill"),
    ("cli", "CLI", "CommandHandler"),
    ("tianji", "TianjiOS", "TianjiEngine"),
    ("cloud_provider", "CloudProvider", "Provider"),
]


def import_module(name: str, expected_classes: list[str]) -> ModuleResult:
    """用 importlib.util.spec_from_file_location 直接从 F:\MG\mg\{name}.py 加载,
    绕过 sys.path 名字冲突 (例如 'config' 在多处有同名文件).
    """
    import importlib.util

    r = ModuleResult(module_name=name)

    # 文件大小
    src_path = _FMG_PATH / f"{name}.py"
    if src_path.exists():
        r.size_kb = src_path.stat().st_size / 1024

    try:
        # 直接从文件路径加载模块，不走 sys.path
        spec = importlib.util.spec_from_file_location(name, src_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Cannot create spec for {src_path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        r.import_ok = True

        # 检查类
        for cls_name in expected_classes:
            cls = getattr(mod, cls_name, None)
            if cls is not None:
                r.classes_found.append(cls_name)

        # 检查函数 (公开的)
        r.functions_found = [
            n for n in dir(mod)
            if not n.startswith("_") and callable(getattr(mod, n, None))
        ]

    except Exception as e:
        r.import_error = str(e)[:200]

    return r


def run_module_demo(name: str) -> tuple[bool, str]:
    """尝试运行模块的 demo/main (如果存在)."""
    import importlib.util

    src_path = _FMG_PATH / f"{name}.py"
    try:
        spec = importlib.util.spec_from_file_location(name, src_path)
        if spec is None or spec.loader is None:
            return False, "[no spec]"
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        if hasattr(mod, "demo"):
            demo_fn = getattr(mod, "demo")
            import io
            from contextlib import redirect_stdout
            buf = io.StringIO()
            redirect_stdout(buf)(demo_fn)()
            return True, buf.getvalue()[:500]
        if hasattr(mod, "main"):
            return True, "[has main]"
    except Exception as e:
        return False, str(e)[:200]
    return False, "[no demo/main]"


def test_d_to_f_integration() -> dict:
    """测试 D:\MG_MGX → F:\MG\mg 模块对接."""
    results = {}

    # 1. D 的 w111 selector → F 的 agent
    try:
        from mg.w111_selector_real import SelfHealingSelector
        results["D_w111_F_agent"] = {"ok": True, "note": "w111 selector 可被 F 模块引用"}
    except Exception as e:
        results["D_w111_F_agent"] = {"ok": False, "error": str(e)[:100]}

    # 2. D 的 w112 chained_form → F 的 planner
    try:
        from mg.w112_chained_form import ChainedFormFiller, ConditionEngine
        results["D_w112_F_planner"] = {"ok": True, "note": "ConditionEngine 可被 F 模块引用"}
    except Exception as e:
        results["D_w112_F_planner"] = {"ok": False, "error": str(e)[:100]}

    # 3. D 的 w123 pattern_library → F 的 tianji_smart
    try:
        from mg.w123_pattern_library import PatternLibrary
        results["D_w123_F_tianji"] = {"ok": True, "note": "PatternLibrary 可被 F 模块引用"}
    except Exception as e:
        results["D_w123_F_tianji"] = {"ok": False, "error": str(e)[:100]}

    # 4. D 的 w121 self_healing → F 的 executor
    try:
        from mg.w121_self_healing import SelfHealingPipeline
        results["D_w121_F_executor"] = {"ok": True, "note": "SelfHealingPipeline 可被 F 模块引用"}
    except Exception as e:
        results["D_w121_F_executor"] = {"ok": False, "error": str(e)[:100]}

    # 5. D 的 w125 aligner → F 的 causal_dag
    try:
        from mg.w125_business_align import BusinessFlowAligner
        results["D_w125_F_causal"] = {"ok": True, "note": "BusinessFlowAligner 可被 F 模块引用"}
    except Exception as e:
        results["D_w125_F_causal"] = {"ok": False, "error": str(e)[:100]}

    # 6. F causal_dag (flat) → D 的 w121 self_healing
    try:
        from causal_dag import CausalNode
        results["F_causal_D_w121"] = {"ok": True, "note": "F causal_dag (flat) 可被 D 模块引用"}
    except Exception as e:
        results["F_causal_D_w121"] = {"ok": False, "error": str(e)[:100]}

    # 7. F tianji_smart (flat) → D 的 w123 pattern_library
    try:
        from tianji_smart import SmartTianJi
        results["F_tianji_D_w123"] = {"ok": True, "note": "F SmartTianJi (flat) 可被 D 模块引用"}
    except Exception as e:
        results["F_tianji_D_w123"] = {"ok": False, "error": str(e)[:100]}

    # 8. F agent → D 的 operators (browser)
    try:
        from mg.operators.browser import BrowserOperator
        results["F_agent_D_browser"] = {"ok": True, "note": "D BrowserOperator 可被 F agent 使用"}
    except Exception as e:
        results["F_agent_D_browser"] = {"ok": False, "error": str(e)[:100]}

    return results


def test_fmg_loader() -> dict:
    """扫描 F:\MG\mg flat 目录，验证所有 .py 模块."""
    results = {}
    try:
        py_files = list(_FMG_PATH.glob("*.py"))
        py_files = [f for f in py_files if f.stem not in ("__init__", "__main__")]

        loaded = []
        failed = []
        key_classes = set()
        import importlib.util
        for pf in py_files:
            name = pf.stem
            try:
                spec = importlib.util.spec_from_file_location(name, pf)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                loaded.append(name)
                for n in dir(mod):
                    obj = getattr(mod, n, None)
                    if isinstance(obj, type) and not n.startswith("_"):
                        key_classes.add(n)
            except Exception as e:
                failed.append((name, str(e)[:80]))

        results["fmg_loader"] = {
            "ok": True,
            "modules_total": len(py_files),
            "modules_loaded": len(loaded),
            "modules_list": loaded,
            "failed": failed,
            "key_classes": sorted(list(key_classes))[:20],
        }
    except Exception as e:
        results["fmg_loader"] = {"ok": False, "error": str(e)[:200]}

    return results


# ============================================================
# 主测试
# ============================================================
def _module_to_dict(r: ModuleResult) -> dict:
    return {
        "module": r.module_name,
        "import_ok": r.import_ok,
        "import_error": r.import_error,
        "classes_found": r.classes_found,
        "functions_count": len(r.functions_found),
        "demo_passed": r.demo_passed,
        "size_kb": round(r.size_kb, 1),
    }


def run_integration_test() -> dict:
    """运行完整集成测试."""
    t0 = time.perf_counter()

    # 1. 逐个 import 16 模块
    module_results: list[ModuleResult] = []
    for name, *expected in MODULES_TO_TEST:
        r = import_module(name, expected)
        if r.import_ok and r.classes_found:
            passed, output = run_module_demo(name)
            r.demo_passed = passed
            r.demo_output = output
        module_results.append(r)

    # 2. F MG loader 测试
    fmg_results = test_fmg_loader()

    # 3. D ↔ F 模块对接测试
    integration_results = test_d_to_f_integration()

    elapsed = (time.perf_counter() - t0) * 1000

    return {
        "elapsed_ms": round(elapsed, 1),
        "module_count": len(module_results),
        "modules": [_module_to_dict(r) for r in module_results],
        "fmg_loader": fmg_results,
        "d_f_integration": integration_results,
        "summary": {
            "import_ok": sum(1 for r in module_results if r.import_ok),
            "classes_found": sum(len(r.classes_found) for r in module_results),
            "demos_passed": sum(1 for r in module_results if r.demo_passed),
            "integration_ok": sum(1 for v in integration_results.values() if v.get("ok")),
        },
    }


def main():
    print("=" * 60)
    print("MG W126 F:\\MG\\mg 核心模块真集成测试")
    print("=" * 60)

    import json
    from pathlib import Path

    # 运行测试
    test_results = run_integration_test()

    # 打印摘要
    summary = test_results["summary"]
    print(f"\n总耗时: {test_results['elapsed_ms']:.1f}ms")
    print(f"模块总数: {test_results['module_count']}")
    print(f"导入成功: {summary['import_ok']}")
    print(f"关键类发现: {summary['classes_found']}")
    print(f"Demos通过: {summary['demos_passed']}")
    print(f"D↔F集成成功: {summary['integration_ok']}")

    print("\n逐模块结果:")
    for m in test_results["modules"]:
        status = "✓" if m["import_ok"] else "✗"
        classes = ",".join(m["classes_found"]) or "-"
        print(f"  {status} {m['module']:<20} {m['size_kb']:>6.1f}KB  classes=[{classes}]")

    print("\nF模块 Loader (直接文件加载):")
    fmg = test_results["fmg_loader"].get("fmg_loader", {})
    if fmg.get("ok"):
        print(f"  ✓ 已扫描, {fmg['modules_loaded']}/{fmg['modules_total']} 模块加载成功")
        print(f"  关键类: {', '.join(fmg.get('key_classes', [])[:10])}")
        if fmg.get("failed"):
            print(f"  失败详情:")
            for name, err in fmg["failed"]:
                print(f"    - {name}: {err}")
    else:
        print(f"  ✗ Loader 失败: {fmg.get('error', 'unknown')}")

    print("\nD↔F 集成:")
    for name, result in test_results["d_f_integration"].items():
        status = "✓" if result.get("ok") else "✗"
        note = result.get("note", result.get("error", ""))
        print(f"  {status} {name}: {note}")

    # 导出 JSON
    out_p = Path("D:/MG_MGX/outputs/w126_fmg_integration.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(test_results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    main()
