"""LogAnalyzerWorkflow - 日志分析 (正则 + LLM 摘要)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class LogAnalyzerInput(BaseModel):
    log: str = Field(description="日志文件路径")
    patterns: list[str] = Field(default=[], description="要统计的正则列表 (空=内置 ERROR/WARN/INFO)")
    sample_size: int = Field(default=10, ge=1, description="采样条数")
    use_llm: bool = Field(default=False, description="是否用 LLM 摘要")


class LogAnalyzerOutput(BaseModel):
    log: str
    total_lines: int
    matches: dict[str, int] = Field(default_factory=dict)
    samples: dict[str, list[str]] = Field(default_factory=dict)
    llm_summary: str = ""


class LogAnalyzerWorkflow(BaseWorkflow):
    name = "log_analyzer"
    description = "日志分析 (正则 + 可选 LLM 摘要)"
    version = "1.0.0"
    category = "data"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def load(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not Path(inputs["log"]).exists():
                raise OperatorError(
                    f"Log not found: {inputs['log']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            with open(inputs["log"], encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
            return {"lines": lines}

        def analyze(
            ctx: WorkflowContext,
            load: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            lines = load["lines"]
            patterns = inputs["patterns"] or [
                r"\bERROR\b", r"\bWARN(?:ING)?\b", r"\bINFO\b",
                r"\bDEBUG\b", r"\bFATAL\b", r"\bException\b",
            ]
            compiled = [(p, re.compile(p)) for p in patterns]
            matches: dict[str, int] = {p: 0 for p in patterns}
            samples: dict[str, list[str]] = {p: [] for p in patterns}
            for line in lines:
                for p, rgx in compiled:
                    if rgx.search(line):
                        matches[p] += 1
                        if len(samples[p]) < inputs["sample_size"]:
                            samples[p].append(line.strip()[:300])
            return {"matches": matches, "samples": samples, "total": len(lines)}

        def llm_summary(
            ctx: WorkflowContext,
            analyze: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            if not inputs["use_llm"]:
                return {"summary": ""}
            try:
                from mg.operators.llm import LLMOperator
                op = LLMOperator()
                prompt = (
                    f"分析这个日志的统计:\n"
                    f"总行数: {analyze['total']}\n"
                    f"匹配:\n"
                )
                for pat, cnt in analyze["matches"].items():
                    prompt += f"  {pat}: {cnt}\n"
                prompt += "\n给出 100 字内的中文摘要, 指出主要问题."
                r = op.ask(prompt, system="你是日志分析专家", provider="ollama")
                return {"summary": r.data.get("content", "") if r.success else "[LLM failed]"}
            except Exception as e:
                return {"summary": f"[LLM error: {e}]"}

        def format_output(
            ctx: WorkflowContext,
            load: dict[str, Any],
            analyze: dict[str, Any],
            llm_summary: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "log": inputs["log"],
                "total_lines": analyze["total"],
                "matches": analyze["matches"],
                "samples": analyze["samples"],
                "llm_summary": llm_summary["summary"],
            }

        return [
            WorkflowStep(name="load", action=load),
            WorkflowStep(name="analyze", action=analyze, depends_on=["load"]),
            WorkflowStep(name="llm_summary", action=llm_summary, depends_on=["analyze"], critical=False),
            WorkflowStep(name="format_output", action=format_output,
                         depends_on=["load", "analyze", "llm_summary"]),
        ]


__all__ = ["LogAnalyzerWorkflow", "LogAnalyzerInput", "LogAnalyzerOutput"]
