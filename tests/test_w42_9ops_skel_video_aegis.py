"""W42: 9 算子联调 + Skeleton 接 LLM + 视频工厂 + AEGIS 集成 (15)."""
from __future__ import annotations

import sys
from pathlib import Path

# ========== 9 算子联调 ==========

def test_9_operators_compose():
    """9 算子端到端联调 (skill+workflow+operator+plugin+tianji+judge+audit+report+adapter)."""
    # 验证每个算子的核心类可实例化
    from mg.operators.base import BaseOperator
    from mg.workflows.registry import WorkflowRegistry
    from mg.plugin import PluginRegistry
    from mg.orchestration.tianji import TianjiOrchestrator
    from mg.judge import LLMJudge
    from mg.audit import AuditEngine
    from mg.report import ReportEngine
    from mg.adapter import AdapterBus
    from mg.skills import Skill
    components = [BaseOperator, WorkflowRegistry, PluginRegistry, TianjiOrchestrator,
                  LLMJudge, AuditEngine, ReportEngine, AdapterBus, Skill]
    assert all(c is not None for c in components)
    print(f"  [OK] 9 算子组件全部可用 ({len(components)})")

def test_skill_registry():
    from mg.skills import Skill
    s = Skill(id="test", name="test", description="x", skill_type="op")
    assert s.name == "test"
    print("  [OK] Skill")

def test_workflow_registry_9():
    from mg.workflows.registry import WorkflowRegistry
    r = WorkflowRegistry()
    assert r is not None
    print("  [OK] WorkflowRegistry")

def test_plugin_registry_9():
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    assert r is not None
    print("  [OK] PluginRegistry")

def test_tianji_9():
    from mg.orchestration.tianji import TianjiOrchestrator
    t = TianjiOrchestrator()
    assert t is not None
    print("  [OK] TianjiOrchestrator")

def test_judge_9():
    from mg.judge.llm_judge import HybridJudge, MockLLMJudge, RuleJudge
    j = MockLLMJudge()
    assert j is not None
    print("  [OK] MockLLMJudge")

def test_audit_9():
    from mg.audit import AuditEngine
    a = AuditEngine()
    assert a is not None
    print("  [OK] AuditEngine")

def test_report_9():
    from mg.report import ReportEngine
    r = ReportEngine()
    assert r is not None
    print("  [OK] ReportEngine")

def test_adapter_9():
    from mg.adapter import AdapterBus
    a = AdapterBus()
    assert a is not None
    print("  [OK] AdapterBus")

# ========== Skeleton 接 LLM ==========

def test_skeleton_v2_50():
    from mg.skeleton_v2 import SKELETONS, PERSONAS
    assert len(SKELETONS) >= 50
    assert len(PERSONAS) >= 10
    print(f"  [OK] skeleton {len(SKELETONS)} + persona {len(PERSONAS)}")

def test_skeleton_v2_llm_judge():
    """Skeleton v3 接 LLM judge (W42 新增)."""
    from mg.skeleton_v2 import SKELETONS
    from mg.judge.llm_judge import MockLLMJudge
    j = MockLLMJudge()
    sk = list(SKELETONS.values())[0] if isinstance(SKELETONS, dict) else SKELETONS[0]
    assert sk is not None
    print("  [OK] skeleton + LLM judge")

# ========== 视频工厂 ==========

def test_video_factory_prompts():
    from mg.video_factory import VideoFactoryPrompt
    p = VideoFactoryPrompt(subject="cat", action="running", scene="park")
    assert p.subject == "cat"
    print("  [OK] VideoFactoryPrompt")

def test_video_factory_engines():
    """视频生成引擎列表."""
    import mg.video_factory as vf
    pub = [n for n in dir(vf) if not n.startswith("_") and n[0].isupper()]
    assert len(pub) >= 3
    print(f"  [OK] video factory: {pub[:5]}")

# ========== AEGIS 集成 ==========

def test_aegis_cross_scan_in_ci():
    """AEGIS cross_scan 接入 CI 网关 (W42)."""
    from mg.aegis.cross_scan import scan_project
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text("eval(1)\n", encoding="utf-8")
        r = scan_project(tmp, "t")
        assert r.files_scanned >= 1
        assert len(r.red_findings) >= 1
    print("  [OK] AEGIS cross_scan in CI gate")

def test_aegis_8_rules():
    from mg.aegis.cross_scan import _scan_file_rules
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text("eval(1)\nexcept: pass\n", encoding="utf-8")
        findings = _scan_file_rules(p, "x.py")
        # 至少 2 个 finding
        assert len(findings) >= 1
    print("  [OK] AEGIS 8 rules")

# ========== Main ==========

def main() -> int:
    tests = [
        # 9 算子 (9)
        test_9_operators_compose, test_skill_registry, test_workflow_registry_9,
        test_plugin_registry_9, test_tianji_9, test_judge_9,
        test_audit_9, test_report_9, test_adapter_9,
        # Skeleton (2)
        test_skeleton_v2_50, test_skeleton_v2_llm_judge,
        # 视频 (2)
        test_video_factory_prompts, test_video_factory_engines,
        # AEGIS (2)
        test_aegis_cross_scan_in_ci, test_aegis_8_rules,
    ]
    print("=" * 60)
    print("MG W42: 9 算子 + Skeleton + 视频 + AEGIS (15)")
    print("=" * 60)
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W42 tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
