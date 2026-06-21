"""BaseSkeleton - 场景模板抽象.

设计:
    - input_schema: pydantic BaseModel (用户输入约束)
    - pipeline: list[SkeletonStep] (动态步骤, LLM 填充内容)
    - output_format: md / html / rich / map
    - render_template: Jinja2 模板
    - execute: 渲染 + 填数据 + 渲染输出
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

_log = get_logger(__name__)


class SkeletonStatus(str, Enum):
    """骨架状态."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"


@dataclass
class SkeletonStep:
    """骨架步骤 (可由 LLM 填充).

    Attributes:
        name: 步骤名
        prompt: 提示词模板 (Jinja2)
        inputs_schema: 期望输入字段 (可选)
        output_key: 输出存到 context.outputs[key]
        depends_on: 依赖步骤
    """
    name: str
    prompt: str
    output_key: str
    depends_on: list[str] = field(default_factory=list)
    max_retries: int = 2


@dataclass
class SkeletonContext:
    """骨架执行上下文."""
    skeleton_name: str
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)  # 每步输出
    variables: dict[str, Any] = field(default_factory=dict)
    started_at: datetime = field(default_factory=datetime.now)

    def get(self, key: str, default: Any = None) -> Any:
        return self.variables.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.variables[key] = value


@dataclass
class SkeletonResult:
    """骨架结果."""
    skeleton_name: str
    status: SkeletonStatus
    inputs: dict[str, Any]
    outputs: dict[str, Any]
    final_content: str = ""  # 渲染后的最终内容
    error: Optional[str] = None
    duration_ms: float = 0.0
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "skeleton_name": self.skeleton_name,
            "status": self.status.value,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "final_content": self.final_content,
            "error": self.error,
            "duration_ms": self.duration_ms,
        }


class BaseSkeleton(ABC):
    """骨架模板抽象基类.

    子类必须:
        1. 定义 name / description / category
        2. 定义 input_schema (pydantic)
        3. 实现 define_pipeline() 返回 list[SkeletonStep]
        4. 实现 render_template() 返回 Jinja2 模板字符串
    """

    name: str = ""
    description: str = ""
    version: str = "1.0.0"
    category: str = "general"  # lifestyle/work/learning/health/creative
    output_format: str = "markdown"  # markdown/html/rich

    input_schema: type[BaseModel] = None  # type: ignore
    pipeline: list[SkeletonStep] = []
    render_template_str: str = ""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """子类化时自动注册到 SkeletonRegistry."""
        super().__init_subclass__(**kwargs)
        if cls.__name__ == "BaseSkeleton":
            return
        name = getattr(cls, "name", "")
        if not name:
            return
        try:
            from mg.skeletons.registry import SkeletonRegistry
            reg = SkeletonRegistry()
            if name not in reg.list_all():
                reg.register(cls)
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    def __init__(self) -> None:
        if not self.name:
            raise ValueError(f"{self.__class__.__name__} must define name")
        # 初始化为空, 然后延迟填充 (子类可覆盖 class attribute)
        self.pipeline: list[SkeletonStep] = []
        self.render_template_str: str = ""
        try:
            self.pipeline = self.define_pipeline()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        try:
            self.render_template_str = self.render_template()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    @abstractmethod
    def define_pipeline(self) -> list[SkeletonStep]:
        """返回 pipeline 步骤."""
        return []

    @abstractmethod
    def render_template(self) -> str:
        """返回最终渲染模板 (Jinja2)."""
        return ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "category": self.category,
            "output_format": self.output_format,
            "pipeline_steps": [s.name for s in self.pipeline],
        }


__all__ = [
    "BaseSkeleton",
    "SkeletonContext",
    "SkeletonResult",
    "SkeletonStatus",
    "SkeletonStep",
]
