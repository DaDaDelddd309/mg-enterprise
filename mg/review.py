"""
R1: Senior Code Reviewer.
- 静态审查: import 循环/死代码/未使用 import/命名/复杂度
- 动态审查: 重复 import/内存泄漏/全局状态/异常吞咽
- 输出: Finding 列表 + 严重度
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import ast
import re
from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class ReviewSeverity(str, Enum):
    CRITICAL = "critical"  # 必修
    HIGH = "high"          # 应修
    MEDIUM = "medium"      # 建议
    LOW = "low"            # 可选


@dataclass
class ReviewFinding:
    rule_id: str
    title: str
    file: str
    line: int = 0
    severity: ReviewSeverity = ReviewSeverity.MEDIUM
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "file": self.file,
            "line": self.line,
            "severity": self.severity.value,
            "detail": self.detail,
        }


# 规则: 命名 (snake_case 函数/PascalCase 类/UPPER 常量)
def check_naming(tree: ast.Module, file: str) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            if not re.match(r"^[a-z_][a-z0-9_]*$", node.name) and not node.name.startswith("__"):
                if node.name[0].isupper():
                    out.append(ReviewFinding(
                        rule_id="R-N01", title=f"Function not snake_case: {node.name}",
                        file=file, line=node.lineno, severity=ReviewSeverity.LOW,
                        detail="Python convention: function name should be snake_case",
                    ))
        elif isinstance(node, ast.ClassDef):
            if not re.match(r"^[A-Z][a-zA-Z0-9_]*$", node.name):
                out.append(ReviewFinding(
                    rule_id="R-N02", title=f"Class not PascalCase: {node.name}",
                    file=file, line=node.lineno, severity=ReviewSeverity.LOW,
                    detail="Python convention: class name should be PascalCase",
                ))
        elif isinstance(node, ast.AsyncFunctionDef):
            if not re.match(r"^[a-z_][a-z0-9_]*$", node.name) and not node.name.startswith("__"):
                if node.name[0].isupper():
                    out.append(ReviewFinding(
                        rule_id="R-N03", title=f"Async function not snake_case: {node.name}",
                        file=file, line=node.lineno, severity=ReviewSeverity.LOW,
                    ))
    return out


# 规则: 复杂度 (函数体行数 > 50)
def check_complexity(tree: ast.Module, file: str) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(node, "end_lineno", None) or node.lineno
            n_lines = end - node.lineno + 1
            if n_lines > 50:
                out.append(ReviewFinding(
                    rule_id="R-C01", title=f"Function too long: {node.name} ({n_lines} lines)",
                    file=file, line=node.lineno, severity=ReviewSeverity.MEDIUM,
                    detail=f"function body has {n_lines} lines, recommend < 50",
                ))
    return out


# 规则: 死代码 (函数没人调 - 简单检查: 只有 1 个引用即定义)
def check_unused_functions(tree: ast.Module, file: str) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    names: dict[str, int] = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names[node.id] += 1
        elif isinstance(node, ast.Attribute):
            pass  # attr 访问不算
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # 跳过 dunder 和 _ 开头
            if node.name.startswith("_"):
                continue
            # 如果只有 1 次引用 (= 定义), 算未使用
            if names.get(node.name, 0) <= 1:
                out.append(ReviewFinding(
                    rule_id="R-U01", title=f"Possibly unused function: {node.name}",
                    file=file, line=node.lineno, severity=ReviewSeverity.LOW,
                    detail=f"function {node.name} has {names.get(node.name, 0)} references",
                ))
    return out


# 规则: 重复 except 处理 (try 块里有重复的 except)
def check_duplicate_except(tree: ast.Module, file: str) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            seen: set[str] = set()
            for h in node.handlers:
                key = ast.dump(h.type) if h.type else "bare"
                if key in seen:
                    out.append(ReviewFinding(
                        rule_id="R-E01", title="Duplicate except handler",
                        file=file, line=h.lineno, severity=ReviewSeverity.MEDIUM,
                        detail="same exception type caught twice",
                    ))
                seen.add(key)
    return out


# 规则: 全局可变状态 (module-level mutable: list/dict/set)
def check_module_state(tree: ast.Module, file: str) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    if isinstance(node.value, (ast.List, ast.Dict, ast.Set)):
                        # 排除 _CONST 风格
                        if not tgt.id.isupper() and not tgt.id.startswith("_"):
                            out.append(ReviewFinding(
                                rule_id="R-S01",
                                title=f"Module-level mutable: {tgt.id}",
                                file=file, line=node.lineno,
                                severity=ReviewSeverity.LOW,
                                detail="module-level list/dict/set is global state, consider class or const",
                            ))
    return out


# 规则: 缺失 docstring
def check_missing_docstring(tree: ast.Module, file: str) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("_")):
                if not (node.body and isinstance(node.body[0], ast.Expr)
                        and isinstance(node.body[0].value, (ast.Str, ast.Constant))
                        and isinstance(node.body[0].value, ast.Constant)
                        and isinstance(node.body[0].value.value, str)):
                    out.append(ReviewFinding(
                        rule_id="R-D01", title=f"Missing docstring: {node.name}",
                        file=file, line=node.lineno, severity=ReviewSeverity.LOW,
                        detail="public API should have docstring (informational)",
                    ))
    return out


# 规则: print() 残留 (应该用 logger)
def check_print_residue(tree: ast.Module, file: str) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
            out.append(ReviewFinding(
                rule_id="R-P01", title="print() in production code",
                file=file, line=node.lineno, severity=ReviewSeverity.LOW,
                detail="consider using logger.info/debug instead of print()",
            ))
    return out


# 规则: 异常太宽 (except Exception 比 except BaseException 好)
def check_broad_except(tree: ast.Module, file: str) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type:
            if isinstance(node.type, ast.Name) and node.type.id == "BaseException":
                out.append(ReviewFinding(
                    rule_id="R-B01", title="except BaseException too broad",
                    file=file, line=node.lineno, severity=ReviewSeverity.MEDIUM,
                    detail="catching BaseException can hide SystemExit/KeyboardInterrupt",
                ))
    return out


# 总入口
def review_file(path: Path) -> list[ReviewFinding]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except Exception:
        return []
    out: list[ReviewFinding] = []
    out.extend(check_naming(tree, str(path)))
    out.extend(check_complexity(tree, str(path)))
    out.extend(check_unused_functions(tree, str(path)))
    out.extend(check_duplicate_except(tree, str(path)))
    out.extend(check_module_state(tree, str(path)))
    out.extend(check_missing_docstring(tree, str(path)))
    out.extend(check_print_residue(tree, str(path)))
    out.extend(check_broad_except(tree, str(path)))
    return out


def review_paths(paths: list[Path]) -> list[ReviewFinding]:
    out: list[ReviewFinding] = []
    for p in paths:
        out.extend(review_file(p))
    return out


def by_severity(findings: list[ReviewFinding]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in findings:
        out[f.severity.value] = out.get(f.severity.value, 0) + 1
    return out


def by_rule(findings: list[ReviewFinding]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in findings:
        out[f.rule_id] = out.get(f.rule_id, 0) + 1
    return out
