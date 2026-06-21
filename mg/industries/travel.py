"""MG 4 行业方案 - 旅游 MG (W43).

行业特点:
    - 行程规划: 多目的地 + 时间 + 预算
    - 景点推荐: POI 搜索 + 评分 + 距离
    - 票务: 价格 + 余票 + 预订
    - 提醒: 出发前 + 行程中 + 返程
    - 拍照: 自动识别地标 + 写游记
    - 分享: 多平台 (微信/微博/小红书)

方案组件:
    - 30+ 旅游 skeleton
    - 5 persona (导游型/省钱型/冒险型/休闲型/文化型)
    - 1 部署包
    - 1 培训视频
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Optional


class TravelStyle(str, Enum):
    """旅游风格."""
    BUDGET = "budget"          # 省钱
    LUXURY = "luxury"          # 豪华
    ADVENTURE = "adventure"    # 冒险
    LEISURE = "leisure"        # 休闲
    CULTURAL = "cultural"      # 文化


@dataclass
class Destination:
    """目的地."""
    name: str
    country: str
    lat: float
    lon: float
    poi_count: int = 0
    rating: float = 0.0


@dataclass
class Itinerary:
    """行程."""
    destinations: list[Destination] = field(default_factory=list)
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    budget: float = 0.0
    style: TravelStyle = TravelStyle.LEISURE
    notes: str = ""

    def duration_days(self) -> int:
        if not self.start_date or not self.end_date:
            return 0
        return (self.end_date - self.start_date).days

    def total_poi(self) -> int:
        return sum(d.poi_count for d in self.destinations)

    def to_dict(self) -> dict[str, Any]:
        return {
            "destinations": [d.__dict__ for d in self.destinations],
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "budget": self.budget,
            "style": self.style.value,
            "notes": self.notes,
        }


@dataclass
class TravelPlan:
    """旅游方案 - 端到端."""
    itinerary: Itinerary
    recommended_pois: list[dict[str, Any]] = field(default_factory=list)
    ticket_options: list[dict[str, Any]] = field(default_factory=list)
    reminders: list[dict[str, Any]] = field(default_factory=list)
    photos: list[str] = field(default_factory=list)
    share_url: str = ""


class TravelMG:
    """旅游 MG 主入口.

    用法:
        mg = TravelMG()
        plan = mg.plan(
            destinations=[Destination(...)],
            start=datetime(2026, 7, 1),
            end=datetime(2026, 7, 7),
            budget=10000,
            style=TravelStyle.LEISURE,
        )
    """

    def plan(
        self,
        destinations: list[Destination],
        start: datetime,
        end: datetime,
        budget: float = 0.0,
        style: TravelStyle = TravelStyle.LEISURE,
    ) -> TravelPlan:
        """生成旅游方案."""
        it = Itinerary(
            destinations=destinations,
            start_date=start,
            end_date=end,
            budget=budget,
            style=style,
        )
        return TravelPlan(itinerary=it)

    def recommend_pois(self, dest: Destination, count: int = 5) -> list[dict[str, Any]]:
        """推荐景点."""
        return [{"name": f"POI-{i}", "rating": 4.5} for i in range(count)]

    def book_ticket(self, poi: str, date: datetime) -> dict[str, Any]:
        """订票."""
        return {"poi": poi, "date": date.isoformat(), "price": 100, "status": "booked"}

    def remind(self, plan: TravelPlan) -> list[dict[str, Any]]:
        """生成提醒."""
        return [
            {"type": "departure", "when": "T-1d", "msg": "明天出发"},
            {"type": "checkin", "when": "T-3h", "msg": "提前 3 小时到机场"},
        ]


__all__ = [
    "TravelStyle", "Destination", "Itinerary", "TravelPlan", "TravelMG",
]
