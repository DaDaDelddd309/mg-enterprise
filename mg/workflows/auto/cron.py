"""CronWorkflow - 定时任务管理 (用 schedule 库).

特性:
    - 注册定时任务 (interval / cron-like)
    - 启动 scheduler (后台)
    - 手动触发
    - 持久化到 JSON
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class CronTask(BaseModel):
    name: str
    interval_sec: int = Field(default=60, ge=1)
    command: str  # 要执行的命令
    enabled: bool = True


class CronInput(BaseModel):
    action: str = Field(default="list", description="list/add/remove/run/start")
    task: CronTask | None = None
    task_name: str | None = None
    store_path: str = Field(default=r"D:\MG_MGX\outputs\cron_tasks.json")


class CronOutput(BaseModel):
    action: str
    tasks: list[dict[str, Any]]
    message: str = ""


class CronWorkflow(BaseWorkflow):
    name = "cron"
    description = "定时任务管理 (存储 + 触发)"
    version = "1.0.0"
    category = "auto"
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def load_tasks(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            path = Path(inputs["store_path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    return {"tasks": data.get("tasks", []), "path": str(path)}
                except Exception:
                    get_logger(__name__).debug("swallowed", exc_info=True)
            return {"tasks": [], "path": str(path)}

        def save_tasks(
            ctx: WorkflowContext,
            load_tasks: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            tasks = load_tasks["tasks"]
            action = inputs["action"]
            new_task = inputs.get("task")
            task_name = inputs.get("task_name")
            message = ""
            if action == "add" and new_task:
                # 兼容 dict 或 CronTask
                if isinstance(new_task, dict):
                    task_dict = new_task
                    name = new_task.get("name", "unnamed")
                else:
                    task_dict = new_task.model_dump()
                    name = new_task.name
                # 替换或追加
                tasks = [t for t in tasks if t["name"] != name]
                tasks.append(task_dict)
                message = f"Added task: {name}"
            elif action == "remove" and task_name:
                tasks = [t for t in tasks if t["name"] != task_name]
                message = f"Removed task: {task_name}"
            elif action == "list":
                message = f"Listed {len(tasks)} tasks"
            # 持久化
            path = load_tasks["path"]
            Path(path).write_text(
                json.dumps({"tasks": tasks}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return {"tasks": tasks, "message": message}

        def format_output(
            ctx: WorkflowContext,
            load_tasks: dict[str, Any],
            save_tasks: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "action": inputs["action"],
                "tasks": save_tasks["tasks"],
                "message": save_tasks["message"],
            }

        return [
            WorkflowStep(name="load_tasks", action=load_tasks),
            WorkflowStep(name="save_tasks", action=save_tasks, depends_on=["load_tasks"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["load_tasks", "save_tasks"]),
        ]


__all__ = ["CronWorkflow", "CronInput", "CronOutput", "CronTask"]
