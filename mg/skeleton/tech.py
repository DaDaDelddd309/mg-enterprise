"""MG Skeleton - tech (6 个).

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

TECH_SKELETONS = [
    Skeleton(
        id='code_review',
        name='代码审查',
        category='tech',
        template='代码: {code}\n关注: {focus}\n标准: {standard}\n\n审查:',
        inputs=['code', 'focus', 'standard'],
        workflows=['log_analyzer'],
    ),
    Skeleton(
        id='api_design',
        name='API 设计',
        category='tech',
        template='资源: {resource}\n操作: {action}\n格式: {format}\n\nAPI:',
        inputs=['resource', 'action', 'format'],
        workflows=[],
    ),
    Skeleton(
        id='arch_review',
        name='架构评审',
        category='tech',
        template='系统: {system}\n规模: {scale}\n关注: {focus}\n\n评审:',
        inputs=['system', 'scale', 'focus'],
        workflows=[],
    ),
    Skeleton(
        id='bug_investigate',
        name='Bug 调查',
        category='tech',
        template='现象: {symptom}\n重现: {repro}\n环境: {env}\n\n调查:',
        inputs=['symptom', 'repro', 'env'],
        workflows=['log_analyzer'],
    ),
    Skeleton(
        id='perf_optimize',
        name='性能优化',
        category='tech',
        template='瓶颈: {bottleneck}\n目标: {target}\n约束: {constraints}\n\n方案:',
        inputs=['bottleneck', 'target', 'constraints'],
        workflows=['disk_analyzer', 'large_file_scanner'],
    ),
    Skeleton(
        id='tech_doc',
        name='技术文档',
        category='tech',
        template='主题: {topic}\n受众: {audience}\n深度: {depth}\n\n文档:',
        inputs=['topic', 'audience', 'depth'],
        workflows=['json_to_table'],
    ),
]

ALL = TECH_SKELETONS
