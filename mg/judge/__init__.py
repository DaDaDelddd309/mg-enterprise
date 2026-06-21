"""
mg.judge - LLM-as-Judge 裁判层.
"""
from .llm_judge import (
    JudgeVerdict,
    JudgeResult,
    LLMJudge,
    RuleJudge,
    MockLLMJudge,
    HybridJudge,
    build_judge_prompt,
    score_to_verdict,
    hash_criteria,
)

__all__ = [
    "JudgeVerdict", "JudgeResult", "LLMJudge", "RuleJudge", "MockLLMJudge",
    "HybridJudge", "build_judge_prompt", "score_to_verdict", "hash_criteria",
]
