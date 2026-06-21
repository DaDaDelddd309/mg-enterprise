"""
Example Plugin: AuditSecurity - 简单安全审计规则集.
展示: @plugin 装饰器 + 注册到 PluginRegistry.

Usage:
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    r.register_from_file(__file__, "audit_security")
    inst = r.load("audit_security")
    findings = inst.audit(source_code, target="x.py")
"""
from __future__ import annotations

import re
from mg.plugin import plugin, PluginType
from mg.audit import AuditLevel, AuditCategory, AuditFinding


@plugin(
    name="audit_security",
    plugin_type=PluginType.AUDIT,
    version="1.0.0",
    description="内置安全审计规则集 (硬编码密码/SQL 注入/路径穿越)",
    author="MG Team",
)
class AuditSecurity:
    RULES: list[dict] = [
        {
            "rule_id": "PLG-S001", "name": "no_hardcoded_password",
            "level": AuditLevel.CRITICAL,
            "category": AuditCategory.SECURITY,
            "description": "检测硬编码密码/密钥",
            "pattern": r'(?i)(password|api[_-]?key|secret|token)\s*[=:]\s*["\'][^"\']{8,}["\']',
        },
        {
            "rule_id": "PLG-S002", "name": "no_sql_injection",
            "level": AuditLevel.CRITICAL,
            "category": AuditCategory.SECURITY,
            "description": "检测 SQL 注入风险 (f-string 拼接)",
            "pattern": r'(?:execute|executemany)\s*\(\s*f["\']',
        },
        {
            "rule_id": "PLG-S003", "name": "no_eval_exec",
            "level": AuditLevel.ERROR,
            "category": AuditCategory.SECURITY,
            "description": "检测 eval/exec 使用",
            "pattern": r'\b(eval|exec)\s*\(',
        },
    ]

    def __init__(self) -> None:
        pass

    def audit(self, source_code: str, target: str = "") -> list[AuditFinding]:
        """跑规则集, 返回 findings."""
        out: list[AuditFinding] = []
        for r in self.RULES:
            m = re.search(r["pattern"], source_code)
            if m:
                out.append(AuditFinding(
                    rule_id=r["rule_id"], level=r["level"], category=r["category"],
                    title=r["name"], detail=r["description"],
                    target=target, source=self.MANIFEST.name,
                    evidence={"match": m.group(0)[:100]},
                ))
        return out
