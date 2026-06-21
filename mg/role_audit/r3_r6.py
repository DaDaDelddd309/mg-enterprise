"""
R3-R6: Backend / Frontend / SRE / Incident Response.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import ast
import re
from pathlib import Path

from ._base import BaseFinding


class BackendFinding(BaseFinding):
    pass


class UXFinding(BaseFinding):
    pass


class SREFinding(BaseFinding):
    pass


# ============= R3 =============

def check_thread_safety(tree: ast.Module, file: str) -> list[BackendFinding]:
    """线程安全 - 全局可变 + lock 缺失."""
    out: list[BackendFinding] = []
    has_global_mut = False
    has_lock = False
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and isinstance(node.value, (ast.List, ast.Dict, ast.Set)):
                    if not tgt.id.isupper():
                        has_global_mut = True
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in {"Lock", "RLock", "threading"}:
            has_lock = True
    if has_global_mut and not has_lock:
        out.append(BackendFinding(
            rule_id="B-T01", title="Global mutable state without lock",
            file=file, severity="high",
            detail="module has global mutable, but no Lock/RLock reference - thread unsafe",
        ))
    return out


def check_blocking_io(tree: ast.Module, file: str) -> list[BackendFinding]:
    """阻塞 IO - requests.get 在 async 函数里."""
    out: list[BackendFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.AsyncFunctionDef,)):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                    if isinstance(sub.func.value, ast.Name):
                        if sub.func.value.id == "requests" and sub.func.attr in {"get", "post", "put", "delete"}:
                            out.append(BackendFinding(
                                rule_id="B-B01", title="Blocking requests in async function",
                                file=file, line=sub.lineno, severity="high",
                                detail="use httpx.AsyncClient or aiohttp instead",
                            ))
    return out


def check_missing_timeout(tree: ast.Module, file: str) -> list[BackendFinding]:
    """requests 没 timeout."""
    out: list[BackendFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "requests":
                if not any(kw.arg == "timeout" for kw in node.keywords):
                    out.append(BackendFinding(
                        rule_id="B-T02", title="requests call without timeout",
                        file=file, line=node.lineno, severity="high",
                        detail="add timeout to avoid hanging forever",
                    ))
    return out


# ============= R4 =============

def check_console_log(path: Path, file: str) -> list[UXFinding]:
    """console.log 残留 (前端代码)."""
    if not file.endswith((".js", ".ts", ".tsx", ".jsx")):
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return []
    out: list[UXFinding] = []
    for i, line in enumerate(text.split("\n"), 1):
        if re.search(r"\bconsole\.(log|debug)\(", line):
            out.append(UXFinding(
                rule_id="U-C01", title="console.log in production",
                file=file, line=i, severity="low",
                detail="strip console.log before release",
            ))
    return out


def check_no_loading_state(path: Path, file: str) -> list[UXFinding]:
    """async 操作无 loading state (React 简化)."""
    if not file.endswith((".tsx", ".jsx")):
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return []
    if "useState" not in text:
        return []
    out: list[UXFinding] = []
    if "loading" not in text.lower() and "isPending" not in text and "isLoading" not in text:
        if "await" in text or "fetch" in text:
            out.append(UXFinding(
                rule_id="U-L01", title="No loading state detected",
                file=file, severity="medium",
                detail="async UI should show loading state to user",
            ))
    return out


def check_emoji_heavy(path: Path, file: str) -> list[UXFinding]:
    """emoji 过多 (不专业)."""
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return []
    non_ascii = sum(1 for c in text if ord(c) > 127)
    if non_ascii > 50:
        return [UXFinding(
            rule_id="U-E01", title=f"High non-ASCII density: {non_ascii}",
            file=file, severity="low",
            detail="consider using fewer emoji/special chars for international users",
        )]
    return []


# ============= R5/R6 =============

def check_no_healthcheck(tree: ast.Module, file: str) -> list[SREFinding]:
    """daemon 缺 healthcheck (接受 health/metrics/status/liveness/readiness)."""
    out: list[SREFinding] = []
    has_main = False
    for n in tree.body:
        if isinstance(n, ast.If) and isinstance(n.test, ast.Compare):
            if isinstance(n.test.left, ast.Name) and n.test.left.id == "__name__":
                if n.test.comparators and isinstance(n.test.comparators[0], ast.Constant):
                    if n.test.comparators[0].value == "__main__":
                        has_main = True
                        break
    if not has_main:
        return out
    has_health = False
    health_keywords = {"health", "metrics", "status", "liveness", "readiness", "ping"}
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(kw in n.name.lower() for kw in health_keywords):
                has_health = True
                break
    if not has_health:
        out.append(SREFinding(
            rule_id="S-H01", title="No /health endpoint detected",
            file=file, severity="medium",
            detail="daemon should expose health check (health/metrics/status) for k8s/loadbalancer",
        ))
    return out
