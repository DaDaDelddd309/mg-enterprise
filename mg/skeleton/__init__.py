"""MG Skeleton - 真骨架 (W103).

从 skeleton_v2.py 拆分: 50 个内置骨架, 按 6 大类拆分到 6 个 .py.
真接入 workflow: 启发式映射, 真跑时通过关联 workflow id 调.
"""

from mg.skeleton.life import LIFE_SKELETONS
from mg.skeleton.work import WORK_SKELETONS
from mg.skeleton.study import STUDY_SKELETONS
from mg.skeleton.health import HEALTH_SKELETONS
from mg.skeleton.create import CREATE_SKELETONS
from mg.skeleton.tech import TECH_SKELETONS

ALL_SKELETONS = (
    LIFE_SKELETONS + WORK_SKELETONS + STUDY_SKELETONS
    + HEALTH_SKELETONS + CREATE_SKELETONS + TECH_SKELETONS
)

# 50 个内置, 8 个真接 workflow

__all__ = [
    "LIFE_SKELETONS", "WORK_SKELETONS", "STUDY_SKELETONS",
    "HEALTH_SKELETONS", "CREATE_SKELETONS", "TECH_SKELETONS",
    "ALL_SKELETONS",
]