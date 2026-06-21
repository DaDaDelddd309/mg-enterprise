"""
W27 D5: LLM-as-Judge 裁判层.
LLM 不是核心, 是裁判: 验证/打分/分类. 架构优先, LLM 弱依赖.
无 LLM 时, 走规则 + 启发式 fallback.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol


class JudgeVerdict(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"
    NEEDS_REVIEW = "needs_review"
    UNKNOWN = "unknown"


@dataclass
class JudgeResult:
    """裁判结果."""
    verdict: JudgeVerdict
    score: float = 0.0  # 0-100
    confidence: float = 0.0  # 0-1
    reasoning: str = ""
    source: str = "rule"  # "rule" / "llm" / "hybrid"
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "score": self.score,
            "confidence": self.confidence,
            "reasoning": self.reasoning,
            "source": self.source,
            "details": self.details,
        }


class LLMJudge(Protocol):
    """LLM 裁判接口."""
    def judge(self, prompt: str, criteria: dict) -> JudgeResult: ...


class RuleJudge:
    """基于规则的裁判 - 无 LLM 时 fallback."""

    def __init__(self) -> None:
        # 规则: keyword -> verdict
        self.keyword_rules: dict[str, tuple[JudgeVerdict, float]] = {
            "pass": (JudgeVerdict.PASS, 95.0),
            "approved": (JudgeVerdict.PASS, 95.0),
            "ok": (JudgeVerdict.PASS, 90.0),
            "fail": (JudgeVerdict.FAIL, 30.0),
            "rejected": (JudgeVerdict.FAIL, 25.0),
            "deny": (JudgeVerdict.FAIL, 20.0),
            "warn": (JudgeVerdict.WARN, 60.0),
            "concern": (JudgeVerdict.WARN, 60.0),
            "review": (JudgeVerdict.NEEDS_REVIEW, 50.0),
        }
        # 数字评分模式
        self.score_pat = re.compile(r"score[:\s=]+(\d+(?:\.\d+)?)", re.I)

    def judge(self, text: str, criteria: dict | None = None) -> JudgeResult:
        """根据文本内容 + criteria 裁判."""
        crit = criteria or {}
        t = text.lower()
        # 1. 显式 score
        m = self.score_pat.search(text)
        if m:
            s = float(m.group(1))
            if s >= 80:
                return JudgeResult(verdict=JudgeVerdict.PASS, score=s,
                                   confidence=0.9, reasoning=f"score={s}",
                                   source="rule")
            if s < 50:
                return JudgeResult(verdict=JudgeVerdict.FAIL, score=s,
                                   confidence=0.9, reasoning=f"score={s}",
                                   source="rule")
            return JudgeResult(verdict=JudgeVerdict.WARN, score=s,
                               confidence=0.9, reasoning=f"score={s}",
                               source="rule")
        # 2. keyword
        best = None
        best_score = 0
        for kw, (verdict, score) in self.keyword_rules.items():
            if kw in t:
                if score > best_score:
                    best = (verdict, score)
                    best_score = score
        if best:
            return JudgeResult(verdict=best[0], score=best[1],
                               confidence=0.7, reasoning=f"matched '{best[0].value}'",
                               source="rule")
        # 3. criteria 校验: 全满足 -> pass, 否则 fail
        if crit:
            for k, expected in crit.items():
                if str(k) not in text:
                    return JudgeResult(verdict=JudgeVerdict.NEEDS_REVIEW, score=50,
                                       confidence=0.5,
                                       reasoning=f"missing criteria '{k}'",
                                       source="rule")
            return JudgeResult(verdict=JudgeVerdict.PASS, score=80,
                               confidence=0.8, reasoning="all criteria met",
                               source="rule")
        return JudgeResult(verdict=JudgeVerdict.UNKNOWN, score=50,
                           confidence=0.0, reasoning="no signal",
                           source="rule")


class MockLLMJudge:
    """Mock LLM 裁判 - 模拟 LLM 行为, 可调."""

    def __init__(self, response_fn: Any = None) -> None:
        self.response_fn = response_fn or self._default
        self.calls: list[tuple[str, dict]] = []

    def _default(self, prompt: str, criteria: dict) -> JudgeResult:
        # 启发式: 找 "verdict: pass/fail" 或 score
        t = prompt.lower()
        m = re.search(r"verdict[:\s=]+(\w+)", t)
        if m:
            v = m.group(1)
            if v in ("pass", "ok", "approved"):
                return JudgeResult(verdict=JudgeVerdict.PASS, score=90, confidence=0.85,
                                   reasoning="mock LLM said pass", source="llm")
            if v in ("fail", "reject"):
                return JudgeResult(verdict=JudgeVerdict.FAIL, score=30, confidence=0.85,
                                   reasoning="mock LLM said fail", source="llm")
        m = re.search(r"score[:\s=]+(\d+)", t)
        if m:
            s = int(m.group(1))
            v = JudgeVerdict.PASS if s >= 80 else (JudgeVerdict.FAIL if s < 50 else JudgeVerdict.WARN)
            return JudgeResult(verdict=v, score=float(s), confidence=0.8,
                               reasoning=f"mock LLM score={s}", source="llm")
        return JudgeResult(verdict=JudgeVerdict.UNKNOWN, score=50, confidence=0.0,
                           reasoning="mock LLM no signal", source="llm")

    def judge(self, prompt: str, criteria: dict | None = None) -> JudgeResult:
        self.calls.append((prompt, criteria or {}))
        return self.response_fn(prompt, criteria or {})


class HybridJudge:
    """混合裁判: LLM 主, 规则 fallback + 校验."""

    def __init__(self, llm: LLMJudge | None = None, rule: RuleJudge | None = None) -> None:
        self.llm = llm
        self.rule = rule or RuleJudge()
        # LLM + rule 一致性阈值
        self.consistency_threshold = 0.5

    def judge(self, prompt: str, criteria: dict | None = None) -> JudgeResult:
        rule_result = self.rule.judge(prompt, criteria)
        if not self.llm:
            rule_result.source = "rule_only"
            return rule_result
        try:
            llm_result = self.llm.judge(prompt, criteria)
        except Exception as e:
            rule_result.details["llm_error"] = str(e)
            return rule_result
        # 一致性: 相同 verdict + score 差 < 30 = 一致
        same_verdict = llm_result.verdict == rule_result.verdict
        score_diff = abs(llm_result.score - rule_result.score)
        if same_verdict and score_diff < 30:
            return JudgeResult(
                verdict=llm_result.verdict,
                score=(llm_result.score + rule_result.score) / 2,
                confidence=(llm_result.confidence + rule_result.confidence) / 2,
                reasoning=f"hybrid (LLM={llm_result.verdict.value}, rule={rule_result.verdict.value})",
                source="hybrid",
                details={"llm": llm_result.to_dict(), "rule": rule_result.to_dict()},
            )
        # 不一致: 降级 rule (rule 确定性更高)
        rule_result.details["llm_disagree"] = llm_result.to_dict()
        rule_result.source = "rule_override"
        rule_result.reasoning += f" (LLM disagree: {llm_result.verdict.value})"
        return rule_result


def build_judge_prompt(text: str, criteria: dict, question: str = "请判断") -> str:
    """构造裁判 prompt."""
    crit_str = "\n".join(f"- {k}: {v}" for k, v in criteria.items())
    return f"""{question}

内容:
\"\"\"{text}\"\"\"

标准:
{crit_str}

请回答:
verdict: pass/fail/warn
score: 0-100
reasoning: 一句话原因
"""


def score_to_verdict(score: float) -> JudgeVerdict:
    """分数 -> verdict."""
    if score >= 80:
        return JudgeVerdict.PASS
    if score < 50:
        return JudgeVerdict.FAIL
    return JudgeVerdict.WARN


def hash_criteria(criteria: dict) -> str:
    """criteria 哈希 (用于缓存)."""
    import json
    return hashlib.md5(json.dumps(criteria, sort_keys=True).encode()).hexdigest()[:8]
