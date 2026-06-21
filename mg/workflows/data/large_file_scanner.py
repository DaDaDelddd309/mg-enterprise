"""LargeFileScannerWorkflow - 大文件扫描."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class LargeFileScannerInput(BaseModel):
    directory: str = Field(description="目标目录")
    min_size_mb: float = Field(default=100.0, ge=0, description="最小文件大小 (MB)")
    limit: int = Field(default=50, ge=1, le=500)
    recursive: bool = Field(default=True)


class LargeFileItem(BaseModel):
    path: str
    size: int
    size_mb: float
    mtime: str


class LargeFileScannerOutput(BaseModel):
    directory: str
    threshold_mb: float
    count: int
    total_bytes: int
    files: list[dict[str, Any]]


class LargeFileScannerWorkflow(BaseWorkflow):
    name = "large_file_scanner"
    description = "大文件扫描 (> X MB)"
    version = "1.0.0"
    category = "data"
    max_duration = 300.0

    def define_steps(self) -> list[WorkflowStep]:
        def scan(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            d = Path(inputs["directory"])
            if not d.exists() or not d.is_dir():
                raise OperatorError(
                    f"Directory not found: {d}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            min_bytes = int(inputs["min_size_mb"] * 1024 * 1024)
            files: list[dict[str, Any]] = []
            glob = d.rglob("*") if inputs["recursive"] else d.iterdir()
            for f in glob:
                if not f.is_file():
                    continue
                try:
                    stat = f.stat()
                    if stat.st_size >= min_bytes:
                        from datetime import datetime
                        files.append({
                            "path": str(f),
                            "size": stat.st_size,
                            "size_mb": round(stat.st_size / 1024 / 1024, 2),
                            "mtime": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                        })
                except Exception:
                    continue
            # 按大小降序
            files.sort(key=lambda x: -x["size"])
            return {"files": files[: inputs["limit"]]}

        def summarize(
            ctx: WorkflowContext,
            scan: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            files = scan["files"]
            total = sum(f["size"] for f in files)
            return {"count": len(files), "total_bytes": total}

        def format_output(
            ctx: WorkflowContext,
            scan: dict[str, Any],
            summarize: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "directory": inputs["directory"],
                "threshold_mb": inputs["min_size_mb"],
                "count": summarize["count"],
                "total_bytes": summarize["total_bytes"],
                "files": scan["files"],
            }

        return [
            WorkflowStep(name="scan", action=scan),
            WorkflowStep(name="summarize", action=summarize, depends_on=["scan"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["scan", "summarize"]),
        ]


__all__ = ["LargeFileScannerWorkflow", "LargeFileScannerInput", "LargeFileScannerOutput"]
