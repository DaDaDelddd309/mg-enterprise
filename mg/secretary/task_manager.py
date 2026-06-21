"""TaskManager - 任务管理器 (Secretary 调度中枢).

职责:
    - 创建/调度/取消任务
    - 监控进度
    - 持久化 (JSON Lines)
    - 历史查询
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.secretary.task import Task, TaskState, TaskStep, StepStatus
from mg.secretary.executor import TaskExecutor
from mg.utils.logger import get_logger

_log = get_logger(__name__)


class TaskManager:
    """任务管理器."""

    def __init__(
        self,
        store_path: Optional[str | Path] = None,
        max_workers: int = 4,
    ) -> None:
        self.store_path = Path(store_path) if store_path else Path("outputs/tasks.jsonl")
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.executor = TaskExecutor(max_workers=max_workers)
        self._tasks: dict[str, Task] = {}
        self._lock = threading.Lock()
        # 加载历史
        self._load()

    def create_task(
        self,
        name: str,
        intent: str,
        steps: list[TaskStep],
        priority: int = 3,
        max_duration: Optional[float] = None,
    ) -> Task:
        """创建任务."""
        task = Task(
            id=str(uuid.uuid4())[:8],
            name=name,
            intent=intent,
            steps=steps,
            priority=priority,
            max_duration=max_duration,
        )
        with self._lock:
            self._tasks[task.id] = task
        _log.info(f"Task created: {task.id} ({name})")
        return task

    def submit(self, task: Task) -> Any:
        """提交任务到后台. 阻塞等待完成 (简易)."""
        f = self.executor.submit(task)
        try:
            f.result(timeout=task.max_duration)
        except Exception as e:
            _log.warning(f"Task {task.id} execution error: {e}")
        self._save_task(task)
        return task

    def submit_async(self, task: Task) -> Any:
        """提交任务, 立即返回 Future."""
        f = self.executor.submit(task)
        # 用 callback 保存结果
        f.add_done_callback(lambda _: self._save_task(task))
        return f

    def cancel(self, task_id: str) -> bool:
        """取消任务."""
        task = self._tasks.get(task_id)
        if task is None or task.is_done:
            return False
        task.state = TaskState.CANCELLED
        return True

    def get(self, task_id: str) -> Optional[Task]:
        return self._tasks.get(task_id)

    def list_recent(self, limit: int = 20) -> list[Task]:
        """列出最近任务."""
        with self._lock:
            tasks = sorted(self._tasks.values(), key=lambda t: t.created_at, reverse=True)
        return tasks[:limit]

    def list_by_state(self, state: TaskState) -> list[Task]:
        with self._lock:
            return [t for t in self._tasks.values() if t.state == state]

    def stats(self) -> dict[str, int]:
        """统计."""
        from collections import Counter
        with self._lock:
            counts = Counter(t.state.value for t in self._tasks.values())
        return dict(counts)

    # ==========================================================
    # 持久化
    # ==========================================================

    def _save_task(self, task: Task) -> None:
        """追加保存到 JSONL."""
        try:
            with open(self.store_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(task.to_dict(), ensure_ascii=False) + "\n")
        except Exception as e:
            _log.warning(f"Save task failed: {e}")

    def _load(self) -> None:
        if not self.store_path.exists():
            return
        try:
            for line in self.store_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                data = json.loads(line)
                # 不完整恢复, 只统计
        except Exception as e:
            _log.warning(f"Load tasks failed: {e}")

    def shutdown(self) -> None:
        self.executor.shutdown()


__all__ = ["TaskManager"]
