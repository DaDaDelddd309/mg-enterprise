"""DiskAnalyzerWorkflow - 磁盘空间分析 (按目录树统计)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class DiskAnalyzerInput(BaseModel):
    directory: str = Field(description="目标目录")
    depth: int = Field(default=2, ge=1, le=5, description="分析深度")
    min_size_mb: float = Field(default=10.0, ge=0)


class DirStat(BaseModel):
    path: str
    size_bytes: int
    size_mb: float
    file_count: int


class DiskAnalyzerOutput(BaseModel):
    directory: str
    total_size: int
    total_files: int
    dirs: list[dict[str, Any]]


class DiskAnalyzerWorkflow(BaseWorkflow):
    name = "disk_analyzer"
    description = "磁盘空间分析 (按目录树)"
    version = "1.0.0"
    category = "data"
    max_duration = 300.0

    def define_steps(self) -> list[WorkflowStep]:
        def analyze(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            root = Path(inputs["directory"])
            if not root.exists() or not root.is_dir():
                raise OperatorError(
                    f"Directory not found: {root}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            depth = inputs["depth"]
            results: list[dict[str, Any]] = []

            def walk(d: Path, current_depth: int) -> dict[str, Any]:
                total = 0
                count = 0
                for child in d.iterdir():
                    try:
                        if child.is_file():
                            s = child.stat().st_size
                            total += s
                            count += 1
                        elif child.is_dir() and current_depth < depth:
                            sub = walk(child, current_depth + 1)
                            total += sub["size"]
                            count += sub["files"]
                    except Exception:
                        continue
                if current_depth <= depth:
                    results.append({
                        "path": str(d),
                        "size_bytes": total,
                        "size_mb": round(total / 1024 / 1024, 2),
                        "file_count": count,
                        "depth": current_depth,
                    })
                return {"size": total, "files": count}

            walk(root, 0)
            # 过滤 + 排序
            min_bytes = inputs["min_size_mb"] * 1024 * 1024
            results = [r for r in results if r["size_bytes"] >= min_bytes]
            results.sort(key=lambda r: -r["size_bytes"])
            return {
                "total_size": sum(r["size_bytes"] for r in results),
                "total_files": sum(r["file_count"] for r in results),
                "dirs": results,
            }

        def format_output(
            ctx: WorkflowContext,
            analyze: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "directory": inputs["directory"],
                "total_size": analyze["total_size"],
                "total_files": analyze["total_files"],
                "dirs": analyze["dirs"],
            }

        return [
            WorkflowStep(name="analyze", action=analyze),
            WorkflowStep(name="format_output", action=format_output, depends_on=["analyze"]),
        ]


__all__ = ["DiskAnalyzerWorkflow", "DiskAnalyzerInput", "DiskAnalyzerOutput"]
