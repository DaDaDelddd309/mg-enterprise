"""BatchRenameWorkflow - 批量重命名文件."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class BatchRenameInput(BaseModel):
    directory: str = Field(description="目标目录")
    pattern: str = Field(description="原始文件名匹配 (regex)")
    replacement: str = Field(description="替换字符串 (支持 {n} 序号, {ext} 后缀)")
    recursive: bool = Field(default=False)
    start_index: int = Field(default=1, description="起始序号")
    dry_run: bool = Field(default=False, description="只预览不真改")


class BatchRenameOutput(BaseModel):
    directory: str
    matched: int
    renamed: int
    operations: list[dict[str, str]]


class BatchRenameWorkflow(BaseWorkflow):
    name = "batch_rename"
    description = "批量重命名 (regex 替换 + 序号)"
    version = "1.0.0"
    category = "auto"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def scan_files(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            d = Path(inputs["directory"])
            if not d.exists() or not d.is_dir():
                raise OperatorError(
                    f"Directory not found: {d}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            pattern_re = re.compile(inputs["pattern"])
            files = []
            if inputs["recursive"]:
                candidates = [f for f in d.rglob("*") if f.is_file()]
            else:
                candidates = [f for f in d.iterdir() if f.is_file()]
            for f in candidates:
                if pattern_re.search(f.name):
                    files.append(f)
            return {"files": [str(f) for f in files], "pattern_re": inputs["pattern"]}

        def plan_renames(
            ctx: WorkflowContext,
            scan_files: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            files = [Path(f) for f in scan_files["files"]]
            pattern_re = re.compile(inputs["pattern"])
            operations: list[dict[str, str]] = []
            for i, f in enumerate(files):
                new_name = pattern_re.sub(inputs["replacement"], f.name)
                # 替换占位符
                new_name = new_name.format(
                    n=str(inputs["start_index"] + i).zfill(3),
                    ext=f.suffix.lstrip("."),
                )
                new_path = f.parent / new_name
                if new_path != f:
                    operations.append({
                        "from": str(f),
                        "to": str(new_path),
                    })
            return {"operations": operations}

        def execute_renames(
            ctx: WorkflowContext,
            plan_renames: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            ops = plan_renames["operations"]
            renamed = 0
            executed: list[dict[str, str]] = []
            for op in ops:
                src = Path(op["from"])
                dst = Path(op["to"])
                if not inputs["dry_run"]:
                    try:
                        src.rename(dst)
                        renamed += 1
                        executed.append(op)
                    except Exception as e:
                        executed.append({**op, "error": str(e)})
                else:
                    executed.append(op)
            return {"renamed": renamed, "executed": executed}

        def format_output(
            ctx: WorkflowContext,
            scan_files: dict[str, Any],
            plan_renames: dict[str, Any],
            execute_renames: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "directory": inputs["directory"],
                "matched": len(scan_files["files"]),
                "renamed": execute_renames["renamed"],
                "operations": execute_renames["executed"],
            }

        return [
            WorkflowStep(name="scan_files", action=scan_files),
            WorkflowStep(name="plan_renames", action=plan_renames, depends_on=["scan_files"]),
            WorkflowStep(name="execute_renames", action=execute_renames, depends_on=["plan_renames"]),
            WorkflowStep(name="format_output", action=format_output,
                         depends_on=["scan_files", "plan_renames", "execute_renames"]),
        ]


__all__ = ["BatchRenameWorkflow", "BatchRenameInput", "BatchRenameOutput"]
