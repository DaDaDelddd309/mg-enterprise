import sys
sys.path.insert(0, r"D:\MG_MGX")
from mg.judge import HybridJudge, MockLLMJudge, RuleJudge
h = HybridJudge(llm=MockLLMJudge())
r = h.judge("verdict: pass but contains fail", {})
print("verdict:", r.verdict.value, "score:", r.score, "source:", r.source)
print("details:", r.details)
