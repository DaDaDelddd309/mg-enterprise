"""MG 自动修复 (W15).

针对 AEGIS / CROSS / BANDIT / TRIVY finding, 自动生成 patch 并 (可选) 应用.

能力:
    1. PatchGenerator: 给 finding 生成最小修复 patch
    2. LGTMBot: 决策 approve/request-changes/comment
    3. PatchApplier: 应用 patch 到文件 (原子写)

支持的修复:
    - B105: 硬编码密码 -> 移到环境变量
    - B110: try/except pass -> 改为 log
    - B301: pickle.loads -> json.loads
    - B324: hashlib.md5 -> hashlib.sha256
    - B506: yaml.load -> yaml.safe_load
    - 通用 except pass -> 改为 get_logger().debug
    - 通用裸 except -> 改为 except Exception as e
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from mg.utils.logger import get_logger

log = get_logger("mg.autofix")


class PatchStatus(str, Enum):
    """Patch 状态."""
    PENDING = "pending"
    APPLIED = "applied"
    FAILED = "failed"
    SKIPPED = "skipped"
    NEEDS_REVIEW = "needs_review"


class LGTMDecision(str, Enum):
    """LGTM Bot 决策."""
    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"
    COMMENT = "comment"
    SKIP = "skip"


@dataclass
class Patch:
    """单个 patch."""
    id: str
    file: str
    line: int
    finding_id: str  # B110 / AEGIS-red / CROSS-...
    description: str
    before: str  # 旧代码
    after: str   # 新代码
    status: PatchStatus = PatchStatus.PENDING
    error: str = ""
    pr_message: str = ""  # 给 commit message

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "file": self.file,
            "line": self.line,
            "finding_id": self.finding_id,
            "description": self.description,
            "status": self.status.value,
            "error": self.error,
            "pr_message": self.pr_message or f"fix({self.finding_id}): {self.description}",
        }

    def to_diff(self) -> str:
        """生成 unified diff 格式."""
        before_lines = self.before.splitlines() or [""]
        after_lines = self.after.splitlines() or [""]
        diff = f"--- a/{self.file}\n+++ b/{self.file}\n"
        diff += f"@@ -{self.line},{len(before_lines)} +{self.line},{len(after_lines)} @@\n"
        for b in before_lines:
            diff += f"-{b}\n"
        for a in after_lines:
            diff += f"+{a}\n"
        return diff


@dataclass
class PatchSet:
    """一批 patch."""
    patches: list[Patch] = field(default_factory=list)

    @property
    def applied_count(self) -> int:
        return sum(1 for p in self.patches if p.status == PatchStatus.APPLIED)

    @property
    def failed_count(self) -> int:
        return sum(1 for p in self.patches if p.status == PatchStatus.FAILED)

    @property
    def needs_review_count(self) -> int:
        return sum(1 for p in self.patches if p.status == PatchStatus.NEEDS_REVIEW)

    @property
    def auto_applyable(self) -> list[Patch]:
        """可自动应用的 (简单替换, 不需要手改)."""
        # B608 SQL 注入加 TODO 注释, 严格说是"半自动", 标为 needs_review
        return [p for p in self.patches if p.status == PatchStatus.PENDING and p.finding_id in {
            "B110", "B324", "B506", "B301", "B105",
            "swallow_exception",
        }]

    def to_dict(self) -> dict:
        return {
            "total": len(self.patches),
            "applied": self.applied_count,
            "failed": self.failed_count,
            "needs_review": self.needs_review_count,
            "patches": [p.to_dict() for p in self.patches],
        }


# =================== Patch 生成 ===================

class PatchGenerator:
    """从 finding 生成 patch."""

    def __init__(self) -> None:
        self._patch_id = 0

    def _next_id(self) -> str:
        self._patch_id += 1
        return f"p{self._patch_id:04d}"

    def generate_for_finding(
        self,
        finding_id: str,
        file: str,
        line: int,
        message: str = "",
        code: str = "",
    ) -> Optional[Patch]:
        """从 finding 生成 patch. None = 不能自动修."""
        # 1. 读文件
        path = Path(file)
        if not path.exists():
            return None
        try:
            src = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return None
        lines = src.splitlines()
        if line < 1 or line > len(lines):
            return None
        # 2. 选规则
        handler = getattr(self, f"_fix_{finding_id.lower()}", None)
        if handler is None:
            return None
        # 3. 生成 patch
        try:
            new_lines, description = handler(lines, line, code)
        except Exception as e:
            log.debug("patch gen failed for %s: %s", finding_id, e)
            return None
        if new_lines is None:
            return None
        # 4. 构造 patch
        before = lines[line - 1] if line <= len(lines) else ""
        return Patch(
            id=self._next_id(),
            file=file,
            line=line,
            finding_id=finding_id,
            description=description,
            before=before,
            after=new_lines,
            pr_message=f"fix({finding_id}): {description}",
        )

    # ---- 规则实现 ----

    def _fix_b110(self, lines: list[str], line: int, code: str) -> tuple[Optional[str], str]:
        """try/except pass -> 改为 log.debug."""
        # 找 except 行
        for i in range(line - 1, -1, -1):
            if "except" in lines[i] and "Exception" in lines[i]:
                indent = re.match(r"^(\s*)", lines[i]).group(1) if re.match(r"^(\s*)", lines[i]) else ""
                new_except = f'{indent}get_logger(__name__).debug("swallowed", exc_info=True)'
                return (new_except, "替换 except: pass 为 log")
        return (None, "")

    def _fix_b324(self, lines: list[str], line: int, code: str) -> tuple[Optional[str], str]:
        """hashlib.md5 -> hashlib.sha256."""
        original = lines[line - 1]
        if "md5" not in original:
            return (None, "")
        new_line = original.replace("md5", "sha256").replace("MD5", "SHA256")
        return (new_line, "MD5 -> SHA256")

    def _fix_b506(self, lines: list[str], line: int, code: str) -> tuple[Optional[str], str]:
        """yaml.load() -> yaml.safe_load()."""
        original = lines[line - 1]
        if "yaml.load" not in original:
            return (None, "")
        new_line = original.replace("yaml.load", "yaml.safe_load")
        return (new_line, "yaml.load -> yaml.safe_load")

    def _fix_b301(self, lines: list[str], line: int, code: str) -> tuple[Optional[str], str]:
        """pickle.loads -> json.loads."""
        original = lines[line - 1]
        if "pickle.loads" not in original:
            return (None, "")
        new_line = original.replace("pickle.loads", "json.loads")
        return (new_line, "pickle.loads -> json.loads (需先确认数据格式)")

    def _fix_b608(self, lines: list[str], line: int, code: str) -> tuple[Optional[str], str]:
        """SQL 字符串拼接 -> 参数化查询 (加注释, 需手改)."""
        # 复杂修复, 只加注释提示
        original = lines[line - 1]
        indent = re.match(r"^(\s*)", original).group(1) if re.match(r"^(\s*)", original) else ""
        new_line = f"{indent}# TODO: 用参数化查询 (?, %s) 避免 SQL 注入\n{original}"
        return (new_line, "SQL 注入 - 加 TODO 注释 (需手改)")

    def _fix_b105(self, lines: list[str], line: int, code: str) -> tuple[Optional[str], str]:
        """硬编码密码 -> 移到 os.environ."""
        original = lines[line - 1]
        # 简单替换: password = "xxx" -> password = os.environ.get("PASSWORD", "")
        m = re.search(r"(\w+)\s*=\s*['\"]([^'\"]+)['\"]", original)
        if not m:
            return (None, "")
        var_name = m.group(1)
        # 推断环境变量名
        env_name = var_name.upper()
        indent = re.match(r"^(\s*)", original).group(1) if re.match(r"^(\s*)", original) else ""
        # 检查是否已 import os
        has_os = any(re.match(r"^\s*(import os|from os)", l) for l in lines)
        new_line = f'{indent}{var_name} = os.environ.get("{env_name}", "")'
        if not has_os:
            return (f"import os\n{new_line}", f"硬编码 -> os.environ.{env_name}")
        return (new_line, f"硬编码 -> os.environ.{env_name}")

    def _fix_swallow_exception(self, lines: list[str], line: int, code: str) -> tuple[Optional[str], str]:
        """CROSS swallow_exception -> log.debug (同 B110)."""
        return self._fix_b110(lines, line, code)


# =================== Patch 应用 ===================

class PatchApplier:
    """应用 patch 到文件."""

    def apply(self, patch: Patch) -> bool:
        """应用单个 patch."""
        path = Path(patch.file)
        if not path.exists():
            patch.status = PatchStatus.FAILED
            patch.error = f"file not found: {patch.file}"
            return False
        try:
            src = path.read_text(encoding="utf-8", errors="ignore")
            lines = src.splitlines()
            if patch.line < 1 or patch.line > len(lines):
                patch.status = PatchStatus.FAILED
                patch.error = f"line {patch.line} out of range"
                return False
            before = lines[patch.line - 1]
            if before.strip() != patch.before.strip():
                # 尝试 fuzzy match
                # (简化: 直接失败, 让人工 review)
                patch.status = PatchStatus.NEEDS_REVIEW
                patch.error = f"line content changed (expected: {patch.before[:50]!r})"
                return False
            # 替换
            lines[patch.line - 1] = patch.after
            # 写回 (原子)
            new_src = "\n".join(lines)
            if not src.endswith("\n") and new_src.endswith("\n"):
                new_src = new_src.rstrip("\n")
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(new_src, encoding="utf-8")
            shutil.move(str(tmp), str(path))
            patch.status = PatchStatus.APPLIED
            log.info("patch %s applied: %s:%d", patch.id, patch.file, patch.line)
            return True
        except Exception as e:
            patch.status = PatchStatus.FAILED
            patch.error = str(e)
            return False

    def apply_set(self, patches: PatchSet) -> PatchSet:
        """应用整个 patch set, 自动跳过高风险."""
        for p in patches.patches:
            if p.status != PatchStatus.PENDING:
                continue
            if p.finding_id in {"B105", "B608"}:  # 需手改
                p.status = PatchStatus.NEEDS_REVIEW
                continue
            self.apply(p)
        return patches


# =================== LGTM Bot ===================

class LGTMBot:
    """LGTM Bot 决策.

    决策规则:
    - 0 critical + 0 high + score >= 90 -> APPROVE
    - 0 critical + < 3 high + score >= 80 -> APPROVE
    - 有 critical 或 3+ high -> REQUEST_CHANGES
    - 仅 info/medium -> COMMENT
    """

    def __init__(self, critical_count: int = 0, high_count: int = 0, score: int = 100) -> None:
        self.critical_count = critical_count
        self.high_count = high_count
        self.score = score

    def decide(self) -> LGTMDecision:
        if self.critical_count > 0:
            return LGTMDecision.REQUEST_CHANGES
        if self.high_count >= 3:
            return LGTMDecision.REQUEST_CHANGES
        if self.score >= 80 and self.high_count < 3:
            return LGTMDecision.APPROVE
        if self.score >= 60:
            return LGTMDecision.COMMENT
        return LGTMDecision.REQUEST_CHANGES

    def message(self, decision: LGTMDecision, applied: int = 0) -> str:
        """生成 LGTM 评论消息."""
        if decision == LGTMDecision.APPROVE:
            return f"LGTM! Score: {self.score}/100. 0 critical, {self.high_count} high. {applied} auto-fix applied."
        if decision == LGTMDecision.COMMENT:
            return f"Comment: Score {self.score}/100. {self.high_count} high findings, please review."
        return f"Request changes: {self.critical_count} critical, {self.high_count} high. Score: {self.score}/100."


# =================== 顶层 API ===================

def generate_patches(findings: list[dict], files_root: str = ".") -> PatchSet:
    """从 findings 列表生成 patches.

    findings: [{"file", "line", "test_id" or "title", "code"?}, ...]
    """
    gen = PatchGenerator()
    ps = PatchSet()
    for f in findings:
        test_id = f.get("test_id", "")
        if not test_id:
            # 试从 title 提取
            title = f.get("title", "")
            for prefix in ("B101", "B102", "B105", "B110", "B301", "B306", "B307", "B310", "B311",
                            "B313", "B324", "B403", "B501", "B506", "B602", "B608"):
                if prefix in title:
                    test_id = prefix
                    break
            if not test_id:
                test_id = "swallow_exception" if "except" in (f.get("title") or "").lower() else ""
        if not test_id:
            continue
        p = gen.generate_for_finding(
            finding_id=test_id,
            file=f.get("file", ""),
            line=f.get("line", 0),
            code=f.get("code", ""),
        )
        if p:
            ps.patches.append(p)
    return ps


def autofix(findings: list[dict], auto_apply: bool = False, files_root: str = ".") -> PatchSet:
    """一键 auto-fix.

    1. 生成 patches
    2. (可选) 自动应用
    3. 返回结果
    """
    ps = generate_patches(findings, files_root)
    if auto_apply:
        applier = PatchApplier()
        ps = applier.apply_set(ps)
    return ps


__all__ = [
    "PatchStatus", "LGTMDecision",
    "Patch", "PatchSet",
    "PatchGenerator", "PatchApplier", "LGTMBot",
    "generate_patches", "autofix",
]
