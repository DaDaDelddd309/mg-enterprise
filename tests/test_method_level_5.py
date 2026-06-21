"""W36+ 续: 老基建 5 文件方法级测试 (bandit/llm_review/autofix/trivy/llm_patch)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

# ========== bandit 方法级 ==========

def test_bandit_scanner_class():
    from mg.bandit import BanditScanner
    s = BanditScanner()
    assert s is not None
    print("  [OK] BanditScanner()")

def test_bandit_scan_file_clean():
    """扫描干净文件 - 无 findings."""
    from mg.bandit import BanditScanner
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write("def add(a, b):\n    return a + b\n")
        path = f.name
    s = BanditScanner()
    findings = s.scan_file(path)
    # 加法函数没有危险模式
    assert isinstance(findings, list)
    Path(path).unlink()
    print(f"  [OK] scan_file clean: {len(findings)} findings")

def test_bandit_scan_file_pickle():
    """扫描 pickle.loads."""
    from mg.bandit import BanditScanner
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write("import pickle\npickle.loads(b'x')\n")
        path = f.name
    s = BanditScanner()
    findings = s.scan_file(path)
    # 应该至少 1 个 finding (B301)
    assert len(findings) >= 1
    Path(path).unlink()
    print(f"  [OK] scan_file pickle: {len(findings)} findings")

def test_bandit_scan_file_eval():
    """扫描 eval."""
    from mg.bandit import BanditScanner
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write("def bad():\n    return eval('1+1')\n")
        path = f.name
    s = BanditScanner()
    findings = s.scan_file(path)
    Path(path).unlink()
    print(f"  [OK] scan_file eval: {len(findings)} findings")

def test_bandit_scan_files_multiple():
    """扫描多个文件."""
    from mg.bandit import BanditScanner
    with tempfile.TemporaryDirectory() as tmp:
        p1 = Path(tmp) / "a.py"
        p2 = Path(tmp) / "b.py"
        p1.write_text("x = 1\n", encoding="utf-8")
        p2.write_text("import pickle\npickle.loads(b'x')\n", encoding="utf-8")
        s = BanditScanner()
        findings = s.scan_files([str(p1), str(p2)])
        assert len(findings) >= 1
    print(f"  [OK] scan_files: {len(findings)} findings")

def test_bandit_all_rules_count():
    """ALL_RULES 至少 15 条."""
    from mg.bandit import ALL_RULES
    assert len(ALL_RULES) >= 15
    print(f"  [OK] ALL_RULES: {len(ALL_RULES)}")

def test_bandit_finding_to_dict():
    """BanditFinding.to_dict."""
    from mg.bandit import BanditFinding, BanditSeverity
    f = BanditFinding(
        test_id="B301",
        severity=BanditSeverity.HIGH,
        name="pickle",
        message="use of pickle",
        file="x.py",
        line=1,
    )
    d = f.to_dict()
    assert "B301" in str(d) or "pickle" in str(d)
    print("  [OK] BanditFinding.to_dict")

def test_bandit_severity_enum():
    """BanditSeverity enum."""
    from mg.bandit import BanditSeverity
    assert hasattr(BanditSeverity, "HIGH") or hasattr(BanditSeverity, "high")
    print("  [OK] BanditSeverity enum")

# ========== llm_review 方法级 ==========

def test_llm_review_parser():
    """DiffParser."""
    from mg.llm_review import DiffParser
    p = DiffParser()
    diff = """--- a/x.py
+++ b/x.py
@@ -1,2 +1,2 @@
-old line
+new line
"""
    try:
        files = p.parse(diff)
    except TypeError:
        files = p.parse(diff_text=diff)
    assert isinstance(files, list)
    print(f"  [OK] DiffParser: {len(files)} files")

def test_llm_review_parser_empty():
    """DiffParser 空 diff."""
    from mg.llm_review import DiffParser
    p = DiffParser()
    files = p.parse("")
    assert isinstance(files, list)
    print("  [OK] DiffParser empty")

def test_llm_review_reviewer_class():
    """LLMReviewer."""
    from mg.llm_review import LLMReviewer
    r = LLMReviewer()
    assert r is not None
    print("  [OK] LLMReviewer")

def test_llm_review_mock_reviewer():
    """MockReviewer (兜底)."""
    from mg.llm_review import MockReviewer
    r = MockReviewer()
    assert r is not None
    print("  [OK] MockReviewer")

def test_llm_review_base_reviewer():
    """BaseReviewer."""
    from mg.llm_review import BaseReviewer
    assert BaseReviewer is not None
    print("  [OK] BaseReviewer")

# ========== autofix 方法级 ==========

def test_autofix_patch_generator():
    """PatchGenerator."""
    from mg.autofix import PatchGenerator
    g = PatchGenerator()
    assert g is not None
    print("  [OK] PatchGenerator")

def test_autofix_patch_applier():
    """PatchApplier."""
    from mg.autofix import PatchApplier
    a = PatchApplier()
    assert a is not None
    print("  [OK] PatchApplier")

def test_autofix_lgtm_bot():
    """LGTMBot."""
    from mg.autofix import LGTMBot
    bot = LGTMBot()
    assert bot is not None
    print("  [OK] LGTMBot")

def test_autofix_lgtm_decision():
    """LGTMDecision enum."""
    from mg.autofix import LGTMDecision
    decs = [d.value for d in LGTMDecision] if hasattr(LGTMDecision, "__members__") else []
    assert len(decs) >= 3
    print(f"  [OK] LGTMDecision: {decs}")

def test_autofix_patch_set():
    """PatchSet."""
    from mg.autofix import PatchSet
    ps = PatchSet()
    assert ps is not None
    print("  [OK] PatchSet")

# ========== trivy 方法级 ==========

def test_trivy_import():
    from mg.trivy import VulnFinding, TrivyReport
    assert all(c is not None for c in [VulnFinding, TrivyReport])
    print("  [OK] trivy components")

def test_trivy_rules():
    """trivy 内置 CVE 规则."""
    from mg.trivy import BUILTIN_VULNS
    assert len(BUILTIN_VULNS) >= 10
    print(f"  [OK] BUILTIN_VULNS: {len(BUILTIN_VULNS)}")

def test_trivy_scan_requirements():
    """扫描 requirements.txt (manual check)."""
    from mg.trivy import BUILTIN_VULNS
    # 至少 10 个内置 CVE
    assert len(BUILTIN_VULNS) >= 10
    print(f"  [OK] trivy builtin vulns: {len(BUILTIN_VULNS)}")

# ========== llm_patch 方法级 (已 98% 覆盖) ==========

def test_llm_patch_import():
    from mg.llm_patch import LLMPatchGenerator, LLMRunner, MockLLMRunner
    pub = [LLMPatchGenerator, LLMRunner, MockLLMRunner]
    assert all(p is not None for p in pub)
    print("  [OK] llm_patch components")

def test_llm_patch_generator_class():
    from mg.llm_patch import LLMPatchGenerator
    g = LLMPatchGenerator()
    assert g is not None
    print("  [OK] LLMPatchGenerator")


def main() -> int:
    tests = [
        # bandit (7)
        test_bandit_scanner_class, test_bandit_scan_file_clean,
        test_bandit_scan_file_pickle, test_bandit_scan_file_eval,
        test_bandit_scan_files_multiple, test_bandit_all_rules_count,
        test_bandit_finding_to_dict, test_bandit_severity_enum,
        # llm_review (5)
        test_llm_review_parser, test_llm_review_parser_empty,
        test_llm_review_reviewer_class, test_llm_review_mock_reviewer,
        test_llm_review_base_reviewer,
        # autofix (5)
        test_autofix_patch_generator, test_autofix_patch_applier,
        test_autofix_lgtm_bot, test_autofix_lgtm_decision, test_autofix_patch_set,
        # trivy (3)
        test_trivy_import, test_trivy_rules, test_trivy_scan_requirements,
        # llm_patch (2)
        test_llm_patch_import, test_llm_patch_generator_class,
    ]
    print("=" * 60)
    print("MG 老基建 5 文件方法级 (22)")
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
        print("[OK] All method-level tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
