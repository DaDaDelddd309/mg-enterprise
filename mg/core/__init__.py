"""MG core module - 核心 (类型/错误/重试/结果)."""

# noqa: A-G01 (god module by design)


from mg.core.types import (
    Intent, IntentCategory, Location, LogEntry, LogLevel,
    PersonaName, Step, StepId, StepState, Task, TaskId, TaskState,
    TimeRange, StealthLevel,
)
from mg.core.errors import (
    ConfigError, DetectiveError, ErrorCode, LLMError, MGError,
    OperatorError, SecurityError, SkeletonError, TaskError, WorkflowError,
)

__all__ = [
    # types
    "Intent", "IntentCategory", "Location", "LogEntry", "LogLevel",
    "PersonaName", "Step", "StepId", "StepState", "Task", "TaskId", "TaskState",
    "TimeRange", "StealthLevel",
    # errors
    "ConfigError", "DetectiveError", "ErrorCode", "LLMError", "MGError",
    "OperatorError", "SecurityError", "SkeletonError", "TaskError", "WorkflowError",
]
