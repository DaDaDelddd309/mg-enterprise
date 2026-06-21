"""MG LLM Code Review Bot (W12).

自动评审 PR 变更:
    1. 解析 git diff -> 文件级变更
    2. 喂给 LLM (本地 mock / faster-whisper / OpenAI)
    3. 返回结构化评审 (score + findings + suggestions)
    4. 输出 markdown 报告 + 集成到 PR 评论

评审维度:
    - 代码质量 (命名/复杂度/重复)
    - 安全 (XSS/SQLi/SSRF/Path Traversal)
    - 性能 (O(n^2) / N+1 / 内存泄漏)
    - 可读性 (docstring/类型/格式)
    - 测试覆盖
    - 错误处理

设计:
    - LLM 抽象: BaseLLMProvider (W1)
    - 评审 prompt 模板: mg/review/prompts.py
    - 单文件评审 + 整体评审
    - 不依赖外部 API (默认 mock)
    - 可插拔: 装 OpenAI key 自动切真模型
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.review")


# =================== 维度 ===================

class ReviewDimension(str, Enum):
    """评审维度."""
    QUALITY = "quality"        # 代码质量
    SECURITY = "security"      # 安全
    PERFORMANCE = "performance"  # 性能
    READABILITY = "readability"  # 可读性
    TESTING = "testing"        # 测试
    ERROR_HANDLING = "error_handling"  # 错误处理


DIMENSION_LABELS = {
    ReviewDimension.QUALITY: "代码质量",
    ReviewDimension.SECURITY: "安全性",
    ReviewDimension.PERFORMANCE: "性能",
    ReviewDimension.READABILITY: "可读性",
    ReviewDimension.TESTING: "测试覆盖",
    ReviewDimension.ERROR_HANDLING: "错误处理",
}


# =================== Diff 解析 ===================

@dataclass
class DiffHunk:
    """一个 diff 块."""
    file: str
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[str] = field(default_factory=list)  # 含 + - 前缀

    def added_lines(self) -> list[tuple[int, str]]:
        """返回 (行号, 内容)."""
        out: list[tuple[int, str]] = []
        new_line = self.new_start
        for line in self.lines:
            if line.startswith("+") and not line.startswith("+++"):
                out.append((new_line, line[1:]))
                new_line += 1
            elif line.startswith("-") and not line.startswith("---"):
                pass
            elif line.startswith(" "):
                new_line += 1
        return out

    def changed_code(self) -> str:
        """返回 +/- 行 (合并)."""
        return "\n".join(
            line for line in self.lines
            if (line.startswith("+") or line.startswith("-"))
            and not line.startswith("+++") and not line.startswith("---")
        )


@dataclass
class FileDiff:
    """一个文件的 diff."""
    path: str
    hunks: list[DiffHunk] = field(default_factory=list)
    is_new: bool = False
    is_deleted: bool = False
    old_path: str = ""

    @property
    def added_count(self) -> int:
        return sum(1 for h in self.hunks for line in h.lines if line.startswith("+") and not line.startswith("+++"))

    @property
    def removed_count(self) -> int:
        return sum(1 for h in self.hunks for line in h.lines if line.startswith("-") and not line.startswith("---"))

    def to_summary(self) -> str:
        return f"{self.path}: +{self.added_count} -{self.removed_count}"


# =================== 评审发现 ===================

class ReviewSeverity(str, Enum):
    """评审严重度."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"
    PRAISE = "praise"  # 优点


@dataclass
class ReviewFinding:
    """一条评审发现."""
    dimension: ReviewDimension
    severity: ReviewSeverity
    title: str
    description: str = ""
    file: str = ""
    line: int = 0
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension.value,
            "severity": self.severity.value,
            "title": self.title,
            "description": self.description,
            "file": self.file,
            "line": self.line,
            "suggestion": self.suggestion,
        }


@dataclass
class FileReview:
    """单文件评审."""
    file: str
    diff: FileDiff
    findings: list[ReviewFinding] = field(default_factory=list)
    score: int = 100  # 0-100
    duration_ms: int = 0
    error: str = ""


@dataclass
class ReviewReport:
    """完整评审报告."""
    files: list[FileReview] = field(default_factory=list)
    overall_score: int = 100
    duration_ms: int = 0
    dimensions: dict[str, int] = field(default_factory=dict)  # dim -> score
    summary: str = ""
    model: str = "mock"
    pr_info: dict[str, Any] = field(default_factory=dict)

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.files for fd in f.findings if fd.severity == ReviewSeverity.CRITICAL)

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.files for fd in f.findings if fd.severity == ReviewSeverity.HIGH)

    @property
    def medium_count(self) -> int:
        return sum(1 for f in self.files for fd in f.findings if fd.severity == ReviewSeverity.MEDIUM)

    @property
    def praise_count(self) -> int:
        return sum(1 for f in self.files for fd in f.findings if fd.severity == ReviewSeverity.PRAISE)


# =================== Diff 解析器 ===================

class DiffParser:
    """git diff 输出解析器."""

    HUNK_HEADER_RE = re.compile(
        r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@"
    )

    def parse(self, diff_text: str) -> list[FileDiff]:
        """解析 git diff 输出."""
        files: list[FileDiff] = []
        current: Optional[FileDiff] = None
        current_hunk: Optional[DiffHunk] = None
        for line in diff_text.splitlines():
            if line.startswith("diff --git"):
                if current:
                    if current_hunk:
                        current.hunks.append(current_hunk)
                        current_hunk = None
                    files.append(current)
                # 提取路径
                m = re.match(r"diff --git a/(.+?) b/(.+)", line)
                path = m.group(2) if m else "?"
                current = FileDiff(path=path, old_path=m.group(1) if m else path)
            elif line.startswith("new file"):
                if current:
                    current.is_new = True
            elif line.startswith("deleted file"):
                if current:
                    current.is_deleted = True
            elif line.startswith("@@") and current is not None:
                if current_hunk:
                    current.hunks.append(current_hunk)
                m = self.HUNK_HEADER_RE.match(line)
                if m:
                    current_hunk = DiffHunk(
                        file=current.path,
                        old_start=int(m.group(1)),
                        old_count=int(m.group(2) or 1),
                        new_start=int(m.group(3)),
                        new_count=int(m.group(4) or 1),
                        lines=[],  # 关键: 重置
                    )
            elif current_hunk is not None:
                # hunk 内行 (+ - 空格) 才算, 其它行 (metadata) 跳过
                if line.startswith("+") or line.startswith("-") or line.startswith(" "):
                    current_hunk.lines.append(line)
                # 其它 (\\ No newline 等) 忽略
        # 收尾
        if current:
            if current_hunk:
                current.hunks.append(current_hunk)
            files.append(current)
        return files

    def parse_git_diff(self, base: str = "HEAD~1", target: str = "HEAD", cwd: str = ".") -> list[FileDiff]:
        """从 git 命令取 diff."""
        try:
            r = subprocess.run(
                ["git", "diff", f"{base}...{target}"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                cwd=cwd, timeout=30,
            )
            if r.returncode != 0:
                # fallback: diff
                r = subprocess.run(
                    ["git", "diff", base, target],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    cwd=cwd, timeout=30,
                )
            if r.returncode != 0:
                return []
            return self.parse(r.stdout)
        except Exception as e:
            log.warning("git diff failed: %s", e)
            return []


# =================== LLM 评审器 ===================

class BaseReviewer:
    """评审器基类."""

    def review_file(self, file_diff: FileDiff) -> FileReview:
        raise NotImplementedError

    def review_batch(self, files: list[FileDiff]) -> list[FileReview]:
        return [self.review_file(f) for f in files]


class MockReviewer(BaseReviewer):
    """基于规则的 mock 评审 (无 LLM)."""

    def review_file(self, file_diff: FileDiff) -> FileReview:
        t0 = time.time()
        findings: list[ReviewFinding] = []
        # 启发式
        for hunk in file_diff.hunks:
            for line in hunk.lines:
                if not line.startswith("+") or line.startswith("+++"):
                    continue
                content = line[1:]
                # 安全: eval / exec
                if "eval(" in content or "exec(" in content:
                    findings.append(ReviewFinding(
                        dimension=ReviewDimension.SECURITY,
                        severity=ReviewSeverity.HIGH,
                        title="使用 eval/exec, 存在代码注入风险",
                        description=f"`{content.strip()[:80]}` 可能执行任意代码",
                        file=file_diff.path, line=hunk.new_start,
                        suggestion="用 ast.literal_eval 或专门的解析库",
                    ))
                # 安全: shell=True
                if "shell=True" in content:
                    findings.append(ReviewFinding(
                        dimension=ReviewDimension.SECURITY,
                        severity=ReviewSeverity.HIGH,
                        title="subprocess shell=True 风险",
                        description="shell=True 容易受命令注入",
                        file=file_diff.path, line=hunk.new_start,
                        suggestion="用 list 形式传 args, 避免 shell=True",
                    ))
                # 错误处理: bare except
                if "except Exception:" in content and "pass" in content:
                    findings.append(ReviewFinding(
                        dimension=ReviewDimension.ERROR_HANDLING,
                        severity=ReviewSeverity.MEDIUM,
                        title="吞掉异常",
                        description="except Exception: pass 会隐藏 bug",
                        file=file_diff.path, line=hunk.new_start,
                        suggestion="至少 log 异常",
                    ))
                # 性能: print 调试残留
                if "print(" in content and "# debug" in content.lower():
                    findings.append(ReviewFinding(
                        dimension=ReviewDimension.QUALITY,
                        severity=ReviewSeverity.LOW,
                        title="调试 print 残留",
                        file=file_diff.path, line=hunk.new_start,
                        suggestion="用 log.debug 替代",
                    ))
                # 可读性: 新函数定义 (INFO, 不算 critical)
                if content.lstrip().startswith("def ") and "):" in content:
                    findings.append(ReviewFinding(
                        dimension=ReviewDimension.READABILITY,
                        severity=ReviewSeverity.INFO,
                        title="新函数定义, 建议加 docstring",
                        file=file_diff.path, line=hunk.new_start,
                    ))
        # 评分
        score = 100
        for f in findings:
            if f.severity == ReviewSeverity.CRITICAL:
                score -= 20
            elif f.severity == ReviewSeverity.HIGH:
                score -= 10
            elif f.severity == ReviewSeverity.MEDIUM:
                score -= 5
            elif f.severity == ReviewSeverity.LOW:
                score -= 2
        score = max(0, score)
        # 评分后, 决定是否给 testing/readability INFO
        # 干净的代码 (>90 分) 不加这些污染性提示
        if score < 90 and "tests/" not in file_diff.path:
            # 加 testing 提示
            findings.append(ReviewFinding(
                dimension=ReviewDimension.TESTING,
                severity=ReviewSeverity.INFO,
                title="新增代码, 确认 tests/ 有对应测试",
                file=file_diff.path,
            ))
        # 好评: 干净的代码 (无 critical/high/medium/low)
        critical_findings = [f for f in findings if f.severity in (
            ReviewSeverity.CRITICAL, ReviewSeverity.HIGH,
            ReviewSeverity.MEDIUM, ReviewSeverity.LOW,
        )]
        if not critical_findings:
            findings.append(ReviewFinding(
                dimension=ReviewDimension.QUALITY,
                severity=ReviewSeverity.PRAISE,
                title="代码看起来很干净",
                file=file_diff.path,
            ))
        return FileReview(
            file=file_diff.path,
            diff=file_diff,
            findings=findings,
            score=score,
            duration_ms=int((time.time() - t0) * 1000),
        )


class LLMReviewer(BaseReviewer):
    """LLM 评审器 (用 mg.core.llm_provider).

    单文件 -> 一条 prompt -> 评审结果.
    无 LLM 时降级到 MockReviewer.
    """

    PROMPT_TEMPLATE = """你是严格的代码评审员. 评审以下 Python 代码变更.

文件: {file}
新增: +{added} 行, 删除: -{removed} 行

代码变更:
```python
{code}
```

评审维度 (各打 0-10 分):
- quality: 命名/复杂度/重复
- security: XSS/SQLi/SSRF/Path Traversal/eval/exec
- performance: O(n^2)/N+1/内存泄漏/同步阻塞
- readability: docstring/类型/格式
- testing: 测试覆盖
- error_handling: 异常吞掉/裸 except/pass

输出 JSON (严格):
{{
  "score": 0-100,
  "findings": [
    {{"dimension": "...", "severity": "critical|high|medium|low|info|praise",
     "title": "简短描述", "description": "细节", "line": 0,
     "suggestion": "怎么改"}}
  ]
}}

要求:
- 中文输出
- 简明扼要, 每条 title < 30 字
- 重复问题合并
- 没找到问题给 praise 条
"""

    def __init__(self, model_name: str = "auto") -> None:
        self.model_name = model_name
        self._provider = None

    def _get_provider(self) -> Optional[Any]:
        if self._provider is not None:
            return self._provider
        try:
            from mg.llm_providers import get_provider
            p = get_provider(self.model_name)
            if p.is_available():
                self._provider = p
            else:
                log.info("LLM not available, falling back to MockReviewer")
        except Exception as e:
            log.debug("LLM provider init failed: %s", e)
        return self._provider

    def review_file(self, file_diff: FileDiff) -> FileReview:
        t0 = time.time()
        provider = self._get_provider()
        if provider is None:
            # 降级
            return MockReviewer().review_file(file_diff)
        # 构造 prompt
        code = file_diff.hunks[0].changed_code()[:3000] if file_diff.hunks else ""
        prompt = self.PROMPT_TEMPLATE.format(
            file=file_diff.path,
            added=file_diff.added_count,
            removed=file_diff.removed_count,
            code=code,
        )
        try:
            messages = [{"role": "user", "content": prompt}]
            r = provider.chat(messages, temperature=0.0)
            text = r.get("text", "{}") if isinstance(r, dict) else str(r)
            # 解析 JSON
            data = self._parse_json_response(text)
            findings: list[ReviewFinding] = []
            for fd in data.get("findings", []):
                try:
                    findings.append(ReviewFinding(
                        dimension=ReviewDimension(fd.get("dimension", "quality")),
                        severity=ReviewSeverity(fd.get("severity", "info")),
                        title=fd.get("title", "?"),
                        description=fd.get("description", ""),
                        file=file_diff.path,
                        line=fd.get("line", 0),
                        suggestion=fd.get("suggestion", ""),
                    ))
                except (ValueError, KeyError):
                    pass
            score = data.get("score", 80)
            return FileReview(
                file=file_diff.path,
                diff=file_diff,
                findings=findings,
                score=score,
                duration_ms=int((time.time() - t0) * 1000),
            )
        except Exception as e:
            log.warning("LLM review failed: %s, fallback to mock", e)
            return MockReviewer().review_file(file_diff)

    def _parse_json_response(self, text: str) -> dict:
        """从 LLM 输出提取 JSON."""
        # 尝试 markdown code block
        m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        # 尝试直接 parse
        try:
            return json.loads(text)
        except Exception:
            return {"score": 75, "findings": []}


# =================== 报告生成 ===================

class ReviewReporter:
    """评审报告生成器."""

    def to_markdown(self, report: ReviewReport) -> str:
        """生成 markdown 报告."""
        lines: list[str] = []
        emoji = "✅" if report.overall_score >= 90 else ("⚠️" if report.overall_score >= 70 else "❌")
        lines.append(f"## {emoji} LLM Code Review — {report.overall_score}/100")
        lines.append("")
        if report.summary:
            lines.append(f"> {report.summary}")
            lines.append("")
        # 统计
        lines.append("### Summary")
        lines.append(f"- Files reviewed: **{len(report.files)}**")
        lines.append(f"- Critical findings: **{report.critical_count}**")
        lines.append(f"- High findings: **{report.high_count}**")
        lines.append(f"- Praise: **{report.praise_count}**")
        lines.append(f"- Duration: **{report.duration_ms}ms**")
        lines.append(f"- Model: **{report.model}**")
        lines.append("")
        # 维度得分
        if report.dimensions:
            lines.append("### Dimensions")
            lines.append("| 维度 | 分数 |")
            lines.append("|------|------|")
            for dim, sc in sorted(report.dimensions.items(), key=lambda x: -x[1]):
                label = DIMENSION_LABELS.get(ReviewDimension(dim), dim)
                lines.append(f"| {label} | {sc}/100 |")
            lines.append("")
        # 文件级
        for f in sorted(report.files, key=lambda x: x.score):
            emoji = "✅" if f.score >= 90 else ("⚠️" if f.score >= 70 else "❌")
            lines.append(f"### {emoji} `{f.file}` ({f.score}/100)")
            if f.error:
                lines.append(f"**Error:** {f.error}")
                lines.append("")
                continue
            for finding in f.findings:
                sev_emoji = {
                    ReviewSeverity.CRITICAL: "🔴",
                    ReviewSeverity.HIGH: "🟠",
                    ReviewSeverity.MEDIUM: "🟡",
                    ReviewSeverity.LOW: "🔵",
                    ReviewSeverity.INFO: "ℹ️",
                    ReviewSeverity.PRAISE: "💚",
                }.get(finding.severity, "·")
                dim_label = DIMENSION_LABELS.get(finding.dimension, finding.dimension.value)
                loc = f"`{f.file}:{finding.line}`" if finding.line else f"`{f.file}`"
                lines.append(f"- {sev_emoji} **{finding.severity.value.upper()}** [{dim_label}] {finding.title} ({loc})")
                if finding.description:
                    lines.append(f"  - {finding.description}")
                if finding.suggestion:
                    lines.append(f"  - 💡 {finding.suggestion}")
            lines.append("")
        return "\n".join(lines)

    def to_dict(self, report: ReviewReport) -> dict[str, Any]:
        return {
            "overall_score": report.overall_score,
            "duration_ms": report.duration_ms,
            "dimensions": report.dimensions,
            "summary": report.summary,
            "model": report.model,
            "pr_info": report.pr_info,
            "files": [
                {
                    "file": f.file,
                    "score": f.score,
                    "duration_ms": f.duration_ms,
                    "error": f.error,
                    "findings": [fd.to_dict() for fd in f.findings],
                }
                for f in report.files
            ],
        }


# =================== 顶层 API ===================

def review_diff(
    diff_text: str = "",
    use_llm: bool = True,
    base: str = "HEAD~1",
    target: str = "HEAD",
    cwd: str = ".",
    model: str = "auto",
) -> ReviewReport:
    """评审一个 diff.

    diff_text: 直接传 diff 文本 (空时从 git 取)
    use_llm: True 用 LLM, False 强制 mock
    base/target: git diff 范围 (当 diff_text 空)
    cwd: git 仓库根
    model: LLM 模型名
    """
    t0 = time.time()
    parser = DiffParser()
    if diff_text:
        files = parser.parse(diff_text)
    else:
        files = parser.parse_git_diff(base, target, cwd)

    if not files:
        return ReviewReport(
            overall_score=100, duration_ms=int((time.time() - t0) * 1000),
            summary="无变更",
        )

    # 选评审器
    if use_llm:
        try:
            reviewer: BaseReviewer = LLMReviewer(model_name=model)
            model_name = model if isinstance(reviewer, LLMReviewer) and reviewer._get_provider() else "mock"
        except Exception:
            reviewer = MockReviewer()
            model_name = "mock"
    else:
        reviewer = MockReviewer()
        model_name = "mock"

    file_reviews = reviewer.review_batch(files)
    # 整体
    scores = [f.score for f in file_reviews if not f.error]
    overall = int(sum(scores) / len(scores)) if scores else 100
    # 维度得分
    dim_scores: dict[str, list[int]] = {}
    for fr in file_reviews:
        for fd in fr.findings:
            if fd.severity == ReviewSeverity.PRAISE:
                continue
            dim = fd.dimension.value
            if dim not in dim_scores:
                dim_scores[dim] = []
            # 扣分
            if fd.severity == ReviewSeverity.CRITICAL:
                dim_scores[dim].append(-20)
            elif fd.severity == ReviewSeverity.HIGH:
                dim_scores[dim].append(-10)
            elif fd.severity == ReviewSeverity.MEDIUM:
                dim_scores[dim].append(-5)
            elif fd.severity == ReviewSeverity.LOW:
                dim_scores[dim].append(-2)
    dimensions = {k: max(0, 100 + sum(v)) for k, v in dim_scores.items()}

    summary_parts: list[str] = []
    if file_reviews and any(fr.findings for fr in file_reviews):
        n_crit = sum(1 for fr in file_reviews for fd in fr.findings if fd.severity == ReviewSeverity.CRITICAL)
        n_high = sum(1 for fr in file_reviews for fd in fr.findings if fd.severity == ReviewSeverity.HIGH)
        if n_crit > 0:
            summary_parts.append(f"发现 {n_crit} 个 critical")
        if n_high > 0:
            summary_parts.append(f"{n_high} 个 high")
        if not summary_parts:
            summary_parts.append("代码质量良好")
    else:
        summary_parts.append("无可改进项")
    return ReviewReport(
        files=file_reviews,
        overall_score=overall,
        dimensions=dimensions,
        duration_ms=int((time.time() - t0) * 1000),
        summary=" ".join(summary_parts),
        model=model_name,
    )


__all__ = [
    "ReviewDimension", "ReviewSeverity", "DIMENSION_LABELS",
    "DiffHunk", "FileDiff", "FileReview", "ReviewFinding", "ReviewReport",
    "DiffParser", "BaseReviewer", "MockReviewer", "LLMReviewer", "ReviewReporter",
    "review_diff",
]
