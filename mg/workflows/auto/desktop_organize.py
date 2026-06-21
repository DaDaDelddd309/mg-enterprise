"""DesktopOrganizeWorkflow - 桌面整理 (按扩展名分类)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError
from mg.workflows.auto.file_organize import categorize_by_ext


class DesktopOrganizeInput(BaseModel):
    desktop: str = Field(default="", description="桌面目录 (空=自动获取)")
    days_threshold: int = Field(default=30, description="几天没访问的移到 _old")
    dry_run: bool = Field(default=False)


class DesktopOrganizeOutput(BaseModel):
    desktop: str
    moved_to_categories: int
    moved_to_old: int
    operations: list[dict[str, str]]


class DesktopOrganizeWorkflow(BaseWorkflow):
    name = "desktop_organize"
    description = "桌面整理 (按扩展名 + 长期未访问)"
    version = "1.0.0"
    category = "auto"
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def get_desktop(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if inputs.get("desktop"):
                d = Path(inputs["desktop"])
            else:
                # 自动获取 Windows 桌面
                d = Path.home() / "Desktop"
            if not d.exists():
                raise OperatorError(
                    f"Desktop not found: {d}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {"desktop": d}

        def scan(ctx: WorkflowContext, get_desktop: dict[str, Any], inputs: dict[str, Any]) -> dict[str, Any]:
            d = get_desktop["desktop"]
            files = [f for f in d.iterdir() if f.is_file()]
            return {"files": [str(f) for f in files]}

        def organize(
            ctx: WorkflowContext,
            scan: dict[str, Any],
            get_desktop: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            d = get_desktop["desktop"]
            threshold = inputs["days_threshold"]
            now = datetime.now().timestamp()
            threshold_sec = threshold * 86400
            to_cat = 0
            to_old = 0
            ops: list[dict[str, str]] = []
            for f_str in scan["files"]:
                f = Path(f_str)
                mtime = f.stat().st_mtime
                if (now - mtime) > threshold_sec:
                    # 长期未访问
                    target = d / "_old" / f.name
                    ops.append({"from": str(f), "to": str(target), "reason": "old"})
                    if not inputs["dry_run"]:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        try:
                            f.rename(target)
                            to_old += 1
                        except Exception:
                            get_logger(__name__).debug("swallowed", exc_info=True)
                else:
                    # 按扩展名
                    cat = categorize_by_ext(f.suffix)
                    target = d / cat / f.name
                    ops.append({"from": str(f), "to": str(target), "reason": cat})
                    if not inputs["dry_run"]:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        try:
                            if not target.exists():
                                f.rename(target)
                                to_cat += 1
                        except Exception:
                            get_logger(__name__).debug("swallowed", exc_info=True)
            return {"to_cat": to_cat, "to_old": to_old, "ops": ops}

        def format_output(
            ctx: WorkflowContext,
            organize: dict[str, Any],
            get_desktop: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "desktop": str(get_desktop["desktop"]),
                "moved_to_categories": organize["to_cat"],
                "moved_to_old": organize["to_old"],
                "operations": organize["ops"],
            }

        return [
            WorkflowStep(name="get_desktop", action=get_desktop),
            WorkflowStep(name="scan", action=scan, depends_on=["get_desktop"]),
            WorkflowStep(name="organize", action=organize, depends_on=["scan", "get_desktop"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["organize", "get_desktop"]),
        ]


__all__ = ["DesktopOrganizeWorkflow", "DesktopOrganizeInput", "DesktopOrganizeOutput"]
