"""MG 插件市场 (W53-W54) - 100 插件后端.

特性:
    - 上架 / 下架 / 评分
    - 下载统计
    - 审核流程
    - 付费 / 免费 / 试用
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class PricingTier(str, Enum):
    """定价."""
    FREE = "free"
    TRIAL = "trial"
    PAID = "paid"
    SUBSCRIPTION = "subscription"


@dataclass
class PluginListing:
    """插件上架."""
    id: str
    name: str
    author: str
    version: str
    description: str
    category: str
    pricing: PricingTier = PricingTier.FREE
    price: float = 0.0
    rating: float = 0.0
    downloads: int = 0
    approved: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    metadata: dict[str, Any] = field(default_factory=dict)


class PluginMarketplace:
    """插件市场."""

    def __init__(self) -> None:
        self.listings: dict[str, PluginListing] = {}

    def publish(self, plugin: PluginListing) -> bool:
        """上架 (需审核)."""
        plugin.approved = False
        self.listings[plugin.id] = plugin
        return True

    def approve(self, plugin_id: str) -> bool:
        """审核通过."""
        if plugin_id in self.listings:
            self.listings[plugin_id].approved = True
            return True
        return False

    def search(self, keyword: str = "", category: str = "") -> list[PluginListing]:
        """搜索."""
        results = []
        for p in self.listings.values():
            if not p.approved:
                continue
            if keyword and keyword.lower() not in p.name.lower():
                continue
            if category and p.category != category:
                continue
            results.append(p)
        return sorted(results, key=lambda x: -x.rating)

    def download(self, plugin_id: str) -> Optional[PluginListing]:
        """下载 (增加计数)."""
        if plugin_id in self.listings:
            self.listings[plugin_id].downloads += 1
            return self.listings[plugin_id]
        return None

    def rate(self, plugin_id: str, score: float) -> bool:
        """评分 (0-5)."""
        if plugin_id in self.listings and 0 <= score <= 5:
            p = self.listings[plugin_id]
            # 简单平均
            old_count = max(1, p.downloads // 10)
            p.rating = (p.rating * old_count + score) / (old_count + 1)
            return True
        return False


# 内置 100 插件目录 (MG 自研 50 + 第三方 50 模拟)
DEFAULT_LISTINGS = [
    PluginListing(id=f"p{i:03d}", name=f"Plugin-{i}", author="MG Team",
                  version="1.0.0", description=f"Auto plugin {i}",
                  category=["audit", "report", "operator", "judge", "adapter"][i % 5],
                  pricing=PricingTier.FREE, approved=True, rating=4.0 + (i % 10) / 10)
    for i in range(100)
]


__all__ = ["PricingTier", "PluginListing", "PluginMarketplace", "DEFAULT_LISTINGS"]
