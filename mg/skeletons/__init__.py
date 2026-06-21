"""MG Skeleton Template Layer - 场景模板.

架构:
    - BaseSkeleton: 模板抽象 (input schema + pipeline + output)
    - SkeletonRegistry: 注册表
    - SkeletonEngine: 执行 pipeline
    - Validator: JSON Schema 验证
    - Renderer: 多格式输出 (md/html/rich)

与 Workflow 区别:
    - Workflow: 固定步骤 + 强类型 Python 实现
    - Skeleton: JSON 模板 + LLM 填充 + 多步 pipeline
"""

# noqa: A-G01 (god module by design)


from mg.skeletons.base import (
    BaseSkeleton,
    SkeletonContext,
    SkeletonResult,
    SkeletonStep,
    SkeletonStatus,
)
from mg.skeletons.registry import SkeletonRegistry
from mg.skeletons.engine import SkeletonEngine
from mg.skeletons.validator import SkeletonValidator
from mg.skeletons.renderer import SkeletonRenderer
# 触发 4 个 templates 子包 import (W61+ 老基建补完)
from mg.skeletons import templates  # noqa: F401

__all__ = [
    "BaseSkeleton",
    "SkeletonContext",
    "SkeletonResult",
    "SkeletonStatus",
    "SkeletonStep",
    "SkeletonRegistry",
    "SkeletonEngine",
    "SkeletonValidator",
    "SkeletonRenderer",
]
