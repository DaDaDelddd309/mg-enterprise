"""MG Skeleton - life (10 个).

从 skeleton_v2.py 拆分, 真接入 workflow (heuristic).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

@dataclass
class Skeleton:
    """单个骨架: 模板 + 输入字段 + 关联 workflow."""
    id: str
    name: str
    category: str
    template: str
    inputs: list[str]
    workflows: list[str] = field(default_factory=list)

LIFE_SKELETONS = [
    Skeleton(
        id='travel_plan',
        name='旅游规划',
        category='life',
        template='目的地: {destination}\n天数: {days}\n预算: {budget}\n偏好: {preference}\n\n推荐行程:',
        inputs=['destination', 'days', 'budget', 'preference'],
        workflows=['flight_query', 'weather_query'],
    ),
    Skeleton(
        id='food_recommend',
        name='美食推荐',
        category='life',
        template='城市: {city}\n口味: {taste}\n场景: {scene}\n预算: {budget}\n\n推荐:',
        inputs=['city', 'taste', 'scene', 'budget'],
        workflows=[],
    ),
    Skeleton(
        id='shopping_guide',
        name='购物指南',
        category='life',
        template='品类: {category}\n预算: {budget}\n品牌偏好: {brand}\n\n推荐:',
        inputs=['category', 'budget', 'brand'],
        workflows=[],
    ),
    Skeleton(
        id='home_clean',
        name='家居清洁',
        category='life',
        template='房间: {room}\n面积: {area}\n频率: {frequency}\n\n清洁方案:',
        inputs=['room', 'area', 'frequency'],
        workflows=[],
    ),
    Skeleton(
        id='pet_care',
        name='宠物护理',
        category='life',
        template='宠物: {pet}\n年龄: {age}\n问题: {issue}\n\n建议:',
        inputs=['pet', 'age', 'issue'],
        workflows=[],
    ),
    Skeleton(
        id='gift_idea',
        name='礼物灵感',
        category='life',
        template='对象: {recipient}\n场合: {occasion}\n预算: {budget}\n\n推荐:',
        inputs=['recipient', 'occasion', 'budget'],
        workflows=[],
    ),
    Skeleton(
        id='moving_plan',
        name='搬家规划',
        category='life',
        template='起点: {from}\n终点: {to}\n物品: {items}\n时间: {date}\n\n方案:',
        inputs=['from', 'to', 'items', 'date'],
        workflows=[],
    ),
    Skeleton(
        id='party_plan',
        name='派对规划',
        category='life',
        template='主题: {theme}\n人数: {guests}\n预算: {budget}\n\n策划:',
        inputs=['theme', 'guests', 'budget'],
        workflows=[],
    ),
    Skeleton(
        id='date_plan',
        name='约会规划',
        category='life',
        template='对象: {partner}\n预算: {budget}\n偏好: {preference}\n时间: {when}\n\n推荐:',
        inputs=['partner', 'budget', 'preference', 'when'],
        workflows=[],
    ),
    Skeleton(
        id='fitness_plan',
        name='健身计划',
        category='life',
        template='目标: {goal}\n当前水平: {level}\n每周: {frequency}\n\n计划:',
        inputs=['goal', 'level', 'frequency'],
        workflows=[],
    ),
]

ALL = LIFE_SKELETONS
