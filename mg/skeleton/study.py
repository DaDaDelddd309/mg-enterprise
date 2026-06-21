"""MG Skeleton - study (8 个).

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

STUDY_SKELETONS = [
    Skeleton(
        id='study_plan',
        name='学习计划',
        category='study',
        template='目标: {goal}\n基础: {level}\n每天: {hours}\n\n计划:',
        inputs=['goal', 'level', 'hours'],
        workflows=[],
    ),
    Skeleton(
        id='book_summary',
        name='读书笔记',
        category='study',
        template='书名: {book}\n主题: {topic}\n章节: {chapter}\n\n笔记:',
        inputs=['book', 'topic', 'chapter'],
        workflows=[],
    ),
    Skeleton(
        id='course_outline',
        name='课程大纲',
        category='study',
        template='主题: {topic}\n时长: {duration}\n受众: {audience}\n\n大纲:',
        inputs=['topic', 'duration', 'audience'],
        workflows=[],
    ),
    Skeleton(
        id='exam_prep',
        name='考试准备',
        category='study',
        template='考试: {exam}\n日期: {date}\n当前水平: {level}\n\n准备:',
        inputs=['exam', 'date', 'level'],
        workflows=[],
    ),
    Skeleton(
        id='lang_learn',
        name='语言学习',
        category='study',
        template='语言: {language}\n目标: {goal}\n每天: {minutes}\n\n计划:',
        inputs=['language', 'goal', 'minutes'],
        workflows=[],
    ),
    Skeleton(
        id='research_note',
        name='研究笔记',
        category='study',
        template='课题: {topic}\n来源: {source}\n问题: {question}\n\n笔记:',
        inputs=['topic', 'source', 'question'],
        workflows=[],
    ),
    Skeleton(
        id='cert_prep',
        name='认证备考',
        category='study',
        template='认证: {cert}\n日期: {date}\n领域: {domain}\n\n计划:',
        inputs=['cert', 'date', 'domain'],
        workflows=[],
    ),
    Skeleton(
        id='skill_path',
        name='技能路径',
        category='study',
        template='技能: {skill}\n目标: {goal}\n基础: {level}\n\n路径:',
        inputs=['skill', 'goal', 'level'],
        workflows=[],
    ),
]

ALL = STUDY_SKELETONS
