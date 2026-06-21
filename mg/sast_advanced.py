"""
W18: SAST 进阶 - 类型流 + 跨文件.
- TypeFlowAnalyzer: literal type 推断 (str/int/list/dict/None)
- CrossFileResolver: import chain 解析
- 5 个新规则:
  P001: Pydantic miss (dict 传给期望 BaseModel)
  P002: None deref (可能 None 调 .method())
  P003: list index out of bound (硬编码超 length)
  P004: bare except (except:)
  P005: import shadow (覆盖内置)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class PType(str, Enum):
    """推断类型."""
    INT = "int"
    STR = "str"
    LIST = "list"
    DICT = "dict"
    BOOL = "bool"
    NONE = "None"
    UNKNOWN = "unknown"


class PRuleSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class PFinding:
    """SAST finding."""
    rule_id: str
    title: str
    file: str
    line: int
    severity: PRuleSeverity
    snippet: str = ""
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "file": self.file,
            "line": self.line,
            "severity": self.severity.value,
            "snippet": self.snippet,
            "detail": self.detail,
        }


class TypeFlowAnalyzer(ast.NodeVisitor):
    """literal type 推断 (str/int/list/dict/bool/None)."""

    def __init__(self) -> None:
        self.env: dict[str, PType] = {}

    def infer(self, node: ast.AST) -> PType:
        """推断节点类型."""
        if isinstance(node, ast.Constant):
            v = node.value
            if v is None:
                return PType.NONE
            if isinstance(v, bool):
                return PType.BOOL
            if isinstance(v, int):
                return PType.INT
            if isinstance(v, str):
                return PType.STR
            if isinstance(v, list):
                return PType.LIST
            if isinstance(v, dict):
                return PType.DICT
        if isinstance(node, ast.List):
            return PType.LIST
        if isinstance(node, ast.Dict):
            return PType.DICT
        if isinstance(node, ast.Name) and node.id in self.env:
            return self.env[node.id]
        return PType.UNKNOWN

    def visit_Assign(self, node: ast.Assign) -> None:
        rhs_type = self.infer(node.value)
        for tgt in node.targets:
            if isinstance(tgt, ast.Name):
                self.env[tgt.id] = rhs_type
        self.generic_visit(node)


class CrossFileResolver:
    """import chain 解析 (简化: 同目录 + 父目录)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._cache: dict[str, Path | None] = {}

    def resolve(self, module: str, from_file: Path) -> Path | None:
        """解析 module 到文件路径."""
        key = f"{module}@{from_file}"
        if key in self._cache:
            return self._cache[key]
        candidates: list[Path] = []
        # 1. 同目录
        candidates.append(from_file.parent / f"{module}.py")
        candidates.append(from_file.parent / module / "__init__.py")
        # 2. 父目录往上 3 层
        for up in range(1, 4):
            base = from_file.parents[up] if len(from_file.parents) > up else None
            if base is None:
                break
            candidates.append(base / f"{module}.py")
            candidates.append(base / module / "__init__.py")
        for c in candidates:
            if c.exists():
                self._cache[key] = c
                return c
        self._cache[key] = None
        return None


# 规则检测
def check_pydantic_miss(tree: ast.Module, file: str) -> list[PFinding]:
    """P001: Pydantic BaseModel 调用传 dict."""
    out: list[PFinding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fname = None
        if isinstance(node.func, ast.Name):
            fname = node.func.id
        elif isinstance(node.func, ast.Attribute):
            fname = node.func.attr
        if fname in {"model_validate", "parse_obj", "model_construct"}:
            # 看第一个参数是不是 Dict
            if node.args:
                a = node.args[0]
                if isinstance(a, ast.Dict) or (
                    isinstance(a, ast.Name) and a.id in {"data", "payload", "obj", "d"}
                ):
                    out.append(PFinding(
                        rule_id="P001",
                        title="Pydantic model_validate with dict",
                        file=file,
                        line=node.lineno,
                        severity=PRuleSeverity.LOW,
                        snippet=ast.dump(a)[:80],
                    ))
    return out


def check_none_deref(tree: ast.Module, file: str) -> list[PFinding]:
    """P002: 可能 None 调 .method() (简化: 条件分支后调方法)."""
    out: list[PFinding] = []
    # 先找所有 is None check 的 (line, name)
    none_checks: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            if (isinstance(node.test.ops[0], ast.Is)
                and isinstance(node.test.left, ast.Name)):
                if (len(node.test.comparators) == 1
                    and isinstance(node.test.comparators[0], ast.Constant)
                    and node.test.comparators[0].value is None):
                    none_checks.append((node.lineno, node.test.left.id))
    # 找后续 .method() 调用, line > check line
    for sub in ast.walk(tree):
        if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name):
            for chk_line, chk_name in none_checks:
                if sub.value.id == chk_name and sub.lineno > chk_line:
                    out.append(PFinding(
                        rule_id="P002",
                        title=f"Possible None deref: {chk_name}.{sub.attr}",
                        file=file,
                        line=sub.lineno,
                        severity=PRuleSeverity.MEDIUM,
                        snippet=f"{chk_name}.{sub.attr}",
                    ))
                    break
    return out


def check_list_index_oob(tree: ast.Module, file: str, source: str = "") -> list[PFinding]:
    """P003: 硬编码 list[100] 但 list 实际只有 N 个."""
    out: list[PFinding] = []
    # 简化: 找 a = [1,2,3]; ... a[10]
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.List):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    length = len(node.value.elts)
                    # 找后续 tgt[N] 其中 N >= length
                    for sub in ast.walk(tree):
                        if (isinstance(sub, ast.Subscript)
                            and isinstance(sub.value, ast.Name)
                            and sub.value.id == tgt.id
                            and isinstance(sub.slice, ast.Constant)
                            and isinstance(sub.slice.value, int)
                            and sub.slice.value >= length):
                            out.append(PFinding(
                                rule_id="P003",
                                title=f"List index {sub.slice.value} >= len ({tgt.id})={length}",
                                file=file,
                                line=sub.lineno,
                                severity=PRuleSeverity.MEDIUM,
                                snippet=f"{tgt.id}[{sub.slice.value}]",
                                detail={"list_len": length},
                            ))
    return out


def check_bare_except(tree: ast.Module, file: str) -> list[PFinding]:
    """P004: bare except: (没有指定异常类型)."""
    out: list[PFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            out.append(PFinding(
                rule_id="P004",
                title="Bare except: catches all exceptions",
                file=file,
                line=node.lineno,
                severity=PRuleSeverity.MEDIUM,
                snippet="except:",
            ))
    return out


def check_import_shadow(tree: ast.Module, file: str) -> list[PFinding]:
    """P005: 覆盖内置 (from os import open 等)."""
    builtins_shadow = {
        "open", "id", "list", "dict", "set", "int", "str", "type",
        "input", "print", "file", "range", "map", "filter",
    }
    out: list[PFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name in builtins_shadow:
                    out.append(PFinding(
                        rule_id="P005",
                        title=f"Import shadows builtin: {alias.name}",
                        file=file,
                        line=node.lineno,
                        severity=PRuleSeverity.LOW,
                        snippet=f"from {node.module} import {alias.name}",
                    ))
    return out


# 总入口
def scan_file(path: Path) -> list[PFinding]:
    """扫一个文件 (W18 5 规则)."""
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except Exception:
        return []
    out: list[PFinding] = []
    out.extend(check_pydantic_miss(tree, str(path)))
    out.extend(check_none_deref(tree, str(path)))
    out.extend(check_list_index_oob(tree, str(path), source))
    out.extend(check_bare_except(tree, str(path)))
    out.extend(check_import_shadow(tree, str(path)))
    return out


def scan_paths(paths: list[Path]) -> list[PFinding]:
    out: list[PFinding] = []
    for p in paths:
        out.extend(scan_file(p))
    return out


def by_rule(findings: list[PFinding]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in findings:
        out[f.rule_id] = out.get(f.rule_id, 0) + 1
    return out
