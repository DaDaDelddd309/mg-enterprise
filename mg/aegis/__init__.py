"""MG_MGX AEGIS 红蓝审查 (明星机制 #2) 统一导出.

使用:
    from mg.aegis import AegisCore, Severity, Finding

    aegis = AegisCore()
    result = aegis.review_files(["mg/core/llm_provider.py", "mg/workflows/auto/login.py"])
    print(f"\\nAEGIS 安全评分: {result['score']}/100")
    print(f"评级: {result['grade']}")
    print(f"Red 攻击队发现: {result['red_count']} 项")
    print(f"Blue 防御队发现: {result['blue_count']} 项")
"""

# noqa: A-G01 (god module by design)

from mg.aegis.redblue import (
    AegisCore,
    BaseTeam,
    BlueTeam,
    Finding,
    PurpleTeam,
    RedTeam,
    Severity,
)

__all__ = [
    "AegisCore",
    "BaseTeam",
    "BlueTeam",
    "Finding",
    "PurpleTeam",
    "RedTeam",
    "Severity",
]
