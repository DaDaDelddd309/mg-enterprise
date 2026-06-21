"""MG Skeleton - create (8 个).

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

CREATE_SKELETONS = [
    Skeleton(
        id='blog_post',
        name='博客文章',
        category='create',
        template='主题: {topic}\n受众: {audience}\n长度: {length}\n\n大纲:',
        inputs=['topic', 'audience', 'length'],
        workflows=[],
    ),
    Skeleton(
        id='video_script',
        name='视频脚本',
        category='create',
        template='主题: {topic}\n时长: {duration}\n风格: {style}\n\n脚本:',
        inputs=['topic', 'duration', 'style'],
        workflows=[],
    ),
    Skeleton(
        id='story_plot',
        name='故事大纲',
        category='create',
        template='类型: {genre}\n主角: {protagonist}\n主题: {theme}\n\n大纲:',
        inputs=['genre', 'protagonist', 'theme'],
        workflows=[],
    ),
    Skeleton(
        id='poem_write',
        name='诗歌创作',
        category='create',
        template='主题: {theme}\n风格: {style}\n长度: {length}\n\n诗:',
        inputs=['theme', 'style', 'length'],
        workflows=[],
    ),
    Skeleton(
        id='song_lyric',
        name='歌词创作',
        category='create',
        template='主题: {theme}\n情绪: {mood}\n风格: {style}\n\n歌词:',
        inputs=['theme', 'mood', 'style'],
        workflows=[],
    ),
    Skeleton(
        id='design_brief',
        name='设计简报',
        category='create',
        template='项目: {project}\n受众: {audience}\n目标: {goal}\n\n简报:',
        inputs=['project', 'audience', 'goal'],
        workflows=[],
    ),
    Skeleton(
        id='art_prompt',
        name='绘画提示',
        category='create',
        template='主题: {subject}\n风格: {style}\n氛围: {mood}\n\n提示:',
        inputs=['subject', 'style', 'mood'],
        workflows=[],
    ),
    Skeleton(
        id='podcast_outline',
        name='播客大纲',
        category='create',
        template='主题: {topic}\n时长: {duration}\n嘉宾: {guest}\n\n大纲:',
        inputs=['topic', 'duration', 'guest'],
        workflows=[],
    ),
]

ALL = CREATE_SKELETONS
