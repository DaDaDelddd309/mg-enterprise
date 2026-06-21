"""MG 模板商店 (W55-W56) - skeleton + persona.

特性:
    - 模板上架
    - 设计师分成
    - 试运行
    - 购买 + 下载
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class TemplateType(str, Enum):
    SKELETON = "skeleton"
    PERSONA = "persona"


@dataclass
class TemplateListing:
    """模板上架."""
    id: str
    name: str
    type: TemplateType
    author: str
    price: float = 0.0
    revenue_share: float = 0.7  # 设计师 70%
    downloads: int = 0
    rating: float = 0.0
    approved: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    content: dict[str, Any] = field(default_factory=dict)


class TemplateStore:
    """模板商店."""

    def __init__(self) -> None:
        self.listings: dict[str, TemplateListing] = {}

    def publish(self, tpl: TemplateListing) -> bool:
        tpl.approved = False
        self.listings[tpl.id] = tpl
        return True

    def approve(self, tpl_id: str) -> bool:
        if tpl_id in self.listings:
            self.listings[tpl_id].approved = True
            return True
        return False

    def search(self, tpl_type: TemplateType = None,
               keyword: str = "") -> list[TemplateListing]:
        results = []
        for t in self.listings.values():
            if not t.approved:
                continue
            if tpl_type and t.type != tpl_type:
                continue
            if keyword and keyword.lower() not in t.name.lower():
                continue
            results.append(t)
        return results

    def purchase(self, tpl_id: str) -> Optional[TemplateListing]:
        if tpl_id in self.listings:
            self.listings[tpl_id].downloads += 1
            return self.listings[tpl_id]
        return None


__all__ = ["TemplateType", "TemplateListing", "TemplateStore"]
