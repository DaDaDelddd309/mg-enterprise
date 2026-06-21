"""MG Secretary Layer - 异步秘书调度中枢.

设计:
    - Task: 任务数据类 (input/output/state/steps)
    - TaskState: 状态机
    - TaskManager: 后台执行 (ThreadPoolExecutor)
    - 持久化: JSON Lines
    - 拆分: 复杂 query -> 多步 task
"""

# noqa: A-G01 (god module by design)


from mg.secretary.task import (
    Task, TaskState, TaskStep, TaskStatus, StepStatus,
)
from mg.secretary.task_manager import TaskManager
from mg.secretary.executor import TaskExecutor
from mg.secretary.intent_parser import IntentParser, ParsedIntent
from mg.secretary.progress import ProgressChannel, ProgressEvent, ChannelType, get_channel
from mg.secretary.vertical_miner import VerticalMiner

__all__ = [
    "Task",
    "TaskState",
    "TaskStep",
    "TaskStatus",
    "StepStatus",
    "TaskManager",
    "TaskExecutor",
    "IntentParser",
    "ParsedIntent",
    "ProgressChannel",
    "ProgressEvent",
    "ChannelType",
    "get_channel",
    "VerticalMiner",
]
