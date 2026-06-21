"""W19 LLM Patch 测试."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_patch_source_enum() -> bool:
    """PatchSource 3 态."""
    from mg.llm_patch import PatchSource
    assert PatchSource.RULE.value == "rule"
    assert PatchSource.LLM.value == "llm"
    assert PatchSource.HYBRID.value == "hybrid"
    print("  [PASS] test_patch_source_enum")
    return True


def test_diff_hunk_to_dict() -> bool:
    """DiffHunk.to_dict."""
    from mg.llm_patch import DiffHunk
    h = DiffHunk(
        file_old="a.py", file_new="a.py",
        line_start_old=10, line_start_new=10,
        lines=["-old", "+new", " ctx"],
    )
    d = h.to_dict()
    assert d["additions"] == 1
    assert d["deletions"] == 1
    print("  [PASS] test_diff_hunk_to_dict")
    return True


def test_llm_proposal_to_dict() -> bool:
    """LLMProposal.to_dict."""
    from mg.llm_patch import LLMProposal, PatchSource
    p = LLMProposal(
        file="x.py", line=10, before="a", after="b",
        explanation="fix", confidence=0.9, source=PatchSource.LLM,
    )
    d = p.to_dict()
    assert d["file"] == "x.py"
    assert d["confidence"] == 0.9
    assert d["source"] == "llm"
    print("  [PASS] test_llm_proposal_to_dict")
    return True


def test_build_patch_prompt() -> bool:
    """build_patch_prompt."""
    from mg.llm_patch import build_patch_prompt
    p = build_patch_prompt("x.py", 10, "B110: try pass", "x = input()\npass")
    assert "x.py" in p
    assert "B110" in p
    assert "input" in p
    print("  [PASS] test_build_patch_prompt")
    return True


def test_parse_llm_response_ok() -> bool:
    """parse_llm_response 标准输出."""
    from mg.llm_patch import parse_llm_response
    r = """BEFORE:
```python
hashlib.md5()
```

AFTER:
```python
hashlib.sha256()
```

EXPLANATION: weak hash"""
    parsed = parse_llm_response(r)
    assert parsed is not None
    before, after, exp = parsed
    assert "md5" in before
    assert "sha256" in after
    assert "weak hash" in exp
    print("  [PASS] test_parse_llm_response_ok")
    return True


def test_parse_llm_response_empty() -> bool:
    """parse_llm_response 空返回 None."""
    from mg.llm_patch import parse_llm_response
    assert parse_llm_response("") is None
    assert parse_llm_response("no markers here") is None
    print("  [PASS] test_parse_llm_response_empty")
    return True


def test_mock_llm_md5_to_sha256() -> bool:
    """MockLLM md5 -> sha256."""
    from mg.llm_patch import MockLLMRunner
    m = MockLLMRunner()
    out = m.complete("```python\nhashlib.md5()\n```")
    assert "sha256" in out
    assert "md5" in out  # before 还含
    print("  [PASS] test_mock_llm_md5_to_sha256")
    return True


def test_mock_llm_no_match() -> bool:
    """MockLLM 无匹配返回空."""
    from mg.llm_patch import MockLLMRunner
    m = MockLLMRunner()
    out = m.complete("```python\nx = 1\n```")
    assert out == ""
    print("  [PASS] test_mock_llm_no_match")
    return True


def test_llm_patch_generator() -> bool:
    """LLMPatchGenerator end-to-end."""
    from mg.llm_patch import LLMPatchGenerator, PatchSource
    g = LLMPatchGenerator()
    p = g.generate("x.py", 5, "B324 weak hash", "import hashlib\nhashlib.md5(data)")
    assert p is not None
    assert p.file == "x.py"
    assert p.source == PatchSource.LLM
    assert p.confidence > 0
    assert "md5" in p.before
    assert "sha256" in p.after
    print("  [PASS] test_llm_patch_generator")
    return True


def test_llm_patch_generator_no_match() -> bool:
    """LLMPatchGenerator 无匹配返回 None."""
    from mg.llm_patch import LLMPatchGenerator
    g = LLMPatchGenerator()
    p = g.generate("x.py", 5, "n/a", "x = 1\ny = 2")
    # Mock 无规则匹配, parse 不到完整, 返回 None
    assert p is None
    print("  [PASS] test_llm_patch_generator_no_match")
    return True


def test_parse_unified_diff() -> bool:
    """parse_unified_diff."""
    from mg.llm_patch import parse_unified_diff
    diff = """--- a/x.py
+++ b/x.py
@@ -1,3 +1,3 @@
 x = 1
-y = 2
+y = 3
 z = 4
"""
    hunks = parse_unified_diff(diff)
    assert len(hunks) == 1
    h = hunks[0]
    assert h.file_old == "a/x.py"
    assert h.file_new == "b/x.py"
    assert h.line_start_old == 1
    assert h.line_start_new == 1
    assert sum(1 for l in h.lines if l.startswith("+")) == 1
    assert sum(1 for l in h.lines if l.startswith("-")) == 1
    print("  [PASS] test_parse_unified_diff")
    return True


def test_parse_unified_diff_multi_hunks() -> bool:
    """parse_unified_diff 多个 hunk."""
    from mg.llm_patch import parse_unified_diff
    diff = """--- a/x.py
+++ b/x.py
@@ -1,2 +1,2 @@
-a
+b
@@ -10,2 +10,2 @@
-c
+d
"""
    hunks = parse_unified_diff(diff)
    assert len(hunks) == 2
    assert hunks[1].line_start_old == 10
    print("  [PASS] test_parse_unified_diff_multi_hunks")
    return True


def test_diff_to_proposal() -> bool:
    """diff hunk -> proposal."""
    from mg.llm_patch import DiffHunk, diff_to_proposal
    h = DiffHunk(
        file_old="x.py", file_new="x.py",
        line_start_old=5, line_start_new=5,
        lines=["-old", "+new"],
    )
    p = diff_to_proposal(h)
    assert p is not None
    assert "old" in p.before
    assert "new" in p.after
    assert p.confidence == 1.0
    print("  [PASS] test_diff_to_proposal")
    return True


def test_diff_to_proposal_no_change() -> bool:
    """diff 无变化返回 None."""
    from mg.llm_patch import DiffHunk, diff_to_proposal
    h = DiffHunk(
        file_old="x.py", file_new="x.py",
        line_start_old=5, line_start_new=5,
        lines=[" same"],
    )
    assert diff_to_proposal(h) is None
    print("  [PASS] test_diff_to_proposal_no_change")
    return True


def test_llm_patch_with_custom_runner() -> bool:
    """自定义 runner 注入."""
    from mg.llm_patch import LLMPatchGenerator, LLMRunner

    class CustomRunner:
        def complete(self, prompt: str) -> str:
            return """BEFORE:
```python
foo()
```

AFTER:
```python
bar()
```

EXPLANATION: rename"""

    g = LLMPatchGenerator(runner=CustomRunner())
    p = g.generate("x.py", 1, "n/a", "foo()")
    assert p is not None
    assert "bar" in p.after
    print("  [PASS] test_llm_patch_with_custom_runner")
    return True


def test_patch_source_priority() -> bool:
    """source 优先级 RULE > LLM > HYBRID."""
    from mg.llm_patch import PatchSource
    # diff 来的总是 RULE
    # generator 没匹配的 LLM
    # 规则+LLM 都生效的 HYBRID (W20 用)
    assert PatchSource.RULE.value != PatchSource.LLM.value
    print("  [PASS] test_patch_source_priority")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W19 LLM Patch Tests")
    print("=" * 60)
    tests = [
        test_patch_source_enum,
        test_diff_hunk_to_dict,
        test_llm_proposal_to_dict,
        test_build_patch_prompt,
        test_parse_llm_response_ok,
        test_parse_llm_response_empty,
        test_mock_llm_md5_to_sha256,
        test_mock_llm_no_match,
        test_llm_patch_generator,
        test_llm_patch_generator_no_match,
        test_parse_unified_diff,
        test_parse_unified_diff_multi_hunks,
        test_diff_to_proposal,
        test_diff_to_proposal_no_change,
        test_llm_patch_with_custom_runner,
        test_patch_source_priority,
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
        print("[OK] All LLM Patch tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
