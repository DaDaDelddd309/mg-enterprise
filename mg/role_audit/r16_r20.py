"""
R16-R20: Tech Writer / QA / Compliance / Support / PM.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import ast
from pathlib import Path

from ._base import BaseFinding


class DocFinding(BaseFinding):
    pass


class QAFinding(BaseFinding):
    pass


class ComplianceFinding(BaseFinding):
    pass


class SupportFinding(BaseFinding):
    pass


class PMFinding(BaseFinding):
    pass


# ============= R16 Tech Writer =============

def check_no_examples(root: Path) -> list[DocFinding]:
    """examples/ 目录缺失."""
    out: list[DocFinding] = []
    if not (root / "examples").exists():
        out.append(DocFinding(
            rule_id="W-E01", title="No examples/ directory",
            file=str(root), severity="low",
            detail="add runnable examples for new users",
        ))
    return out


def check_no_faq(root: Path) -> list[DocFinding]:
    """FAQ 缺失."""
    out: list[DocFinding] = []
    if not (root / "FAQ.md").exists() and not (root / "docs" / "FAQ.md").exists():
        out.append(DocFinding(
            rule_id="W-F01", title="No FAQ",
            file=str(root), severity="low",
            detail="add FAQ for common questions",
        ))
    return out


# ============= R17 QA =============

def check_no_assertions(tree: ast.Module, file: str) -> list[QAFinding]:
    """测试文件无 assertion."""
    if "test_" not in Path(file).stem:
        return []
    has_assert = any(isinstance(n, ast.Assert) for n in ast.walk(tree))
    if not has_assert:
        return [QAFinding(
            rule_id="Q-A01", title="Test file with no assertions",
            file=file, severity="high",
            detail="every test must assert something",
        )]
    return []


# ============= R18 Compliance =============

def check_no_license(root: Path) -> list[ComplianceFinding]:
    """缺 LICENSE."""
    out: list[ComplianceFinding] = []
    has = any((root / n).exists() for n in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"))
    if not has:
        out.append(ComplianceFinding(
            rule_id="C-L01", title="No LICENSE file",
            file=str(root), severity="high",
            detail="open source requires LICENSE; choose MIT/Apache-2.0",
        ))
    return out


def check_pii_collection(tree: ast.Module, file: str) -> list[ComplianceFinding]:
    """PII 收集 (GDPR)."""
    pii_keys = {"ssn", "social_security", "passport", "id_card", "credit_card", "card_number"}
    out: list[ComplianceFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            v = n.value.lower()
            if any(p in v for p in pii_keys):
                out.append(ComplianceFinding(
                    rule_id="C-P01", title="Possible PII field reference",
                    file=file, line=n.lineno, severity="medium",
                    detail="ensure GDPR/CCPA compliance for PII handling",
                ))
    return out


# ============= R19 Support =============

def check_vague_error(tree: ast.Module, file: str) -> list[SupportFinding]:
    """错误信息不明确."""
    out: list[SupportFinding] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Raise) and n.exc:
            if isinstance(n.exc, ast.Call) and n.exc.args:
                if isinstance(n.exc.args[0], ast.Constant) and isinstance(n.exc.args[0].value, str):
                    msg = n.exc.args[0].value
                    if msg.lower() in {"error", "failed", "exception", "oops", "bad"}:
                        out.append(SupportFinding(
                            rule_id="S-V01", title=f"Vague error message: {msg}",
                            file=file, line=n.lineno, severity="low",
                            detail="be specific: include what failed and how to fix",
                        ))
    return out


def check_no_issue_template(root: Path) -> list[SupportFinding]:
    """缺 issue template."""
    out: list[SupportFinding] = []
    gh_issue = root / ".github" / "ISSUE_TEMPLATE"
    if not gh_issue.exists() and (root / ".github").exists():
        out.append(SupportFinding(
            rule_id="S-T01", title="No GitHub issue template",
            file=str(gh_issue), severity="low",
            detail="add bug_report.md / feature_request.md for clearer issues",
        ))
    return out


# ============= R20 PM =============

def check_no_metrics(root: Path) -> list[PMFinding]:
    """无 metrics."""
    out: list[PMFinding] = []
    has = any((root / p).exists() for p in [
        "metrics.md", "KPI.md", "docs/metrics.md", "outputs/metrics",
    ])
    if not has:
        out.append(PMFinding(
            rule_id="P-M01", title="No product metrics",
            file=str(root), severity="low",
            detail="define north star + leading indicators",
        ))
    return out


def check_no_user_journey(root: Path) -> list[PMFinding]:
    """无 user journey 文档."""
    out: list[PMFinding] = []
    if not (root / "docs" / "USER_JOURNEY.md").exists() and not (root / "USER_JOURNEY.md").exists():
        out.append(PMFinding(
            rule_id="P-J01", title="No user journey doc",
            file=str(root), severity="low",
            detail="map the happy path for product decisions",
        ))
    return out
