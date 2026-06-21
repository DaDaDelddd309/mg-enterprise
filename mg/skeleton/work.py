"""MG Skeleton - work (10 个).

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

WORK_SKELETONS = [
    Skeleton(
        id='meeting_summary',
        name='会议纪要',
        category='work',
        template='会议: {meeting}\n日期: {date}\n参与: {attendees}\n\n纪要:',
        inputs=['meeting', 'date', 'attendees'],
        workflows=['email_monitor'],
    ),
    Skeleton(
        id='weekly_report',
        name='周报',
        category='work',
        template='本周完成: {done}\n下周计划: {next}\n问题: {issues}\n\n报告:',
        inputs=['done', 'next', 'issues'],
        workflows=['log_analyzer'],
    ),
    Skeleton(
        id='project_proposal',
        name='项目方案',
        category='work',
        template='项目: {project}\n目标: {goal}\n资源: {resources}\n时间: {timeline}\n\n方案:',
        inputs=['project', 'goal', 'resources', 'timeline'],
        workflows=[],
    ),
    Skeleton(
        id='email_draft',
        name='邮件起草',
        category='work',
        template='收件人: {to}\n主题: {subject}\n要点: {points}\n\n正文:',
        inputs=['to', 'subject', 'points'],
        workflows=['email_monitor'],
    ),
    Skeleton(
        id='interview_qa',
        name='面试问答',
        category='work',
        template='职位: {position}\n公司: {company}\n候选人: {candidate}\n\n问答:',
        inputs=['position', 'company', 'candidate'],
        workflows=[],
    ),
    Skeleton(
        id='okr_set',
        name='OKR 设定',
        category='work',
        template='周期: {period}\n目标: {objective}\n关键结果: {key_results}\n\nOKR:',
        inputs=['period', 'objective', 'key_results'],
        workflows=[],
    ),
    Skeleton(
        id='risk_assess',
        name='风险评估',
        category='work',
        template='项目: {project}\n风险类别: {category}\n影响: {impact}\n\n评估:',
        inputs=['project', 'category', 'impact'],
        workflows=[],
    ),
    Skeleton(
        id='vendor_eval',
        name='供应商评估',
        category='work',
        template='供应商: {vendor}\n品类: {category}\n标准: {criteria}\n\n评估:',
        inputs=['vendor', 'category', 'criteria'],
        workflows=[],
    ),
    Skeleton(
        id='budget_plan',
        name='预算规划',
        category='work',
        template='部门: {department}\n项目: {project}\n年度: {year}\n\n预算:',
        inputs=['department', 'project', 'year'],
        workflows=[],
    ),
    Skeleton(
        id='perf_review',
        name='绩效评估',
        category='work',
        template='员工: {employee}\n周期: {period}\n表现: {performance}\n\n评估:',
        inputs=['employee', 'period', 'performance'],
        workflows=[],
    ),
]

ALL = WORK_SKELETONS
