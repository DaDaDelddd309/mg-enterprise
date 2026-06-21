"""
R11-R15: Embedded / A11y / Data / Performance / i18n.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import ast
from pathlib import Path

from ._base import BaseFinding


class EmbeddedFinding(BaseFinding):
    pass


class A11yFinding(BaseFinding):
    pass


class DataFinding(BaseFinding):
    pass


class PerfFinding(BaseFinding):
    pass


class I18nFinding(BaseFinding):
    pass


# ============= R11 Embedded =============

def check_heavy_imports(tree: ast.Module, file: str) -> list[EmbeddedFinding]:
    """重型 import."""
    heavy = {"pandas", "torch", "tensorflow", "sklearn", "numpy", "scipy"}
    out: list[EmbeddedFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                top = a.name.split(".")[0]
                if top in heavy:
                    out.append(EmbeddedFinding(
                        rule_id="E-H01", title=f"Heavy import: {top}",
                        file=file, line=n.lineno, severity="medium",
                        detail=f"{top} adds MBs to memory; defer or use lighter alternative for embedded",
                    ))
    return out


def check_offline_compat(root: Path) -> list[EmbeddedFinding]:
    """缺离线打包."""
    out: list[EmbeddedFinding] = []
    if not (root / "build").exists():
        out.append(EmbeddedFinding(
            rule_id="E-O01", title="No build/offline directory",
            file=str(root), severity="medium",
            detail="embedded/offline deployment should have build artifact",
        ))
    return out


# ============= R12 A11y =============

def check_image_alt(path: Path, file: str) -> list[A11yFinding]:
    """<img> 缺 alt."""
    if not file.endswith((".tsx", ".jsx", ".html", ".vue")):
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return []
    import re
    out: list[A11yFinding] = []
    for i, line in enumerate(text.split("\n"), 1):
        if re.search(r"<img\b(?![^>]*\balt=)[^>]*>", line):
            out.append(A11yFinding(
                rule_id="A-A01", title="<img> missing alt attribute",
                file=file, line=i, severity="medium",
                detail="add alt='' for screen readers",
            ))
    return out


def check_button_label(path: Path, file: str) -> list[A11yFinding]:
    """<button> 缺 aria-label."""
    if not file.endswith((".tsx", ".jsx", ".html", ".vue")):
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return []
    import re
    out: list[A11yFinding] = []
    for i, line in enumerate(text.split("\n"), 1):
        m = re.search(r"<button\b([^>]*)>(.*?)</button>", line)
        if m:
            attrs, content = m.group(1), m.group(2)
            if "aria-label" not in attrs and not content.strip():
                out.append(A11yFinding(
                    rule_id="A-B01", title="<button> without label",
                    file=file, line=i, severity="medium",
                    detail="button needs visible text or aria-label",
                ))
    return out


# ============= R13 Data =============

def check_no_migration(root: Path) -> list[DataFinding]:
    """缺 migration."""
    out: list[DataFinding] = []
    mig_dirs = ["migrations", "alembic", "migrate"]
    has = any((root / d).exists() for d in mig_dirs)
    if not has and (root / "mg" / "trend.py").exists():
        out.append(DataFinding(
            rule_id="T-M01", title="No DB migration directory",
            file=str(root), severity="medium",
            detail="using SQLite? add alembic or similar for schema migration",
        ))
    return out


def check_db_no_backup(root: Path) -> list[DataFinding]:
    """DB 无 backup 策略."""
    out: list[DataFinding] = []
    if not (root / "scripts" / "backup.py").exists() and not (root / "scripts" / "snapshot.py").exists():
        if any((root / "outputs").rglob("*.db")):
            out.append(DataFinding(
                rule_id="T-B01", title="DB file exists but no backup script",
                file=str(root), severity="medium",
                detail="add cron backup or offsite sync",
            ))
    return out


# ============= R14 Performance =============

def check_n_plus_one(tree: ast.Module, file: str) -> list[PerfFinding]:
    """N+1 - for 循环里 query."""
    out: list[PerfFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.For):
            for sub in ast.walk(n):
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                    if sub.func.attr in {"execute", "get", "filter", "find"}:
                        out.append(PerfFinding(
                            rule_id="P-N01", title="Potential N+1 query in loop",
                            file=file, line=sub.lineno, severity="high",
                            detail="use batch/IN query to avoid N+1",
                        ))
                        break
    return out


def check_string_concat_in_loop(tree: ast.Module, file: str) -> list[PerfFinding]:
    """for 循环里字符串拼接 (只查 string +=, 排除 int)."""
    out: list[PerfFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.For):
            for sub in ast.walk(n):
                if isinstance(sub, ast.AugAssign) and isinstance(sub.op, ast.Add):
                    if isinstance(sub.target, ast.Name):
                        # 排除 int 计数 (i += 1)
                        rhs_type = type(sub.value).__name__
                        if rhs_type in {"Constant", "JoinedStr", "BinOp", "Call", "Name", "Attribute"}:
                            # Constant 的话看是不是 str
                            if isinstance(sub.value, ast.Constant) and not isinstance(sub.value.value, str):
                                continue
                            out.append(PerfFinding(
                                rule_id="P-S01", title="Possible string concat in loop",
                                file=file, line=sub.lineno, severity="medium",
                                detail="use list + ''.join() or io.StringIO",
                            ))
    return out


# ============= R15 i18n =============

def check_unicode_in_user_string(tree: ast.Module, file: str) -> list[I18nFinding]:
    """用户可见字符串含中文/日文 (排除 docstring 上下文)."""
    out: list[I18nFinding] = []
    # 找所有 docstring 节点 (Expr/Constant str) 的位置, 用于排除
    docstring_lines: set[int] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                ds = node.body[0]
                end = getattr(ds, "end_lineno", ds.lineno)
                for ln in range(ds.lineno, end + 1):
                    docstring_lines.add(ln)
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            v = n.value
            if any("\u4e00" <= c <= "\u9fff" or "\u3040" <= c <= "\u30ff" for c in v):
                if len(v) > 5 and n.lineno not in docstring_lines:
                    out.append(I18nFinding(
                        rule_id="I-U01", title=f"CJK in user-visible string: {v[:30]}",
                        file=file, line=n.lineno, severity="low",
                        detail="user-visible string should ideally be i18n.gettext'd",
                    ))
    return out
