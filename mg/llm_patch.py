"""
W19: LLM 真 patch 生成.
- DiffParser: 解析 unified diff (W19 复用 W12 DiffParser 升级版)
- LLMPatchGenerator: prompt 模板 + few-shot + mock/real 切换
- 规则 patch 优先 (W15), LLM 补
- 真实 patch 写回 + git diff 输出
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol


class PatchSource(str, Enum):
    RULE = "rule"        # 规则生成 (W15)
    LLM = "llm"          # LLM 生成
    HYBRID = "hybrid"    # 规则 + LLM 校验


@dataclass
class DiffHunk:
    """单个 diff hunk."""
    file_old: str
    file_new: str
    line_start_old: int
    line_start_new: int
    lines: list[str] = field(default_factory=list)  # + - ' '
    context: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_old": self.file_old,
            "file_new": self.file_new,
            "line_start_old": self.line_start_old,
            "line_start_new": self.line_start_new,
            "lines": self.lines,
            "additions": sum(1 for l in self.lines if l.startswith("+")),
            "deletions": sum(1 for l in self.lines if l.startswith("-")),
        }


@dataclass
class LLMProposal:
    """LLM 提议的 patch."""
    file: str
    line: int
    before: str
    after: str
    explanation: str
    confidence: float = 0.0  # 0-1
    source: PatchSource = PatchSource.LLM

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "line": self.line,
            "before": self.before,
            "after": self.after,
            "explanation": self.explanation,
            "confidence": self.confidence,
            "source": self.source.value,
        }


class LLMRunner(Protocol):
    """LLM 运行接口 (mock/real 切换)."""
    def complete(self, prompt: str) -> str: ...


class MockLLMRunner:
    """Mock LLM - 基于规则的简单生成."""

    def __init__(self, rules: dict[str, str] | None = None) -> None:
        # rules: pattern -> replacement (regex)
        self.rules = rules or {
            r"hashlib\.md5\(": "hashlib.sha256(",
            r"hashlib\.sha1\(": "hashlib.sha256(",
            r"except\s+Exception\s*:\s*\n\s*pass": "except Exception:\n    pass  # TODO: log",
        }

    def complete(self, prompt: str) -> str:
        # 从 prompt 提取 code
        m = re.search(r"```python\n(.*?)```", prompt, re.DOTALL)
        if not m:
            return ""
        code = m.group(1)
        changed = code
        explanation = "Mock LLM: applied rule-based transformations"
        # 应用规则
        applied = []
        for pattern, repl in self.rules.items():
            new = re.sub(pattern, repl, changed)
            if new != changed:
                applied.append(f"matched: {pattern}")
                changed = new
        if not applied:
            return ""  # 无变化
        # 输出 before/after
        return f"BEFORE:\n```python\n{code}```\n\nAFTER:\n```python\n{changed}```\n\nEXPLANATION:\n" + "; ".join(applied)


def build_patch_prompt(file: str, line: int, finding: str, code: str) -> str:
    """构造 LLM prompt."""
    return f"""You are a code fixing assistant. Fix the following finding.

File: {file}
Line: {line}
Finding: {finding}

Code context:
```python
{code}
```

Generate a fix:
1. Show BEFORE code
2. Show AFTER code (the fix)
3. Brief explanation of the change

Use this format:
BEFORE:
```python
<original>
```
AFTER:
```python
<fixed>
```
EXPLANATION: <reason>
"""


def parse_llm_response(response: str) -> tuple[str, str, str] | None:
    """解析 LLM 输出, 返回 (before, after, explanation)."""
    if not response:
        return None
    m_before = re.search(r"BEFORE:\s*```python\n(.*?)```", response, re.DOTALL)
    m_after = re.search(r"AFTER:\s*```python\n(.*?)```", response, re.DOTALL)
    m_exp = re.search(r"EXPLANATION:\s*(.+?)(?:\n\n|$)", response, re.DOTALL)
    if not m_before or not m_after:
        return None
    return (
        m_before.group(1).rstrip(),
        m_after.group(1).rstrip(),
        m_exp.group(1).strip() if m_exp else "",
    )


class LLMPatchGenerator:
    """LLM patch 生成器入口."""

    def __init__(self, runner: LLMRunner | None = None) -> None:
        self.runner = runner or MockLLMRunner()

    def generate(
        self, file: str, line: int, finding: str, code: str,
    ) -> LLMProposal | None:
        prompt = build_patch_prompt(file, line, finding, code)
        resp = self.runner.complete(prompt)
        parsed = parse_llm_response(resp)
        if not parsed:
            return None
        before, after, exp = parsed
        return LLMProposal(
            file=file, line=line, before=before, after=after,
            explanation=exp, confidence=0.85, source=PatchSource.LLM,
        )


def parse_unified_diff(diff_text: str) -> list[DiffHunk]:
    """解析 unified diff 格式."""
    hunks: list[DiffHunk] = []
    cur: DiffHunk | None = None
    file_old = ""
    file_new = ""
    for line in diff_text.split("\n"):
        if line.startswith("--- "):
            file_old = line[4:].strip()
        elif line.startswith("+++ "):
            file_new = line[4:].strip()
        elif line.startswith("@@"):
            # @@ -A,B +C,D @@
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            if m:
                if cur:
                    hunks.append(cur)
                cur = DiffHunk(
                    file_old=file_old, file_new=file_new,
                    line_start_old=int(m.group(1)),
                    line_start_new=int(m.group(2)),
                )
        elif cur is not None:
            if line.startswith("+"):
                cur.lines.append(line)
            elif line.startswith("-"):
                cur.lines.append(line)
            elif line.startswith(" "):
                cur.lines.append(line)
    if cur:
        hunks.append(cur)
    return hunks


def diff_to_proposal(hunk: DiffHunk) -> LLMProposal | None:
    """从 diff hunk 还原 proposal."""
    if not hunk.lines:
        return None
    before = "\n".join(
        l[1:] for l in hunk.lines if l.startswith("-") or l.startswith(" ")
    )
    after = "\n".join(
        l[1:] for l in hunk.lines if l.startswith("+") or l.startswith(" ")
    )
    if before == after:
        return None
    return LLMProposal(
        file=hunk.file_new or hunk.file_old,
        line=hunk.line_start_new,
        before=before,
        after=after,
        explanation=f"diff-based patch (+{sum(1 for l in hunk.lines if l.startswith('+'))} -{sum(1 for l in hunk.lines if l.startswith('-'))})",
        confidence=1.0,
        source=PatchSource.RULE,
    )
