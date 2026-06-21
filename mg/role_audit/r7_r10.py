"""
R7-R10: Security / DevEx / LSP / MCP.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import ast
import re
from pathlib import Path

from ._base import BaseFinding


class SecFinding(BaseFinding):
    pass


class DevExFinding(BaseFinding):
    pass


class LSPFinding(BaseFinding):
    pass


class MCPFinding(BaseFinding):
    pass


# ============= R7 Security =============

def check_hardcoded_secret(tree: ast.Module, file: str) -> list[SecFinding]:
    """硬编码密码/key."""
    out: list[SecFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            v = n.value
            if (re.match(r"^(sk|pk|api|token|secret|password|key)[_-][a-zA-Z0-9]{16,}$", v)
                or re.search(r"(?i)(api[_-]?key|secret|password|token)\s*=\s*[A-Za-z0-9_\-]{16,}", v)):
                out.append(SecFinding(
                    rule_id="X-S01", title="Hardcoded secret-like string",
                    file=file, line=n.lineno, severity="critical",
                    detail=f"possible secret: {v[:30]}...",
                ))
    return out


def check_sql_injection(tree: ast.Module, file: str) -> list[SecFinding]:
    """SQL 注入."""
    out: list[SecFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            if n.func.attr in {"execute", "executemany"}:
                if n.args and isinstance(n.args[0], (ast.JoinedStr, ast.BinOp)):
                    out.append(SecFinding(
                        rule_id="X-S02", title="SQL with f-string/BinOp (injection risk)",
                        file=file, line=n.lineno, severity="critical",
                        detail="use parameterized query",
                    ))
    return out


def check_path_traversal(tree: ast.Module, file: str) -> list[SecFinding]:
    """路径穿越."""
    out: list[SecFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open":
            if n.args and isinstance(n.args[0], (ast.Call, ast.BinOp, ast.JoinedStr)):
                out.append(SecFinding(
                    rule_id="X-S03", title="open() with dynamic path (traversal risk)",
                    file=file, line=n.lineno, severity="high",
                    detail="validate/sanitize path; use os.path.realpath check",
                ))
    return out


# ============= R8 DevEx =============

def check_no_pyproject(root: Path) -> list[DevExFinding]:
    """缺 pyproject.toml."""
    out: list[DevExFinding] = []
    if not (root / "pyproject.toml").exists():
        out.append(DevExFinding(
            rule_id="D-P01", title="No pyproject.toml",
            file=str(root), severity="high",
            detail="Python project should have pyproject.toml for deps/config",
        ))
    return out


def check_no_readme(root: Path) -> list[DevExFinding]:
    """缺 README."""
    out: list[DevExFinding] = []
    has_readme = any((root / n).exists() for n in ("README.md", "README.rst", "README.txt"))
    if not has_readme:
        out.append(DevExFinding(
            rule_id="D-R01", title="No README",
            file=str(root), severity="medium",
            detail="every repo should have README with quickstart",
        ))
    return out


def check_no_changelog(root: Path) -> list[DevExFinding]:
    """缺 CHANGELOG."""
    out: list[DevExFinding] = []
    has = any((root / n).exists() for n in ("CHANGELOG.md", "CHANGELOG.rst", "CHANGES.md"))
    if not has:
        out.append(DevExFinding(
            rule_id="D-C01", title="No CHANGELOG",
            file=str(root), severity="low",
            detail="track changes for users",
        ))
    return out


def check_no_lockfile(root: Path) -> list[DevExFinding]:
    """缺 lockfile."""
    out: list[DevExFinding] = []
    if not (root / "pyproject.toml").exists():
        return out
    has_lock = any((root / n).exists() for n in ("uv.lock", "poetry.lock", "Pipfile.lock", "requirements.txt"))
    if not has_lock:
        out.append(DevExFinding(
            rule_id="D-L01", title="No lockfile",
            file=str(root), severity="medium",
            detail="use uv/poetry/pipenv to pin deps for reproducibility",
        ))
    return out


# ============= R9 LSP =============

def check_index_speed(root: Path) -> list[LSPFinding]:
    """大文件索引慢."""
    out: list[LSPFinding] = []
    for p in root.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        try:
            size = p.stat().st_size
        except Exception:
            continue
        if size > 100_000:
            out.append(LSPFinding(
                rule_id="L-I01", title=f"Large file slows index: {p.name} ({size} bytes)",
                file=str(p), severity="low",
                detail="files > 100KB slow down LSP index, consider splitting",
            ))
    return out


# ============= R10 MCP =============

def check_mcp_schema(tree: ast.Module, file: str) -> list[MCPFinding]:
    """MCP tool 缺 inputSchema."""
    out: list[MCPFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in n.decorator_list:
                if isinstance(dec, ast.Name) and "tool" in dec.id.lower():
                    has_schema = False
                    for arg in n.args.args:
                        if "schema" in arg.arg.lower():
                            has_schema = True
                    if not has_schema:
                        out.append(MCPFinding(
                            rule_id="M-S01", title="MCP tool missing inputSchema",
                            file=file, line=n.lineno, severity="medium",
                            detail="MCP tools should declare inputSchema for clients",
                        ))
    return out
