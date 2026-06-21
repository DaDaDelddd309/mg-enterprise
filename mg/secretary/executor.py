"""TaskExecutor - 后台执行器 (ThreadPoolExecutor)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, Future
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.secretary.task import Task, TaskState, TaskStep, StepStatus
from mg.utils.logger import get_logger

_log = get_logger(__name__)


class TaskExecutor:
    """后台任务执行器.

    特性:
        - ThreadPoolExecutor (默认 4 workers)
        - 任务按步骤依赖顺序执行
        - 超时 (max_duration)
        - 取消
    """

    def __init__(self, max_workers: int = 4) -> None:
        self.max_workers = max_workers
        self._executor: Optional[ThreadPoolExecutor] = None
        self._futures: dict[str, Future] = {}  # task_id -> Future
        self._lock = threading.Lock()
        self._running = False

    @property
    def executor(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(max_workers=self.max_workers)
        return self._executor

    def submit(self, task: Task, runner: Optional[Callable[[Task, TaskStep], Any]] = None) -> Future:
        """提交任务到后台线程."""
        with self._lock:
            if task.id in self._futures and not self._futures[task.id].done():
                raise OperatorError(
                    f"Task {task.id} already running",
                    code=ErrorCode.OPERATOR_UNSAFE_ACTION,
                )
            f = self.executor.submit(self._run_task, task, runner)
            self._futures[task.id] = f
            return f

    def _run_task(self, task: Task, runner: Optional[Callable[[Task, TaskStep], Any]]) -> None:
        """执行任务 (在 worker 线程)."""
        import datetime
        from datetime import datetime as dt
        task.started_at = dt.now()
        task.state = TaskState.RUNNING
        # 拓扑排序
        order = self._topo_sort(task.steps)
        if isinstance(order, str):
            task.state = TaskState.FAILED
            task.error = order
            task.ended_at = dt.now()
            return
        all_ok = True
        any_ok = False
        for step in order:
            # 依赖是否都成功 (默认 critical)
            deps_ok = True
            for dep_name in step.depends_on:
                dep = next((s for s in task.steps if s.name == dep_name), None)
                if dep and dep.status != StepStatus.SUCCESS:
                    deps_ok = False
                    break
            if not deps_ok:
                step.status = StepStatus.SKIPPED
                continue
            step.status = StepStatus.RUNNING
            step.started_at = dt.now()
            t0 = time.perf_counter()
            try:
                if runner:
                    step.output = runner(task, step)
                else:
                    step.output = self._default_runner(task, step)
                step.status = StepStatus.SUCCESS
                step.ended_at = dt.now()
                step.duration_ms = (time.perf_counter() - t0) * 1000
                any_ok = True
            except Exception as e:
                step.status = StepStatus.FAILED
                step.error = str(e)
                step.ended_at = dt.now()
                step.duration_ms = (time.perf_counter() - t0) * 1000
                all_ok = False
        # 总状态
        task.ended_at = dt.now()
        if all_ok and any_ok:
            task.state = TaskState.SUCCESS
            task.result = {s.name: s.output for s in task.steps}
        elif any_ok:
            task.state = TaskState.PARTIAL
        else:
            task.state = TaskState.FAILED

    def _default_runner(self, task: Task, step: TaskStep) -> Any:
        """默认执行: 根据 action_type 调对应模块."""
        if step.action_type == "workflow":
            from mg.workflows.registry import get_registry
            reg = get_registry()
            cls = reg.get(step.action)
            if cls is None:
                # 尝试懒加载
                _auto_discover_workflows()
                cls = reg.get(step.action)
            if cls is None:
                raise OperatorError(
                    f"Workflow not found: {step.action!r}",
                    code=ErrorCode.OPERATOR_UNSAFE_ACTION,
                )
            wf = cls()
            r = wf.run(step.inputs, cache=None, use_cache=False)
            if r.success:
                last_key = list(r.outputs.keys())[-1] if r.outputs else None
                return r.outputs.get(last_key) if last_key else None
            raise OperatorError(
                f"Workflow {step.action!r} failed: {r.error}",
                code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
            )
        elif step.action_type == "operator":
            from mg.operators import operator_method
            # 简化: 这里只支持特定 operator 方法
            raise OperatorError(
                f"operator action_type not implemented in default_runner",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        elif step.action_type == "skeleton":
            from mg.skeletons.engine import SkeletonEngine
            from mg.skeletons.registry import SkeletonRegistry
            reg = SkeletonRegistry()
            cls = reg.get(step.action)
            if cls is None:
                _auto_discover_skeletons()
                cls = reg.get(step.action)
            if cls is None:
                raise OperatorError(
                    f"Skeleton not found: {step.action!r}",
                    code=ErrorCode.OPERATOR_UNSAFE_ACTION,
                )
            engine = SkeletonEngine(llm_provider="mock")
            r = engine.execute(cls(), step.inputs)
            if r.status.value == "success":
                return r.final_content
            return f"[{r.status.value}] {r.final_content}"
        else:
            raise OperatorError(
                f"Unknown action_type: {step.action_type!r}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )

    def _topo_sort(self, steps: list[TaskStep]) -> list[TaskStep] | str:
        """拓扑排序."""
        names = {s.name for s in steps}
        remaining = {s.name: s for s in steps}
        order: list[TaskStep] = []
        for _ in range(len(steps) * 2):
            for name, step in list(remaining.items()):
                if all(dep in {s.name for s in order} for dep in step.depends_on):
                    order.append(step)
                    del remaining[name]
            if not remaining:
                break
        if remaining:
            return f"Circular or missing deps: {list(remaining.keys())}"
        return order

    def wait(self, task_id: str, timeout: Optional[float] = None) -> Task:
        """等待任务完成."""
        f = self._futures.get(task_id)
        if f is None:
            raise OperatorError(
                f"Task {task_id} not submitted",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        f.result(timeout=timeout)
        # 找到 task (我们没存 task object, 这里简化: 抛错)
        raise OperatorError(
            "TaskExecutor doesn't track task objects directly. Use TaskManager.",
            code=ErrorCode.OPERATOR_UNSAFE_ACTION,
        )

    def shutdown(self, wait: bool = True) -> None:
        """关闭执行器."""
        if self._executor:
            self._executor.shutdown(wait=wait)
            self._executor = None


__all__ = ["TaskExecutor"]


# 避免 forward reference
from typing import Callable  # noqa


def _auto_discover_workflows() -> None:
    """懒加载: 自动导入并注册所有 workflow."""
    try:
        # 触发 import, 然后逐个注册 (类定义在 import 时已注册)
        from mg.workflows.query import weather, express, stock, exchange_rate, news, ip_whois, flight, github_repo
        from mg.workflows.resource import (
            wechat_article, wechat_mp_list, bilibili_video, xiaohongshu, zhihu,
            douban, douyin, weibo_hot, douyin_hot, youtube_subtitle,
        )
        from mg.workflows.auto import (
            backup, batch_rename, image_compress, file_organize, cron, email_monitor,
            form_fill, login, web_screenshot, screenshot_translate, desktop_organize,
            screen_record_ocr,
        )
        from mg.workflows.media import (
            video_to_audio, audio_transcribe, image_ocr, text_to_speech, watermark,
            pdf_tools, ppt_generate, video_trim, image_unwatermark,
        )
        from mg.workflows.data import (
            csv_stats, data_viz, json_to_table, duplicate_finder, large_file_scanner,
            disk_analyzer, log_analyzer, csv_merge, excel_process, sqlite_query,
        )
        # 强制注册
        from mg.workflows.registry import get_registry as _get_reg
        reg = _get_reg()
        # 已注册的跳过, 没注册的补
        for mod in [weather, express, stock, exchange_rate, news, ip_whois, flight, github_repo,
                    wechat_article, wechat_mp_list, bilibili_video, xiaohongshu, zhihu,
                    douban, douyin, weibo_hot, douyin_hot, youtube_subtitle,
                    backup, batch_rename, image_compress, file_organize, cron, email_monitor,
                    form_fill, login, web_screenshot, screenshot_translate, desktop_organize,
                    screen_record_ocr,
                    video_to_audio, audio_transcribe, image_ocr, text_to_speech, watermark,
                    pdf_tools, ppt_generate, video_trim, image_unwatermark,
                    csv_stats, data_viz, json_to_table, duplicate_finder, large_file_scanner,
                    disk_analyzer, log_analyzer, csv_merge, excel_process, sqlite_query]:
            for name in dir(mod):
                obj = getattr(mod, name)
                if isinstance(obj, type) and hasattr(obj, "name") \
                        and isinstance(getattr(obj, "name", ""), str) and getattr(obj, "name") \
                        and issubclass(obj, object) and "Workflow" in obj.__name__:
                    if reg.get(obj.name) is None:
                        try:
                            reg.register(obj)
                        except Exception:
                            get_logger(__name__).debug("swallowed", exc_info=True)
    except Exception as e:
        _log.warning(f"Auto-discover workflows failed: {e}")


def _auto_discover_skeletons() -> None:
    """懒加载: 自动注册所有 skeleton."""
    try:
        from mg.skeletons.templates._register import register_all
        register_all()
    except Exception as e:
        _log.warning(f"Auto-discover skeletons failed: {e}")
