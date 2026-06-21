"""W27 D5 LLM Judge 测试."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_verdict_enum() -> bool:
    """JudgeVerdict 5 态."""
    from mg.judge import JudgeVerdict
    assert JudgeVerdict.PASS.value == "pass"
    assert JudgeVerdict.FAIL.value == "fail"
    assert JudgeVerdict.WARN.value == "warn"
    assert JudgeVerdict.NEEDS_REVIEW.value == "needs_review"
    assert JudgeVerdict.UNKNOWN.value == "unknown"
    print("  [PASS] test_verdict_enum")
    return True


def test_result_to_dict() -> bool:
    """JudgeResult.to_dict."""
    from mg.judge import JudgeResult, JudgeVerdict
    r = JudgeResult(verdict=JudgeVerdict.PASS, score=90, confidence=0.9,
                    reasoning="ok", source="rule", details={"k": 1})
    d = r.to_dict()
    assert d["verdict"] == "pass"
    assert d["score"] == 90
    print("  [PASS] test_result_to_dict")
    return True


def test_rule_judge_score() -> bool:
    """规则裁判 - score 模式."""
    from mg.judge import RuleJudge, JudgeVerdict
    r = RuleJudge()
    res = r.judge("Score: 95", {})
    assert res.verdict == JudgeVerdict.PASS
    assert res.score == 95
    print("  [PASS] test_rule_judge_score")
    return True


def test_rule_judge_score_low() -> bool:
    """低分."""
    from mg.judge import RuleJudge, JudgeVerdict
    r = RuleJudge()
    res = r.judge("score = 30", {})
    assert res.verdict == JudgeVerdict.FAIL
    assert res.score == 30
    print("  [PASS] test_rule_judge_score_low")
    return True


def test_rule_judge_keyword_pass() -> bool:
    """keyword pass."""
    from mg.judge import RuleJudge, JudgeVerdict
    r = RuleJudge()
    res = r.judge("this is a pass", {})
    assert res.verdict == JudgeVerdict.PASS
    print("  [PASS] test_rule_judge_keyword_pass")
    return True


def test_rule_judge_keyword_fail() -> bool:
    """keyword fail."""
    from mg.judge import RuleJudge, JudgeVerdict
    r = RuleJudge()
    res = r.judge("this is a fail", {})
    assert res.verdict == JudgeVerdict.FAIL
    print("  [PASS] test_rule_judge_keyword_fail")
    return True


def test_rule_judge_criteria() -> bool:
    """criteria 校验."""
    from mg.judge import RuleJudge, JudgeVerdict
    r = RuleJudge()
    res = r.judge("contains 'must' keyword", {"must": "test"})
    assert res.verdict == JudgeVerdict.PASS  # criteria 满足
    print("  [PASS] test_rule_judge_criteria")
    return True


def test_rule_judge_criteria_missing() -> bool:
    """criteria 缺失."""
    from mg.judge import RuleJudge, JudgeVerdict
    r = RuleJudge()
    res = r.judge("hello world", {"required_phrase": "foo"})
    assert res.verdict == JudgeVerdict.NEEDS_REVIEW
    print("  [PASS] test_rule_judge_criteria_missing")
    return True


def test_rule_judge_unknown() -> bool:
    """无信号."""
    from mg.judge import RuleJudge, JudgeVerdict
    r = RuleJudge()
    res = r.judge("random text", {})
    assert res.verdict == JudgeVerdict.UNKNOWN
    assert res.confidence == 0
    print("  [PASS] test_rule_judge_unknown")
    return True


def test_mock_llm_judge_pass() -> bool:
    """Mock LLM PASS."""
    from mg.judge import MockLLMJudge, JudgeVerdict
    j = MockLLMJudge()
    r = j.judge("verdict: pass", {})
    assert r.verdict == JudgeVerdict.PASS
    assert r.source == "llm"
    print("  [PASS] test_mock_llm_judge_pass")
    return True


def test_mock_llm_judge_score() -> bool:
    """Mock LLM score."""
    from mg.judge import MockLLMJudge, JudgeVerdict
    j = MockLLMJudge()
    r = j.judge("score: 85", {})
    assert r.score == 85
    assert r.verdict == JudgeVerdict.PASS
    print("  [PASS] test_mock_llm_judge_score")
    return True


def test_mock_llm_judge_records_calls() -> bool:
    """Mock 记录 calls."""
    from mg.judge import MockLLMJudge
    j = MockLLMJudge()
    j.judge("p1", {"k": "v"})
    j.judge("p2", {"k2": "v2"})
    assert len(j.calls) == 2
    assert j.calls[0][0] == "p1"
    print("  [PASS] test_mock_llm_judge_records_calls")
    return True


def test_mock_llm_custom_response() -> bool:
    """自定义 Mock response."""
    from mg.judge import MockLLMJudge, JudgeVerdict, JudgeResult
    j = MockLLMJudge(response_fn=lambda p, c: JudgeResult(
        verdict=JudgeVerdict.PASS, score=100, confidence=1, reasoning="always pass", source="llm",
    ))
    r = j.judge("anything", {})
    assert r.score == 100
    print("  [PASS] test_mock_llm_custom_response")
    return True


def test_hybrid_judge_no_llm() -> bool:
    """Hybrid 无 LLM -> 走 rule."""
    from mg.judge import HybridJudge
    h = HybridJudge(llm=None)
    r = h.judge("Score: 95", {})
    assert r.source == "rule_only"
    assert r.score == 95
    print("  [PASS] test_hybrid_judge_no_llm")
    return True


def test_hybrid_judge_agree() -> bool:
    """Hybrid 一致."""
    from mg.judge import HybridJudge, MockLLMJudge, JudgeVerdict
    h = HybridJudge(llm=MockLLMJudge())
    r = h.judge("Score: 95, verdict: pass", {})
    assert r.source == "hybrid"
    assert r.verdict == JudgeVerdict.PASS
    print("  [PASS] test_hybrid_judge_agree")
    return True


def test_hybrid_judge_disagree() -> bool:
    """Hybrid 不一致 -> 降级 rule."""
    from mg.judge import HybridJudge, MockLLMJudge, JudgeVerdict
    # LLM 会看到 score: 90, rule 看到 score: 30 (因为文本里有 score 模式)
    # LLM 说 pass, rule 看到 score=30 (FAIL), 不一致
    h = HybridJudge(llm=MockLLMJudge())
    r = h.judge("score: 30 verdict: pass", {})
    assert r.source == "rule_override"
    assert r.verdict == JudgeVerdict.FAIL  # rule 赢
    print("  [PASS] test_hybrid_judge_disagree")
    return True


def test_hybrid_judge_llm_error() -> bool:
    """LLM 抛异常 -> 降级 rule."""
    from mg.judge import HybridJudge
    class BadLLM:
        def judge(self, prompt, criteria):
            raise RuntimeError("LLM offline")
    h = HybridJudge(llm=BadLLM())
    r = h.judge("Score: 90", {})
    assert "llm_error" in r.details
    assert r.score == 90
    print("  [PASS] test_hybrid_judge_llm_error")
    return True


def test_build_judge_prompt() -> bool:
    """build_judge_prompt."""
    from mg.judge import build_judge_prompt
    p = build_judge_prompt("hello", {"x": 1}, "请判断")
    assert "hello" in p
    assert "x: 1" in p
    assert "verdict" in p.lower()
    print("  [PASS] test_build_judge_prompt")
    return True


def test_score_to_verdict() -> bool:
    """分数 -> verdict."""
    from mg.judge import score_to_verdict, JudgeVerdict
    assert score_to_verdict(95) == JudgeVerdict.PASS
    assert score_to_verdict(70) == JudgeVerdict.WARN
    assert score_to_verdict(30) == JudgeVerdict.FAIL
    assert score_to_verdict(50) == JudgeVerdict.WARN  # 50 = WARN
    print("  [PASS] test_score_to_verdict")
    return True


def test_hash_criteria() -> bool:
    """hash criteria."""
    from mg.judge import hash_criteria
    h1 = hash_criteria({"a": 1, "b": 2})
    h2 = hash_criteria({"b": 2, "a": 1})  # 顺序不同
    h3 = hash_criteria({"a": 1, "b": 3})
    assert h1 == h2  # 顺序无关
    assert h1 != h3
    assert len(h1) == 8
    print("  [PASS] test_hash_criteria")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W27 D5 LLM Judge Tests")
    print("=" * 60)
    tests = [
        test_verdict_enum,
        test_result_to_dict,
        test_rule_judge_score,
        test_rule_judge_score_low,
        test_rule_judge_keyword_pass,
        test_rule_judge_keyword_fail,
        test_rule_judge_criteria,
        test_rule_judge_criteria_missing,
        test_rule_judge_unknown,
        test_mock_llm_judge_pass,
        test_mock_llm_judge_score,
        test_mock_llm_judge_records_calls,
        test_mock_llm_custom_response,
        test_hybrid_judge_no_llm,
        test_hybrid_judge_agree,
        test_hybrid_judge_disagree,
        test_hybrid_judge_llm_error,
        test_build_judge_prompt,
        test_score_to_verdict,
        test_hash_criteria,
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
        print("[OK] All LLM Judge tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
