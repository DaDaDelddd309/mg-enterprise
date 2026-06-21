"""MG 4 行业方案 - 餐饮 MG (W43)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class DiningStyle(str, Enum):
    """餐饮风格."""
    FAST = "fast"          # 快餐
    CASUAL = "casual"      # 休闲
    FINE = "fine"          # 高级
    BUFFET = "buffet"      # 自助
    DELIVERY = "delivery"  # 外卖


@dataclass
class Dish:
    """菜品."""
    name: str
    price: float
    category: str = "main"
    spicy: int = 0  # 0-5
    vegetarian: bool = False
    rating: float = 0.0


@dataclass
class Order:
    """订单."""
    id: str
    table: str = ""
    items: list[Dish] = field(default_factory=list)
    status: str = "pending"  # pending/confirmed/cooking/ready/served/paid
    total: float = 0.0
    created_at: datetime = field(default_factory=datetime.now)

    def calculate_total(self) -> float:
        self.total = sum(d.price for d in self.items)
        return self.total


@dataclass
class QueueTicket:
    """排队票."""
    number: str
    party_size: int
    estimated_wait_min: int
    position: int
    issued_at: datetime = field(default_factory=datetime.now)


class DiningMG:
    """餐饮 MG 主入口."""

    def queue(self, party_size: int) -> QueueTicket:
        """排队."""
        return QueueTicket(
            number=f"A{np.random.randint(1, 100)}",
            party_size=party_size,
            estimated_wait_min=20,
            position=5,
        )

    def order(self, dishes: list[Dish], table: str = "") -> Order:
        """下单."""
        o = Order(id=f"o{np.random.randint(10000, 99999)}", table=table, items=dishes)
        o.calculate_total()
        return o

    def recommend(self, style: DiningStyle, n: int = 3) -> list[Dish]:
        """推荐菜品."""
        return [Dish(name=f"推荐-{i}", price=58) for i in range(n)]

    def review(self, dish: Dish, score: int) -> dict[str, Any]:
        """评价."""
        return {"dish": dish.name, "score": score, "ts": datetime.now().isoformat()}


import numpy as _np  # noqa: E402
np = _np


__all__ = [
    "DiningStyle", "Dish", "Order", "QueueTicket", "DiningMG",
]
