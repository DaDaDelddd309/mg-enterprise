"""ProgressChannel - 任务进度通知 (SSE / WebSocket / 回调).

特性:
    - 任务进度广播
    - 订阅者模式
    - 多 channel (console/websocket/file)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


class ChannelType(str, Enum):
    """Channel 类型."""
    CONSOLE = "console"
    WEBSOCKET = "websocket"
    FILE = "file"
    CALLBACK = "callback"


@dataclass
class ProgressEvent:
    """进度事件."""
    task_id: str
    event_type: str  # start/step/progress/complete/error
    step_name: str = ""
    progress: float = 0.0  # 0-1
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "event_type": self.event_type,
            "step_name": self.step_name,
            "progress": self.progress,
            "message": self.message,
            "data": self.data,
            "timestamp": self.timestamp,
        }


class ProgressChannel:
    """进度通道 (单例)."""

    _instance: Optional["ProgressChannel"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "ProgressChannel":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._subscribers: dict[ChannelType, list[Callable]] = defaultdict(list)
        self._history: list[ProgressEvent] = []
        self._initialized = True

    def subscribe(
        self,
        channel_type: ChannelType,
        handler: Callable[[ProgressEvent], None],
    ) -> None:
        """订阅."""
        self._subscribers[channel_type].append(handler)
        _log.debug(f"Subscribed to {channel_type}")

    def publish(self, event: ProgressEvent) -> None:
        """发布事件."""
        self._history.append(event)
        # 通知所有订阅者
        for handlers in self._subscribers.values():
            for h in handlers:
                try:
                    h(event)
                except Exception as e:
                    _log.warning(f"Subscriber error: {e}")

    def emit(
        self,
        task_id: str,
        event_type: str,
        **kwargs: Any,
    ) -> None:
        """便捷发布."""
        event = ProgressEvent(task_id=task_id, event_type=event_type, **kwargs)
        self.publish(event)

    def history(self, task_id: Optional[str] = None, limit: int = 100) -> list[ProgressEvent]:
        """历史."""
        if task_id:
            events = [e for e in self._history if e.task_id == task_id]
        else:
            events = list(self._history)
        return events[-limit:]

    def clear(self) -> None:
        self._history.clear()


# 便捷全局函数
def get_channel() -> ProgressChannel:
    return ProgressChannel()


__all__ = [
    "ProgressChannel",
    "ProgressEvent",
    "ChannelType",
    "get_channel",
]
