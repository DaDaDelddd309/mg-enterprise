"""MG Workflows 框架 - 预编排多步任务.

架构:
    - BaseWorkflow: 抽象基类 (步骤编排 + 输入输出 schema)
    - WorkflowRegistry: 注册表 (单例)
    - WorkflowCache: SQLite 缓存 (TTL)
    - Params: Jinja2 参数模板
    - WorkflowResult: 执行结果 (含 trace + screenshot)

设计原则:
    - 纯声明式: 步骤列表 + 依赖关系, 不写过程式逻辑
    - 可回放: 完整 trace (步骤 + 截图 + 输入输出)
    - 可缓存: 同样的输入返回缓存的结果
    - 可重试: 失败步骤可配置重试策略
"""

# noqa: A-G01 (god module by design)


from mg.workflows.base import (
    BaseWorkflow,
    WorkflowContext,
    WorkflowResult,
    WorkflowStatus,
    WorkflowStep,
    StepStatus,
)
from mg.workflows.registry import WorkflowRegistry
from mg.workflows.cache import WorkflowCache
from mg.workflows.params import Params, ParamSpec, ParamSchema

__all__ = [
    # 基类
    "BaseWorkflow",
    "WorkflowContext",
    "WorkflowResult",
    "WorkflowStatus",
    "WorkflowStep",
    "StepStatus",
    # 注册表
    "WorkflowRegistry",
    # 缓存
    "WorkflowCache",
    # 参数
    "Params",
    "ParamSpec",
    "ParamSchema",
]


def register_all() -> dict[str, type]:
    """注册所有 Workflow 到全局 Registry."""
    # 触发所有子包 import (确保所有 workflow class 被装饰注册)
    from mg.workflows import resource, data, query, media, auto  # noqa: F401
    from mg.workflows.registry import WorkflowRegistry as _Reg
    reg = _Reg()
    return reg.list_all()


# 模块导入时自动注册 (W61+ 老基建补完)
register_all()
