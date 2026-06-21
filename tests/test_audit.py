"""W27 D2 Audit Engine 测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_audit_level_enum() -> bool:
    """AuditLevel 4 态."""
    from mg.audit import AuditLevel
    assert AuditLevel.INFO.value == "info"
    assert AuditLevel.WARN.value == "warn"
    assert AuditLevel.ERROR.value == "error"
    assert AuditLevel.CRITICAL.value == "critical"
    print("  [PASS] test_audit_level_enum")
    return True


def test_audit_category_enum() -> bool:
    """AuditCategory 6 态."""
    from mg.audit import AuditCategory
    assert AuditCategory.SECURITY.value == "security"
    assert AuditCategory.COMPLIANCE.value == "compliance"
    assert AuditCategory.QUALITY.value == "quality"
    assert AuditCategory.POLICY.value == "policy"
    assert AuditCategory.BUSINESS.value == "business"
    assert AuditCategory.CUSTOM.value == "custom"
    print("  [PASS] test_audit_category_enum")
    return True


def test_finding_to_dict() -> bool:
    """AuditFinding.to_dict."""
    from mg.audit import AuditFinding, AuditLevel, AuditCategory
    f = AuditFinding(
        rule_id="X1", level=AuditLevel.ERROR, category=AuditCategory.SECURITY,
        title="t", detail="d", target="x.py", source="me",
        evidence={"k": "v"}, timestamp_ms=1000,
    )
    d = f.to_dict()
    assert d["rule_id"] == "X1"
    assert d["level"] == "error"
    assert d["category"] == "security"
    assert d["evidence"] == {"k": "v"}
    print("  [PASS] test_finding_to_dict")
    return True


def test_rule_to_dict() -> bool:
    """AuditRule.to_dict."""
    from mg.audit import AuditRule, AuditLevel, AuditCategory
    r = AuditRule(
        rule_id="R1", name="n", category=AuditCategory.QUALITY,
        level=AuditLevel.WARN, description="d", tags=["x"],
    )
    d = r.to_dict()
    assert d["rule_id"] == "R1"
    assert d["tags"] == ["x"]
    print("  [PASS] test_rule_to_dict")
    return True


def test_engine_add_rule() -> bool:
    """加规则."""
    from mg.audit import AuditEngine, AuditRule, AuditLevel, AuditCategory
    eng = AuditEngine()
    r = AuditRule(rule_id="R1", name="n", category=AuditCategory.QUALITY,
                  level=AuditLevel.WARN, check=lambda d, c: [])
    eng.add_rule(r)
    assert "R1" in eng.rules
    print("  [PASS] test_engine_add_rule")
    return True


def test_engine_add_rule_no_check() -> bool:
    """加规则无 check 报错."""
    from mg.audit import AuditEngine, AuditRule, AuditLevel, AuditCategory
    eng = AuditEngine()
    r = AuditRule(rule_id="R1", name="n", category=AuditCategory.QUALITY, level=AuditLevel.WARN)
    try:
        eng.add_rule(r)
        assert False, "should raise"
    except ValueError:
        pass
    print("  [PASS] test_engine_add_rule_no_check")
    return True


def test_engine_decorator() -> bool:
    """@rule 装饰器."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("D1", "detect_x", AuditCategory.QUALITY, AuditLevel.WARN)
    def check(d, c):
        if d.get("x"):
            return [AuditFinding(rule_id="D1", level=AuditLevel.WARN,
                                 category=AuditCategory.QUALITY, title="x found")]
        return []
    r = eng.audit("t1", {"x": 1})
    assert len(r.findings) == 1
    assert r.findings[0].title == "x found"
    print("  [PASS] test_engine_decorator")
    return True


def test_engine_audit_pass() -> bool:
    """无 finding = pass."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory
    eng = AuditEngine()
    @eng.rule("D1", "ok", AuditCategory.QUALITY, AuditLevel.INFO)
    def check(d, c):
        return []
    r = eng.audit("t", {})
    assert r.passed is True
    assert r.findings == []
    print("  [PASS] test_engine_audit_pass")
    return True


def test_engine_audit_fail() -> bool:
    """有 critical = fail."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.CRITICAL)
    def check(d, c):
        return [AuditFinding(rule_id="D1", level=AuditLevel.CRITICAL,
                             category=AuditCategory.QUALITY, title="critical bug")]
    r = eng.audit("t", {})
    assert r.passed is False
    assert r.by_level.get("critical") == 1
    print("  [PASS] test_engine_audit_fail")
    return True


def test_engine_rule_crash() -> bool:
    """rule 抛异常 -> 自身捕获, 标 warn."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.INFO)
    def check(d, c):
        raise RuntimeError("boom")
    r = eng.audit("t", {})
    assert any("crashed" in f.title for f in r.findings)
    print("  [PASS] test_engine_rule_crash")
    return True


def test_engine_subengine() -> bool:
    """子引擎."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    sub = AuditEngine()
    @sub.rule("S1", "x", AuditCategory.QUALITY, AuditLevel.WARN)
    def check(d, c):
        return [AuditFinding(rule_id="S1", level=AuditLevel.WARN,
                             category=AuditCategory.QUALITY, title="from sub")]
    eng.add_subengine("sub1", sub)
    r = eng.audit("t", {})
    assert any(f.source == "sub1" for f in r.findings)
    print("  [PASS] test_engine_subengine")
    return True


def test_engine_compare_consistent() -> bool:
    """多源对比 - 一致."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.INFO)
    def check(d, c):
        return [AuditFinding(rule_id="D1", level=AuditLevel.INFO,
                             category=AuditCategory.QUALITY, title="ok")]
    r = eng.compare("t", [("src1", {}), ("src2", {})])
    # D1 在两个 source 都有, 一致, 无 COMPARE- finding
    compare_findings = [f for f in r.findings if f.rule_id.startswith("COMPARE-")]
    assert len(compare_findings) == 0
    print("  [PASS] test_engine_compare_consistent")
    return True


def test_engine_compare_inconsistent() -> bool:
    """多源对比 - 不一致."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.INFO)
    def check(d, c):
        if d.get("flag"):
            return [AuditFinding(rule_id="D1", level=AuditLevel.INFO,
                                 category=AuditCategory.QUALITY, title="detected")]
        return []
    r = eng.compare("t", [("src1", {"flag": True}), ("src2", {"flag": False})])
    compare_findings = [f for f in r.findings if f.rule_id.startswith("COMPARE-")]
    assert len(compare_findings) == 1
    assert "Inconsistency" in compare_findings[0].title
    print("  [PASS] test_engine_compare_inconsistent")
    return True


def test_report_compute_stats() -> bool:
    """compute_stats."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.WARN)
    def check(d, c):
        return [AuditFinding(rule_id="D1", level=AuditLevel.WARN,
                             category=AuditCategory.QUALITY, title="t")]
    r = eng.audit("t", {})
    assert r.by_level == {"warn": 1}
    assert r.by_category == {"quality": 1}
    assert r.passed is True  # warn 不算 fail
    print("  [PASS] test_report_compute_stats")
    return True


def test_report_to_dict() -> bool:
    """to_dict 完整."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.WARN)
    def check(d, c):
        return [AuditFinding(rule_id="D1", level=AuditLevel.WARN,
                             category=AuditCategory.QUALITY, title="t")]
    r = eng.audit("t", {})
    d = r.to_dict()
    assert "findings" in d
    assert "by_level" in d
    print("  [PASS] test_report_to_dict")
    return True


def test_render_markdown() -> bool:
    """render_markdown."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.ERROR)
    def check(d, c):
        return [AuditFinding(rule_id="D1", level=AuditLevel.ERROR,
                             category=AuditCategory.QUALITY, title="bad thing")]
    r = eng.audit("target_x", {})
    md = eng.render_markdown(r)
    assert "# Audit Report: target_x" in md
    assert "FAIL" in md
    assert "bad thing" in md
    print("  [PASS] test_render_markdown")
    return True


def test_render_markdown_pass() -> bool:
    """无 finding 渲染."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.INFO)
    def check(d, c):
        return []
    r = eng.audit("t", {})
    md = eng.render_markdown(r)
    assert "PASS" in md
    assert "Findings**: 0" in md
    print("  [PASS] test_render_markdown_pass")
    return True


def test_save_report() -> bool:
    """save to JSON."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("D1", "x", AuditCategory.QUALITY, AuditLevel.WARN)
    def check(d, c):
        return [AuditFinding(rule_id="D1", level=AuditLevel.WARN,
                             category=AuditCategory.QUALITY, title="t")]
    r = eng.audit("t", {})
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "audit.json"
        eng.save(r, p)
        assert p.exists()
    print("  [PASS] test_save_report")
    return True


def test_multi_category_findings() -> bool:
    """多 category 分类."""
    from mg.audit import AuditEngine, AuditLevel, AuditCategory, AuditFinding
    eng = AuditEngine()
    @eng.rule("S1", "x", AuditCategory.SECURITY, AuditLevel.CRITICAL)
    def s(d, c):
        return [AuditFinding(rule_id="S1", level=AuditLevel.CRITICAL,
                             category=AuditCategory.SECURITY, title="sec")]
    @eng.rule("Q1", "x", AuditCategory.QUALITY, AuditLevel.WARN)
    def q(d, c):
        return [AuditFinding(rule_id="Q1", level=AuditLevel.WARN,
                             category=AuditCategory.QUALITY, title="qual")]
    r = eng.audit("t", {})
    assert r.by_category.get("security") == 1
    assert r.by_category.get("quality") == 1
    assert r.by_level.get("critical") == 1
    assert r.passed is False
    print("  [PASS] test_multi_category_findings")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W27 D2 Audit Engine Tests")
    print("=" * 60)
    tests = [
        test_audit_level_enum,
        test_audit_category_enum,
        test_finding_to_dict,
        test_rule_to_dict,
        test_engine_add_rule,
        test_engine_add_rule_no_check,
        test_engine_decorator,
        test_engine_audit_pass,
        test_engine_audit_fail,
        test_engine_rule_crash,
        test_engine_subengine,
        test_engine_compare_consistent,
        test_engine_compare_inconsistent,
        test_report_compute_stats,
        test_report_to_dict,
        test_render_markdown,
        test_render_markdown_pass,
        test_save_report,
        test_multi_category_findings,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
            else:
                failed += 1
                print(f"  [FAIL] {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"  [ERROR] {t.__name__}: {e}")
    print()
    if failed == 0:
        print(f"Total: {passed} tests")
        print("[OK] All Audit Engine tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
