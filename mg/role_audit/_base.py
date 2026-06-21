"""
Role audit 基础类型 - 独立文件避免循环.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class BaseFinding:
    """所有角色 finding 的基类."""
    rule_id: str
    title: str
    file: str
    line: int = 0
    severity: str = "medium"
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)
