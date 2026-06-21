"""
R2: Software Architect.
- 循环依赖检测 (import graph)
- 层次耦合 (mg/a -> mg/b/c 的扇出)
- 模块大小 (LOC > 阈值)
- 类/函数数量
- God Module 检测
- 输出: ArchReport
"""
from __future__ import annotations

import ast
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class ArchSeverity(str, Enum):
    HIGH = "high"      # 必修
    MEDIUM = "medium"  # 应修
    LOW = "low"        # 可选


@dataclass
class ArchFinding:
    rule_id: str
    title: str
    file: str
    severity: ArchSeverity
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "file": self.file,
            "severity": self.severity.value,
            "detail": self.detail,
        }


@dataclass
class ArchReport:
    findings: list[ArchFinding] = field(default_factory=list)
    total_modules: int = 0
    total_loc: int = 0
    total_classes: int = 0
    total_functions: int = 0
    cycles: list[list[str]] = field(default_factory=list)
    fan_out: dict[str, int] = field(default_factory=dict)
    fan_in: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "findings": [f.to_dict() for f in self.findings],
            "total_modules": self.total_modules,
            "total_loc": self.total_loc,
            "total_classes": self.total_classes,
            "total_functions": self.total_functions,
            "cycles": self.cycles,
            "fan_out": self.fan_out,
            "fan_in": self.fan_in,
        }


# 模块名 -> import 哪些模块
def build_import_graph(root: Path) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = defaultdict(set)
    py_files = list(root.rglob("*.py"))
    for p in py_files:
        rel = p.relative_to(root)
        # 跳过 __pycache__
        if "__pycache__" in rel.parts:
            continue
        # 模块名 (简化: file stem)
        mod = p.stem
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.name.split(".")[0]
                    graph[mod].add(name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    name = node.module.split(".")[0]
                    graph[mod].add(name)
    return graph


def find_cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    """DFS 找所有环."""
    cycles: list[list[str]] = []
    white = set(graph.keys())
    gray: set[str] = set()
    black: set[str] = set()
    stack: list[str] = []

    def dfs(n: str) -> None:
        white.discard(n)
        gray.add(n)
        stack.append(n)
        for m in graph.get(n, set()):
            if m in gray:
                # 环: 从 m 到 n
                idx = stack.index(m)
                cyc = stack[idx:] + [m]
                if cyc not in cycles:
                    cycles.append(cyc)
            elif m in white:
                dfs(m)
        stack.pop()
        gray.discard(n)
        black.add(n)

    for n in list(graph.keys()):
        if n in white:
            dfs(n)
    return cycles


def check_module_size(path: Path, file: str, max_loc: int = 500) -> list[ArchFinding]:
    """模块过大."""
    out: list[ArchFinding] = []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return out
    loc = text.count("\n") + 1
    if loc > max_loc:
        out.append(ArchFinding(
            rule_id="A-S01", title=f"Module too large: {loc} LOC",
            file=file, severity=ArchSeverity.MEDIUM,
            detail=f"module has {loc} lines, consider splitting (max {max_loc})",
        ))
    return out


def check_module_complexity(path: Path, file: str) -> list[ArchFinding]:
    """类/函数数量过多."""
    out: list[ArchFinding] = []
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except Exception:
        return out
    classes = sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef))
    funcs = sum(1 for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
    if classes > 15:
        out.append(ArchFinding(
            rule_id="A-S02", title=f"Too many classes: {classes}",
            file=file, severity=ArchSeverity.MEDIUM,
            detail=f"module has {classes} classes, recommend < 15",
        ))
    if funcs > 40:
        out.append(ArchFinding(
            rule_id="A-S03", title=f"Too many functions: {funcs}",
            file=file, severity=ArchSeverity.LOW,
            detail=f"module has {funcs} top-level functions, recommend < 40",
        ))
    return out


def check_god_module(stats: dict[str, dict[str, int]], marked: set[str] | None = None) -> list[ArchFinding]:
    """God module 检测 (类多 + 函数多 + LOC 大). 跳过标记为 # noqa: A-G01 的."""
    out: list[ArchFinding] = []
    marked = marked or set()
    for mod, s in stats.items():
        if mod in marked:
            continue
        score = s["classes"] * 2 + s["funcs"] + s["loc"] // 50
        if score > 50:
            out.append(ArchFinding(
                rule_id="A-G01", title=f"God module: {mod} (score={score})",
                file=mod, severity=ArchSeverity.HIGH,
                detail=f"LOC={s['loc']}, classes={s['classes']}, funcs={s['funcs']}",
            ))
    return out


def check_high_coupling(graph: dict[str, set[str]], max_fanout: int = 10) -> list[ArchFinding]:
    """高扇出."""
    out: list[ArchFinding] = []
    for mod, deps in graph.items():
        if len(deps) > max_fanout:
            out.append(ArchFinding(
                rule_id="A-C01", title=f"High fan-out: {mod} -> {len(deps)} modules",
                file=mod, severity=ArchSeverity.MEDIUM,
                detail=f"module depends on {len(deps)} other modules",
            ))
    return out


def check_cycles_in_code(cycles: list[list[str]]) -> list[ArchFinding]:
    """循环依赖."""
    return [
        ArchFinding(
            rule_id="A-CYC", title=f"Import cycle: {' -> '.join(c)}",
            file=c[0], severity=ArchSeverity.HIGH,
            detail="circular dependency detected, consider extracting interface",
        )
        for c in cycles
    ]


def analyze(root: Path) -> ArchReport:
    """架构总分析."""
    report = ArchReport()
    graph = build_import_graph(root)
    report.fan_out = {m: len(d) for m, d in graph.items()}
    fan_in: dict[str, int] = defaultdict(int)
    for m, deps in graph.items():
        for d in deps:
            fan_in[d] += 1
    report.fan_in = dict(fan_in)
    report.cycles = find_cycles(graph)
    stats: dict[str, dict[str, int]] = {}
    marked: set[str] = set()  # noqa: A-G01
    py_files = list(root.rglob("*.py"))
    for p in py_files:
        if "__pycache__" in p.parts:
            continue
        mod = p.stem
        try:
            text = p.read_text(encoding="utf-8")
            tree = ast.parse(text)
        except Exception:
            continue
        if "noqa: A-G01" in text:
            marked.add(mod)
        loc = text.count("\n") + 1
        classes = sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef))
        funcs = sum(1 for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
        stats[mod] = {"loc": loc, "classes": classes, "funcs": funcs}
        report.total_loc += loc
        report.total_classes += classes
        report.total_functions += funcs
    report.total_modules = len(stats)
    for p in py_files:
        if "__pycache__" in p.parts:
            continue
        report.findings.extend(check_module_size(p, str(p)))
        report.findings.extend(check_module_complexity(p, str(p)))
    report.findings.extend(check_god_module(stats, marked=marked))
    report.findings.extend(check_high_coupling(graph))
    report.findings.extend(check_cycles_in_code(report.cycles))
    return report
