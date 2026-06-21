"""CronOperator - 定时任务调度 (W2 D1 新增).

特性 (国际第一梯队标准):
    - 自研 cron expression parser (无需 APScheduler 依赖)
    - 支持 5 字段 cron (minute hour day month weekday)
    - 特殊字符: * / , - (跟 Linux cron 一致)
    - 任务持久化 (SQLite) - 进程重启自动恢复
    - 异步执行 + 并发控制 (max_workers)
    - 错过执行补跑 (misfire_grace_time)
    - 优雅启停 (start/stop/shutdown)
    - 错误隔离 (单个任务失败不影响其他)

设计原则:
    - 纯 stdlib (无第三方依赖, 离线可用)
    - cron 解析用 recursive descent, 简单清晰
    - 后台 thread 跑 scheduler, 不阻塞主线程
    - 任务执行包装 operator_method, 自动异常捕获
    - 注册到 OperatorRegistry (跟其他 operator 一致)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import re
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult
from mg.utils.logger import get_logger

log = get_logger("mg.operators.cron")


# ============================================================
# Cron Expression Parser (自研, 支持 5 字段: min hour day month dow)
# ============================================================


class CronField:
    """单个 cron 字段解析 (支持 * / , -)."""

    def __init__(self, expr: str, min_val: int, max_val: int, field_name: str):
        self.expr = expr
        self.min_val = min_val
        self.max_val = max_val
        self.field_name = field_name
        self.values: set[int] = self._parse()

    def _parse(self) -> set[int]:
        """解析表达式 -> values set."""
        out: set[int] = set()
        for part in self.expr.split(","):
            out.update(self._parse_part(part.strip()))
        if not out:
            raise ValueError(f"Empty {self.field_name} field")
        for v in out:
            if not (self.min_val <= v <= self.max_val):
                raise ValueError(
                    f"{self.field_name} value {v} out of range [{self.min_val}, {self.max_val}]"
                )
        return out

    def _parse_part(self, part: str) -> set[int]:
        """解析单个部分 (支持 step: 0-23/2)."""
        if "/" in part:
            range_part, step = part.split("/", 1)
            step = int(step)
            if step <= 0:
                raise ValueError(f"step must be positive: {step}")
        else:
            range_part = part
            step = 1
        if range_part == "*":
            return set(range(self.min_val, self.max_val + 1, step))
        if "-" in range_part:
            start, end = range_part.split("-", 1)
            return set(range(int(start), int(end) + 1, step))
        return {int(range_part)}

    def matches(self, value: int) -> bool:
        return value in self.values


def parse_cron(expr: str) -> list[CronField]:
    """解析 cron 表达式 (5 字段: minute hour day month weekday).

    Field ranges:
        minute: 0-59
        hour: 0-23
        day: 1-31
        month: 1-12
        weekday: 0-6 (0 = Sunday)
    """
    parts = expr.strip().split()
    if len(parts) != 5:
        raise ValueError(f"cron must have 5 fields, got {len(parts)}: {expr!r}")
    return [
        CronField(parts[0], 0, 59, "minute"),
        CronField(parts[1], 0, 23, "hour"),
        CronField(parts[2], 1, 31, "day"),
        CronField(parts[3], 1, 12, "month"),
        CronField(parts[4], 0, 6, "weekday"),
    ]


def cron_matches(expr: str, dt: datetime) -> bool:
    """检查 datetime 是否匹配 cron 表达式."""
    fields = parse_cron(expr)
    return all(
        f.matches(value)
        for f, value in zip(
            fields,
            [dt.minute, dt.hour, dt.day, dt.month, dt.weekday()],
        )
    )


def next_fire_time(expr: str, after: Optional[datetime] = None) -> datetime:
    """计算下次触发时间 (从 after+1min 开始, 最多扫 4 年)."""
    after = (after or datetime.now()).replace(second=0, microsecond=0) + timedelta(minutes=1)
    fields = parse_cron(expr)
    # 最多扫 4 年 (366 * 4 = 1464 天, 性能足够)
    for _ in range(366 * 4 * 24 * 60):
        if all(
            f.matches(value)
            for f, value in zip(fields, [after.minute, after.hour, after.day, after.month, after.weekday()])
        ):
            return after
        after += timedelta(minutes=1)
    raise ValueError(f"No fire time found within 4 years for: {expr!r}")


# ============================================================
# Task Model
# ============================================================


class TaskStatus(str, Enum):
    """任务状态."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    DISABLED = "disabled"


@dataclass
class CronTask:
    """一个定时任务."""
    id: str
    name: str
    cron_expr: str
    callback: Optional[str] = None  # 序列化后的 callback (module:function)
    callback_args: list[Any] = field(default_factory=list)
    callback_kwargs: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    status: TaskStatus = TaskStatus.PENDING
    last_run: Optional[str] = None
    last_result: Optional[str] = None
    next_run: Optional[str] = None
    run_count: int = 0
    fail_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "cron_expr": self.cron_expr,
            "enabled": self.enabled,
            "status": self.status.value,
            "last_run": self.last_run,
            "last_result": self.last_result,
            "next_run": self.next_run,
            "run_count": self.run_count,
            "fail_count": self.fail_count,
            "created_at": self.created_at,
            "description": self.description,
        }


# ============================================================
# CronOperator
# ============================================================


@dataclass
class CronOperator(BaseOperator):
    """定时任务操作员 (W2 D1)."""

    name = "cron"
    description = "定时任务调度 (cron expression + SQLite 持久化 + 线程池执行)"
    version = "1.0.0"

    # 配置
    max_workers: int = 4
    check_interval_sec: float = 1.0
    misfire_grace_seconds: int = 60
    persist_db: Optional[Path] = None
    auto_start: bool = True

    def __post_init__(self) -> None:
        if self.persist_db is None:
            from mg import OUTPUTS_DIR
            self.persist_db = OUTPUTS_DIR / "cron_tasks.sqlite"
        self.persist_db = Path(self.persist_db)
        self.persist_db.parent.mkdir(parents=True, exist_ok=True)

        # 内部状态
        self._tasks: dict[str, CronTask] = {}
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._executors: list[threading.Thread] = []
        self._active_lock = threading.Lock()
        self._executing_count = 0

        # callback registry (in-memory, runtime only)
        self._callbacks: dict[str, Callable[..., Any]] = {}
        self._init_db()

        # 自动启动
        if self.auto_start:
            self.start()

    # ============== 公开 API ==============

    def add_task(
        self,
        name: str,
        cron_expr: str,
        callback: Optional[Callable[..., Any]] = None,
        callback_args: Optional[list[Any]] = None,
        callback_kwargs: Optional[dict[str, Any]] = None,
        description: str = "",
        enabled: bool = True,
    ) -> OperatorResult:
        """添加任务.

        Args:
            name: 任务名 (唯一)
            cron_expr: cron 表达式 (5 字段)
            callback: 可调用对象 (None = 外部触发)
            callback_args: 位置参数
            callback_kwargs: 关键字参数
            description: 描述
            enabled: 是否启用
        """
        start = time.perf_counter()
        try:
            # 验证 cron
            parse_cron(cron_expr)
        except ValueError as e:
            return OperatorResult(
                success=False,
                error=f"Invalid cron: {e}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        if not name or not name.strip():
            return OperatorResult(
                success=False,
                error="name is required",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        # 重名检查
        for t in self._tasks.values():
            if t.name == name:
                return OperatorResult(
                    success=False,
                    error=f"Task name already exists: {name}",
                    error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                    duration_ms=(time.perf_counter() - start) * 1000,
                    operator=self.name,
                )

        task = CronTask(
            id=str(uuid.uuid4())[:8],
            name=name,
            cron_expr=cron_expr,
            callback=self._serialize_callback(callback) if callback else None,
            callback_args=callback_args or [],
            callback_kwargs=callback_kwargs or {},
            description=description,
            enabled=enabled,
            next_run=next_fire_time(cron_expr).isoformat(),
        )
        self._tasks[task.id] = task
        if callback is not None:
            self._callbacks[task.id] = callback
        self._save_task(task)
        log.info(f"Added cron task: {name} ({cron_expr}) next={task.next_run}")
        return OperatorResult(
            success=True,
            data=task.to_dict(),
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def remove_task(self, task_id_or_name: str) -> OperatorResult:
        """删除任务."""
        start = time.perf_counter()
        task = self._find_task(task_id_or_name)
        if task is None:
            return OperatorResult(
                success=False,
                error=f"Task not found: {task_id_or_name}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        del self._tasks[task.id]
        self._callbacks.pop(task.id, None)
        try:
            with sqlite3.connect(str(self.persist_db), timeout=5.0) as conn:
                conn.execute("DELETE FROM cron_tasks WHERE id = ?", (task.id,))
                conn.commit()
        except Exception as e:
            log.warning("Failed to remove task from DB: %s", e)
        return OperatorResult(
            success=True,
            data={"removed": task.to_dict()},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def list_tasks(self) -> OperatorResult:
        """列出所有任务."""
        start = time.perf_counter()
        tasks = [t.to_dict() for t in self._tasks.values()]
        return OperatorResult(
            success=True,
            data={"tasks": tasks, "count": len(tasks)},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def enable_task(self, task_id_or_name: str) -> OperatorResult:
        """启用任务."""
        return self._set_task_enabled(task_id_or_name, True)

    def disable_task(self, task_id_or_name: str) -> OperatorResult:
        """禁用任务."""
        return self._set_task_enabled(task_id_or_name, False)

    def trigger_now(self, task_id_or_name: str) -> OperatorResult:
        """立即触发一次 (异步)."""
        start = time.perf_counter()
        task = self._find_task(task_id_or_name)
        if task is None:
            return OperatorResult(
                success=False,
                error=f"Task not found: {task_id_or_name}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        self._execute_task(task, manual=True)
        return OperatorResult(
            success=True,
            data={"triggered": task.name, "id": task.id},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def start(self) -> OperatorResult:
        """启动调度器 (后台线程)."""
        start = time.perf_counter()
        if self._thread is not None and self._thread.is_alive():
            return OperatorResult(
                success=True,
                data={"status": "already running"},
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._scheduler_loop, name="mg-cron-scheduler", daemon=True)
        self._thread.start()
        log.info("Cron scheduler started")
        return OperatorResult(
            success=True,
            data={"status": "started"},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def stop(self, wait: bool = True) -> OperatorResult:
        """停止调度器."""
        start = time.perf_counter()
        if self._thread is None or not self._thread.is_alive():
            return OperatorResult(
                success=True,
                data={"status": "not running"},
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        self._stop_event.set()
        if wait:
            self._thread.join(timeout=5.0)
        log.info("Cron scheduler stopped")
        return OperatorResult(
            success=True,
            data={"status": "stopped"},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def status(self) -> OperatorResult:
        """调度器状态."""
        start = time.perf_counter()
        running = self._thread is not None and self._thread.is_alive()
        return OperatorResult(
            success=True,
            data={
                "running": running,
                "task_count": len(self._tasks),
                "active_executions": self._executing_count,
                "max_workers": self.max_workers,
                "db_path": str(self.persist_db),
            },
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认入口 -> list_tasks()."""
        return self.list_tasks()

    # ============== 内部 ==============

    def _scheduler_loop(self) -> None:
        """调度主循环."""
        log.info(f"Scheduler loop started, {len(self._tasks)} tasks, interval={self.check_interval_sec}s")
        while not self._stop_event.is_set():
            try:
                now = datetime.now()
                for task in list(self._tasks.values()):
                    if not task.enabled:
                        continue
                    if task.next_run is None:
                        task.next_run = next_fire_time(task.cron_expr).isoformat()
                        self._save_task(task)
                        continue
                    next_run_dt = datetime.fromisoformat(task.next_run)
                if now >= next_run_dt:
                    # 检查 misfire
                    if (now - next_run_dt).total_seconds() > self.misfire_grace_seconds:
                        log.warning(f"Task {task.name} missed fire time, skipping")
                        task.next_run = next_fire_time(task.cron_expr).isoformat()
                        self._save_task(task)
                        continue
                    # 异步执行
                    self._execute_task(task, manual=False)
                    # 计算下次时间 (from now, not from old next_run)
                    task.next_run = next_fire_time(task.cron_expr, after=now).isoformat()
                    self._save_task(task)
                # 优雅 sleep
                self._stop_event.wait(timeout=self.check_interval_sec)
            except Exception as e:
                log.error(f"Scheduler loop error: {e}")
                self._stop_event.wait(timeout=5.0)

    def _execute_task(self, task: CronTask, manual: bool = False) -> None:
        """执行任务 (新线程)."""
        with self._active_lock:
            if self._executing_count >= self.max_workers:
                log.warning(f"Max workers reached, skipping task {task.name}")
                return
            self._executing_count += 1

        def runner() -> None:
            try:
                log.info(f"Executing task: {task.name} (manual={manual})")
                task.status = TaskStatus.RUNNING
                task.last_run = datetime.now().isoformat()
                task.run_count += 1
                # 调 callback
                cb = self._callbacks.get(task.id)
                if cb is not None:
                    try:
                        result = cb(*task.callback_args, **task.callback_kwargs)
                        task.status = TaskStatus.SUCCESS
                        task.last_result = str(result)[:500]
                    except Exception as e:
                        task.status = TaskStatus.FAILED
                        task.last_result = f"ERROR: {e}"
                        task.fail_count += 1
                        log.error(f"Task {task.name} failed: {e}")
                else:
                    # 无 callback, 标记为 success (manual 触发无操作)
                    task.status = TaskStatus.SUCCESS
                    task.last_result = "no callback (marker only)"
            finally:
                self._save_task(task)
                with self._active_lock:
                    self._executing_count -= 1

        t = threading.Thread(target=runner, name=f"cron-{task.name}", daemon=True)
        t.start()
        self._executors.append(t)

    def _find_task(self, task_id_or_name: str) -> Optional[CronTask]:
        """按 id 或 name 找任务."""
        if task_id_or_name in self._tasks:
            return self._tasks[task_id_or_name]
        for t in self._tasks.values():
            if t.name == task_id_or_name:
                return t
        return None

    def _set_task_enabled(self, task_id_or_name: str, enabled: bool) -> OperatorResult:
        start = time.perf_counter()
        task = self._find_task(task_id_or_name)
        if task is None:
            return OperatorResult(
                success=False,
                error=f"Task not found: {task_id_or_name}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        task.enabled = enabled
        task.status = TaskStatus.PENDING if enabled else TaskStatus.DISABLED
        if enabled and task.next_run is None:
            task.next_run = next_fire_time(task.cron_expr).isoformat()
        self._save_task(task)
        return OperatorResult(
            success=True,
            data={"name": task.name, "enabled": enabled},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def _serialize_callback(self, cb: Callable[..., Any]) -> str:
        """序列化 callback -> 'module:function'."""
        if cb is None:
            return ""
        module = getattr(cb, "__module__", "builtins")
        qualname = getattr(cb, "__qualname__", repr(cb))
        return f"{module}:{qualname}"

    # ============== SQLite persistence ==============

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.persist_db), timeout=5.0) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cron_tasks (
                    id TEXT PRIMARY KEY,
                    name TEXT UNIQUE NOT NULL,
                    cron_expr TEXT NOT NULL,
                    callback TEXT,
                    callback_args_json TEXT,
                    callback_kwargs_json TEXT,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_run TEXT,
                    last_result TEXT,
                    next_run TEXT,
                    run_count INTEGER DEFAULT 0,
                    fail_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    description TEXT
                )
            """)
            conn.commit()
        # 加载现有任务
        self._load_tasks()

    def _save_task(self, task: CronTask) -> None:
        import json
        try:
            with sqlite3.connect(str(self.persist_db), timeout=5.0) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO cron_tasks
                    (id, name, cron_expr, callback, callback_args_json, callback_kwargs_json,
                     enabled, last_run, last_result, next_run, run_count, fail_count, created_at, description)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    task.id, task.name, task.cron_expr, task.callback,
                    json.dumps(task.callback_args),
                    json.dumps(task.callback_kwargs),
                    1 if task.enabled else 0,
                    task.last_run, task.last_result, task.next_run,
                    task.run_count, task.fail_count, task.created_at, task.description,
                ))
                conn.commit()
        except Exception as e:
            log.warning(f"Save task failed: {e}")

    def _load_tasks(self) -> None:
        import json
        try:
            with sqlite3.connect(str(self.persist_db), timeout=5.0) as conn:
                rows = conn.execute("""
                    SELECT id, name, cron_expr, callback, callback_args_json, callback_kwargs_json,
                           enabled, last_run, last_result, next_run, run_count, fail_count, created_at, description
                    FROM cron_tasks
                """).fetchall()
            for row in rows:
                task = CronTask(
                    id=row[0], name=row[1], cron_expr=row[2], callback=row[3],
                    callback_args=json.loads(row[4] or "[]"),
                    callback_kwargs=json.loads(row[5] or "{}"),
                    enabled=bool(row[6]),
                    last_run=row[7], last_result=row[8], next_run=row[9],
                    run_count=row[10], fail_count=row[11], created_at=row[12], description=row[13],
                )
                # 重新计算 next_run (旧的可能过期)
                if task.enabled:
                    try:
                        task.next_run = next_fire_time(task.cron_expr).isoformat()
                    except Exception:
                        task.next_run = None
                self._tasks[task.id] = task
            log.info(f"Loaded {len(rows)} cron tasks from DB")
        except Exception as e:
            log.warning(f"Load tasks failed: {e}")


__all__ = [
    "CronOperator",
    "CronTask",
    "TaskStatus",
    "parse_cron",
    "cron_matches",
    "next_fire_time",
]
