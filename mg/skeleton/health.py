"""MG Skeleton - health (8 个).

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

HEALTH_SKELETONS = [
    Skeleton(
        id='diet_plan',
        name='饮食计划',
        category='health',
        template='目标: {goal}\n体重: {weight}\n过敏: {allergies}\n\n食谱:',
        inputs=['goal', 'weight', 'allergies'],
        workflows=[],
    ),
    Skeleton(
        id='sleep_track',
        name='睡眠追踪',
        category='health',
        template='天数: {days}\n目标: {hours}小时\n问题: {issue}\n\n建议:',
        inputs=['days', 'hours', 'issue'],
        workflows=[],
    ),
    Skeleton(
        id='mental_care',
        name='心理关怀',
        category='health',
        template='状态: {state}\n压力: {stress}\n倾诉: {topic}\n\n建议:',
        inputs=['state', 'stress', 'topic'],
        workflows=[],
    ),
    Skeleton(
        id='exercise_log',
        name='运动记录',
        category='health',
        template='类型: {type}\n时长: {duration}\n强度: {intensity}\n\n记录:',
        inputs=['type', 'duration', 'intensity'],
        workflows=[],
    ),
    Skeleton(
        id='med_check',
        name='体检解读',
        category='health',
        template='项目: {item}\n结果: {result}\n关注: {concern}\n\n解读:',
        inputs=['item', 'result', 'concern'],
        workflows=[],
    ),
    Skeleton(
        id='stress_relief',
        name='减压方案',
        category='health',
        template='场景: {scene}\n可用: {time}\n偏好: {preference}\n\n方案:',
        inputs=['scene', 'time', 'preference'],
        workflows=[],
    ),
    Skeleton(
        id='meal_prep',
        name='备餐计划',
        category='health',
        template='天数: {days}\n人数: {people}\n预算: {budget}\n\n计划:',
        inputs=['days', 'people', 'budget'],
        workflows=[],
    ),
    Skeleton(
        id='habit_track',
        name='习惯养成',
        category='health',
        template='习惯: {habit}\n当前: {current}\n目标: {goal}\n\n计划:',
        inputs=['habit', 'current', 'goal'],
        workflows=[],
    ),
]

ALL = HEALTH_SKELETONS
