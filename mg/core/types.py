"""核心类型系统.

设计原则:
    - 用 dataclass 而非 Pydantic BaseModel (轻量, 无运行时开销)
    - 用 Enum 替代字符串字面量
    - 用 Protocol 替代 ABC (鸭子类型, 更灵活)
    - 所有 Optional 字段必须有明确的 sentinel 默认值
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, NewType, Optional


# ============================================================
# 通用类型别名
# ============================================================

# 任务 ID (UUID 字符串)
TaskId = NewType("TaskId", str)
StepId = NewType("StepId", str)
OperatorId = NewType("OperatorId", str)
WorkflowId = NewType("WorkflowId", str)
SkeletonId = NewType("SkeletonId", str)


def _new_id() -> str:
    """生成短 ID (前 8 位 UUID)."""
    return uuid.uuid4().hex[:8]


# ============================================================
# 状态枚举
# ============================================================


class TaskState(str, Enum):
    """任务生命周期状态."""

    PENDING = "pending"          # 已提交, 等待执行
    RUNNING = "running"          # 正在执行
    PAUSED = "paused"            # 暂停 (用户可恢复)
    COMPLETED = "completed"      # 成功完成
    FAILED = "failed"            # 失败 (可能已自愈)
    CANCELLED = "cancelled"      # 用户取消


class StepState(str, Enum):
    """单个步骤的执行状态."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"          # 降级跳过
    BLOCKED = "blocked"          # 被前置依赖阻塞


class LogLevel(str, Enum):
    """日志级别."""

    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class StealthLevel(int, Enum):
    """反爬强度级别."""

    OFF = 0           # 不反爬
    BASIC = 1         # 基础 (User-Agent, 默认 headers)
    NORMAL = 2        # 普通 (Cookie 持久化, 简单重试)
    STRONG = 3        # 强 (AntiDetect, 指纹伪装, 虚拟信号) - 微信/小红书级别
    PARANOID = 4      # 偏执 (多层代理, 全套隐身) - 极端反爬


class PersonaName(str, Enum):
    """助手性格名称."""

    WARM_SENIOR = "warm_senior"          # 暖男学长
    PROFESSIONAL_GUIDE = "pro_guide"     # 专业导游
    EFFICIENT_ASSISTANT = "efficient"    # 干练助理
    TECH_GEEK = "tech_geek"              # 技术宅
    FOODIE = "foodie"                    # 美食家


class IntentCategory(str, Enum):
    """意图分类 (粗粒度)."""

    QUERY = "query"                # 查询 (天气/股票/...)
    ACTION = "action"              # 操作 (填表/发邮件/...)
    CREATE = "create"              # 创作 (文章/视频/...)
    ANALYZE = "analyze"            # 分析 (数据/报告/...)
    AUTOMATE = "automate"          # 自动化 (工作流)
    UNKNOWN = "unknown"


# ============================================================
# 核心数据类
# ============================================================


@dataclass(frozen=True)
class Location:
    """地理位置 (经纬度)."""

    lat: float
    lng: float
    name: str = ""
    address: str = ""


@dataclass(frozen=True)
class TimeRange:
    """时间范围."""

    start: datetime
    end: datetime

    def duration_seconds(self) -> float:
        return (self.end - self.start).total_seconds()


@dataclass
class Intent:
    """用户意图 (解析后的)."""

    surface: str                           # 表层意图 (字面)
    deep: str                             # 深层意图 (推断)
    category: IntentCategory              # 粗分类
    key_entities: list[str] = field(default_factory=list)    # 关键实体
    constraints: list[str] = field(default_factory=list)     # 约束
    confidence: float = 0.0               # 0-1
    raw_query: str = ""                   # 原始 query

    def to_dict(self) -> dict[str, Any]:
        return {
            "surface": self.surface,
            "deep": self.deep,
            "category": self.category.value,
            "key_entities": list(self.key_entities),
            "constraints": list(self.constraints),
            "confidence": self.confidence,
            "raw_query": self.raw_query,
        }


@dataclass
class Step:
    """任务的一个执行步骤."""

    id: StepId = field(default_factory=lambda: StepId(_new_id()))
    name: str = ""
    workflow: Optional[str] = None        # workflow name
    params: dict[str, Any] = field(default_factory=dict)
    depends_on: list[StepId] = field(default_factory=list)
    state: StepState = StepState.PENDING
    result: Optional[Any] = None
    error: Optional[str] = None
    attempts: int = 0
    max_attempts: int = 3
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    stealth_level: StealthLevel = StealthLevel.BASIC

    def is_done(self) -> bool:
        """步骤是否结束 (成功 / 失败 / 跳过)."""
        return self.state in (StepState.COMPLETED, StepState.FAILED, StepState.SKIPPED)

    def is_success(self) -> bool:
        return self.state == StepState.COMPLETED


@dataclass
class Task:
    """一个用户提交的任务 (可能是 50 步深挖)."""

    id: TaskId = field(default_factory=lambda: TaskId(_new_id()))
    query: str = ""                       # 原始 query
    intent: Optional[Intent] = None       # 解析后的意图
    state: TaskState = TaskState.PENDING
    steps: list[Step] = field(default_factory=list)
    result: Optional[Any] = None          # 最终结果
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    persona: PersonaName = PersonaName.EFFICIENT_ASSISTANT
    progress_pct: float = 0.0             # 0-100
    output_dir: Optional[Path] = None

    def add_step(self, step: Step) -> None:
        self.steps.append(step)

    def completed_steps(self) -> list[Step]:
        return [s for s in self.steps if s.is_success()]

    def failed_steps(self) -> list[Step]:
        return [s for s in self.steps if s.state == StepState.FAILED]

    def update_progress(self) -> None:
        """根据 step 状态更新进度."""
        if not self.steps:
            return
        done = sum(1 for s in self.steps if s.is_done())
        self.progress_pct = (done / len(self.steps)) * 100.0


@dataclass
class LogEntry:
    """结构化日志条目."""

    timestamp: datetime = field(default_factory=datetime.now)
    level: LogLevel = LogLevel.INFO
    task_id: Optional[TaskId] = None
    step_id: Optional[StepId] = None
    message: str = ""
    context: dict[str, Any] = field(default_factory=dict)
    duration_ms: Optional[float] = None

    def to_json(self) -> str:
        import json
        return json.dumps(
            {
                "ts": self.timestamp.isoformat(),
                "level": self.level.value,
                "task_id": self.task_id,
                "step_id": self.step_id,
                "message": self.message,
                "context": self.context,
                "duration_ms": self.duration_ms,
            },
            ensure_ascii=False,
        )


__all__ = [
    # 类型别名
    "TaskId", "StepId", "OperatorId", "WorkflowId", "SkeletonId",
    # 枚举
    "TaskState", "StepState", "LogLevel", "StealthLevel", "PersonaName", "IntentCategory",
    # 数据类
    "Location", "TimeRange", "Intent", "Step", "Task", "LogEntry",
]
