"""Task 数据类 + 状态机."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


class TaskState(str, Enum):
    """任务状态."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class StepStatus(str, Enum):
    """步骤状态."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


# 别名: TaskStatus 跟 TaskState 重叠, 保留兼容
TaskStatus = TaskState


@dataclass
class TaskStep:
    """任务步骤."""
    name: str
    action: str  # operator/workflow/skeleton name
    action_type: str = "workflow"  # operator/workflow/skeleton
    inputs: dict[str, Any] = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)
    status: StepStatus = StepStatus.PENDING
    output: Any = None
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_ms: float = 0.0
    max_retries: int = 0


@dataclass
class Task:
    """任务 (Secretary 的核心单元).

    Attributes:
        id: 任务 UUID
        name: 任务名
        intent: 用户意图 (如 "查询天气")
        steps: 步骤列表
        state: 状态
        priority: 优先级 1-5 (5=最高)
        max_duration: 总超时 (秒, None=不限)
        created_at: 创建时间
        started_at: 开始时间
        ended_at: 结束时间
        result: 最终结果
        metadata: 任意元数据
    """
    id: str
    name: str
    intent: str
    steps: list[TaskStep] = field(default_factory=list)
    state: TaskState = TaskState.PENDING
    priority: int = 3
    max_duration: Optional[float] = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    result: Any = None
    error: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "intent": self.intent,
            "state": self.state.value,
            "priority": self.priority,
            "steps": [
                {
                    "name": s.name, "action": s.action, "action_type": s.action_type,
                    "inputs": s.inputs, "depends_on": s.depends_on,
                    "status": s.status.value, "output": s.output, "error": s.error,
                    "duration_ms": s.duration_ms,
                }
                for s in self.steps
            ],
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "metadata": self.metadata,
        }

    @property
    def duration_sec(self) -> float:
        if self.started_at and self.ended_at:
            return (self.ended_at - self.started_at).total_seconds()
        return 0.0

    @property
    def is_done(self) -> bool:
        return self.state in (
            TaskState.SUCCESS, TaskState.FAILED, TaskState.PARTIAL,
            TaskState.CANCELLED, TaskState.TIMEOUT,
        )


__all__ = [
    "Task", "TaskState", "TaskStep", "StepStatus", "TaskStatus",
]
