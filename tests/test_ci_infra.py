"""CI 网关 + Hooks + Dashboard 测试 (W10 D6)."""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))


def test_ci_gate_imports() -> bool:
    """CI 网关能 import."""
    from scripts import ci_gate
    assert hasattr(ci_gate, "run_gate")
    assert hasattr(ci_gate, "GateResult")
    assert hasattr(ci_gate, "StageResult")
    print("  [PASS] test_ci_gate_imports (run_gate + GateResult)")
    return True


def test_ci_gate_stages() -> bool:
    """CI 网关 9 stage (W15 加 AUTOFIX, W42 加 cross_scan)."""
    from scripts.ci_gate import GateStage
    stages = list(GateStage)
    assert len(stages) == 9
    assert GateStage.AEGIS.value == "aegis"
    assert GateStage.CROSS.value == "cross"
    assert GateStage.TIANJI.value == "tianji"
    assert GateStage.LLM_REVIEW.value == "llm_review"
    assert GateStage.BANDIT.value == "bandit"
    assert GateStage.TRIVY.value == "trivy"
    assert GateStage.AUTOFIX.value == "autofix"
    assert GateStage.REGRESSION.value == "regression"
    print(f"  [PASS] test_ci_gate_stages (8 stages)")
    return True


def test_ci_gate_score_weights() -> bool:
    """CI 网关权重 (9 stage 全 skip -> 100)."""
    from scripts.ci_gate import run_gate
    r = run_gate(
        skip_aegis=True, skip_cross=True, skip_tianji=True, skip_tests=True,
        skip_llm_review=True, skip_bandit=True, skip_trivy=True, skip_autofix=True,
        skip_cross_scan=True,
    )
    # 全 skip -> 100
    assert r.overall_score == 100
    assert r.overall_pass is True
    print("  [PASS] test_ci_gate_score_weights (all skip -> 100)")
    return True


def test_ci_gate_skip_args() -> bool:
    """CI 网关 skip 参数."""
    from scripts.ci_gate import run_gate
    # 跳过 AEGIS
    r = run_gate(skip_aegis=True, skip_tests=True)
    assert r.stages[0].passed  # aegis skipped
    assert r.stages[0].details.get("skipped") is True
    print("  [PASS] test_ci_gate_skip_args (aegis skipped)")
    return True


def test_pre_commit_script() -> bool:
    """pre-commit 脚本语法正确."""
    p = BASE / "scripts" / "pre_commit.py"
    assert p.exists()
    src = p.read_text(encoding="utf-8")
    ast.parse(src)
    assert "get_staged_py_files" in src
    assert "run_aegis_on" in src
    assert "run_cross_on" in src
    print("  [PASS] test_pre_commit_script (parseable + 3 funcs)")
    return True


def test_install_hooks_script() -> bool:
    """install_hooks 脚本."""
    p = BASE / "scripts" / "install_hooks.py"
    assert p.exists()
    src = p.read_text(encoding="utf-8")
    ast.parse(src)
    assert "pre-commit" in src
    assert "HOOKS" in src
    print("  [PASS] test_install_hooks_script")
    return True


def test_cron_audit_script() -> bool:
    """cron_audit 脚本."""
    p = BASE / "scripts" / "cron_audit.py"
    assert p.exists()
    src = p.read_text(encoding="utf-8")
    ast.parse(src)
    assert "save_snapshot" in src
    assert "update_trend" in src
    assert "history" in src
    print("  [PASS] test_cron_audit_script (snapshot + trend)")
    return True


def test_dashboard_script() -> bool:
    """dashboard 脚本."""
    p = BASE / "scripts" / "render_dashboard.py"
    assert p.exists()
    src = p.read_text(encoding="utf-8")
    ast.parse(src)
    assert "render_svg_chart" in src
    assert "render_html" in src
    assert "color_for" in src
    print("  [PASS] test_dashboard_script (svg + html)")
    return True


def test_dashboard_exists() -> bool:
    """dashboard.html 存在."""
    p = BASE / "outputs" / "qa_r3" / "dashboard.html"
    assert p.exists()
    text = p.read_text(encoding="utf-8")
    assert "MG CI Gateway Dashboard" in text
    assert "<table" in text
    # svg 不一定有 (snapshots < 2 时)
    if "snapshots" in text and "<svg" not in text:
        # 1 个 snapshot 也 OK
        pass
    print("  [PASS] test_dashboard_exists (HTML)")
    return True


def test_history_trend() -> bool:
    """history/trend.json 存在."""
    p = BASE / "outputs" / "qa_r3" / "history" / "trend.json"
    assert p.exists()
    d = json.loads(p.read_text(encoding="utf-8"))
    assert "snapshots" in d
    assert len(d["snapshots"]) >= 1
    s = d["snapshots"][-1]
    assert "overall_score" in s
    print(f"  [PASS] test_history_trend ({len(d['snapshots'])} snapshot)")
    return True


def test_history_snapshot() -> bool:
    """history/ 至少 1 个快照文件."""
    d = BASE / "outputs" / "qa_r3" / "history"
    files = list(d.glob("ci_gate_*.json"))
    assert len(files) >= 1
    # 验证能 load
    sample = json.loads(files[-1].read_text(encoding="utf-8"))
    assert "overall_score" in sample
    assert "stages" in sample
    print(f"  [PASS] test_history_snapshot ({len(files)} files)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("CI 网关 + Hooks + Dashboard 测试 (W10 D6)")
    print("=" * 60)
    tests = [
        test_ci_gate_imports,
        test_ci_gate_stages,
        test_ci_gate_score_weights,
        test_ci_gate_skip_args,
        test_pre_commit_script,
        test_install_hooks_script,
        test_cron_audit_script,
        test_dashboard_script,
        test_dashboard_exists,
        test_history_trend,
        test_history_snapshot,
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
        print("[OK] All CI infrastructure tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
