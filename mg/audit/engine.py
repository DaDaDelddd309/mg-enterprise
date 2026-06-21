"""
W27 D2: Audit Engine - 规则链 + 多源对比 + 报告输出.
面向企业私有云: 审核工作流核心. 不依赖 LLM, 纯规则.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class AuditLevel(str, Enum):
    INFO = "info"
    WARN = "warn"
    ERROR = "error"
    CRITICAL = "critical"


class AuditCategory(str, Enum):
    SECURITY = "security"
    COMPLIANCE = "compliance"
    QUALITY = "quality"
    POLICY = "policy"
    BUSINESS = "business"
    CUSTOM = "custom"


@dataclass
class AuditFinding:
    rule_id: str
    level: AuditLevel
    category: AuditCategory
    title: str
    detail: str = ""
    target: str = ""  # 审核对象
    source: str = ""  # 哪个规则源
    evidence: dict[str, Any] = field(default_factory=dict)
    timestamp_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "level": self.level.value,
            "category": self.category.value,
            "title": self.title,
            "detail": self.detail,
            "target": self.target,
            "source": self.source,
            "evidence": self.evidence,
            "timestamp_ms": self.timestamp_ms,
        }


@dataclass
class AuditRule:
    """审核规则 - 一条规则 = 一个检查."""
    rule_id: str
    name: str
    category: AuditCategory
    level: AuditLevel
    description: str = ""
    tags: list[str] = field(default_factory=list)
    # check 函数签名: (target: Any, context: dict) -> list[AuditFinding]
    check: Any = None  # callable

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "category": self.category.value,
            "level": self.level.value,
            "description": self.description,
            "tags": self.tags,
        }


@dataclass
class AuditReport:
    """审核报告."""
    target: str = ""
    rules_run: int = 0
    findings: list[AuditFinding] = field(default_factory=list)
    by_level: dict[str, int] = field(default_factory=dict)
    by_category: dict[str, int] = field(default_factory=dict)
    by_source: dict[str, int] = field(default_factory=dict)
    duration_ms: int = 0
    passed: bool = False
    timestamp_ms: int = 0

    def compute_stats(self) -> None:
        self.by_level = dict(Counter(f.level.value for f in self.findings))
        self.by_category = dict(Counter(f.category.value for f in self.findings))
        self.by_source = dict(Counter(f.source for f in self.findings))
        # 通过: 无 critical/error
        self.passed = (
            self.by_level.get("critical", 0) == 0
            and self.by_level.get("error", 0) == 0
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "rules_run": self.rules_run,
            "findings": [f.to_dict() for f in self.findings],
            "by_level": self.by_level,
            "by_category": self.by_category,
            "by_source": self.by_source,
            "duration_ms": self.duration_ms,
            "passed": self.passed,
            "timestamp_ms": self.timestamp_ms,
        }


class AuditEngine:
    """审核引擎 - 规则链 + 多源对比 + 报告输出."""

    def __init__(self) -> None:
        self.rules: dict[str, AuditRule] = {}
        self.engines: dict[str, "AuditEngine"] = {}  # 子引擎 (对比)
        self.findings: list[AuditFinding] = []

    def add_rule(self, rule: AuditRule) -> None:
        if not rule.check:
            raise ValueError(f"rule {rule.rule_id} has no check function")
        self.rules[rule.rule_id] = rule

    def rule(
        self,
        rule_id: str,
        name: str,
        category: AuditCategory,
        level: AuditLevel,
        description: str = "",
        tags: list[str] | None = None,
    ):
        """装饰器: 把函数注册为规则."""
        def deco(fn):
            self.add_rule(AuditRule(
                rule_id=rule_id, name=name, category=category, level=level,
                description=description, tags=tags or [], check=fn,
            ))
            return fn
        return deco

    def add_subengine(self, name: str, engine: "AuditEngine") -> None:
        """添加子引擎 (用于对比)."""
        self.engines[name] = engine

    def audit(self, target: str, target_data: Any, context: dict | None = None) -> AuditReport:
        """跑全部规则 + 子引擎, 生成报告."""
        t0 = time.time()
        ctx = context or {}
        report = AuditReport(
            target=target,
            rules_run=len(self.rules) + sum(len(e.rules) for e in self.engines.values()),
            timestamp_ms=int(time.time() * 1000),
        )
        # 本引擎规则
        for r in self.rules.values():
            try:
                fs = r.check(target_data, ctx) or []
                for f in fs:
                    if not f.timestamp_ms:
                        f.timestamp_ms = int(time.time() * 1000)
                    f.source = f.source or "self"
                    if not f.target:
                        f.target = target
                    report.findings.append(f)
            except Exception as e:
                report.findings.append(AuditFinding(
                    rule_id=r.rule_id, level=AuditLevel.WARN,
                    category=AuditCategory.QUALITY,
                    title=f"rule {r.rule_id} crashed",
                    detail=str(e), target=target, source="self",
                    timestamp_ms=int(time.time() * 1000),
                ))
        # 子引擎
        for ename, eng in self.engines.items():
            sub = eng.audit(target, target_data, ctx)
            for f in sub.findings:
                f.source = ename
                report.findings.append(f)
        report.compute_stats()
        report.duration_ms = int((time.time() - t0) * 1000)
        return report

    def compare(self, target: str, sources: list[tuple[str, Any]]) -> AuditReport:
        """多源对比 - 每个 source 当独立 audit, 对比差异."""
        t0 = time.time()
        report = AuditReport(
            target=target,
            rules_run=len(self.rules) * len(sources),
            timestamp_ms=int(time.time() * 1000),
        )
        # 跑每个 source, 收集 findings
        per_source: dict[str, list[AuditFinding]] = {}
        for sname, sdata in sources:
            sub = AuditReport(target=f"{target}::{sname}")
            for r in self.rules.values():
                try:
                    fs = r.check(sdata, {"source": sname}) or []
                    for f in fs:
                        f.source = sname
                        if not f.target:
                            f.target = f"{target}::{sname}"
                        sub.findings.append(f)
                except Exception:
                    pass
            per_source[sname] = sub.findings
        # 对比: 出现在 1 个 source 但不在其它的 = 不一致, 标 WARN/ERROR
        all_rule_ids = set()
        for fs in per_source.values():
            for f in fs:
                all_rule_ids.add(f.rule_id)
        sources_names = [s[0] for s in sources]
        for rid in all_rule_ids:
            in_sources = {s: any(f.rule_id == rid for f in fs) for s, fs in per_source.items()}
            if len(set(in_sources.values())) > 1:
                # 不一致
                present = [s for s, v in in_sources.items() if v]
                absent = [s for s, v in in_sources.items() if not v]
                report.findings.append(AuditFinding(
                    rule_id=f"COMPARE-{rid}", level=AuditLevel.WARN,
                    category=AuditCategory.QUALITY,
                    title=f"Inconsistency on {rid}",
                    detail=f"present in {present}, absent in {absent}",
                    target=target, source="compare",
                    evidence={"in_sources": in_sources},
                    timestamp_ms=int(time.time() * 1000),
                ))
        # 同时把所有 source 的 findings 也归入
        for sname, fs in per_source.items():
            for f in fs:
                report.findings.append(f)
        report.compute_stats()
        report.duration_ms = int((time.time() - t0) * 1000)
        return report

    def render_markdown(self, report: AuditReport) -> str:
        """渲染 Markdown 报告."""
        lines = [
            f"# Audit Report: {report.target}",
            "",
            f"**Time**: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(report.timestamp_ms / 1000))}",
            f"**Rules Run**: {report.rules_run}",
            f"**Duration**: {report.duration_ms}ms",
            f"**Status**: {'PASS' if report.passed else 'FAIL'}",
            "",
            "## Summary",
            "",
            f"- **Findings**: {len(report.findings)}",
            f"- **Critical**: {report.by_level.get('critical', 0)}",
            f"- **Error**: {report.by_level.get('error', 0)}",
            f"- **Warn**: {report.by_level.get('warn', 0)}",
            f"- **Info**: {report.by_level.get('info', 0)}",
            "",
            "## By Category",
            "",
        ]
        for cat, n in sorted(report.by_category.items(), key=lambda x: -x[1]):
            lines.append(f"- {cat}: {n}")
        lines.append("")
        if report.findings:
            lines.append("## Findings")
            lines.append("")
            for f in sorted(report.findings, key=lambda x: ({"critical": 0, "error": 1, "warn": 2, "info": 3}.get(x.level.value, 4), x.rule_id)):
                lines.append(f"### [{f.level.value.upper()}] {f.title}")
                lines.append("")
                lines.append(f"- **Rule**: {f.rule_id}")
                lines.append(f"- **Category**: {f.category.value}")
                lines.append(f"- **Target**: {f.target}")
                lines.append(f"- **Source**: {f.source}")
                if f.detail:
                    lines.append(f"- **Detail**: {f.detail}")
                lines.append("")
        return "\n".join(lines)

    def save(self, report: AuditReport, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
