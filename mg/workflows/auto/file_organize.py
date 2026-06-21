"""FileOrganizeWorkflow - 智能文件整理 (按扩展名/时间/大小, 可选 LLM 分类)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class FileOrganizeInput(BaseModel):
    source: str = Field(description="源目录")
    dest: str = Field(description="目标目录")
    strategy: str = Field(default="extension", description="extension/date/size")
    dry_run: bool = Field(default=False)
    recursive: bool = Field(default=True)


class FileOrganizeOutput(BaseModel):
    source: str
    dest: str
    strategy: str
    moved: int
    operations: list[dict[str, str]]


# 扩展名 -> 分类映射
EXT_CATEGORIES = {
    "图片": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico"],
    "文档": [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".rtf"],
    "代码": [".py", ".js", ".ts", ".java", ".cpp", ".c", ".h", ".go", ".rs", ".sh", ".bat", ".ps1"],
    "压缩": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"],
    "视频": [".mp4", ".mkv", ".avi", ".mov", ".flv", ".wmv", ".webm"],
    "音频": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"],
    "可执行": [".exe", ".msi", ".dmg", ".apk", ".app", ".deb"],
}


def categorize_by_ext(ext: str) -> str:
    ext = ext.lower()
    for cat, exts in EXT_CATEGORIES.items():
        if ext in exts:
            return cat
    return "其他"


class FileOrganizeWorkflow(BaseWorkflow):
    name = "file_organize"
    description = "智能文件整理 (按扩展名/日期/大小)"
    version = "1.0.0"
    category = "auto"
    max_duration = 120.0

    def define_steps(self) -> list[WorkflowStep]:
        def scan(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            src = Path(inputs["source"])
            if not src.exists() or not src.is_dir():
                raise OperatorError(
                    f"Source dir not found: {src}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            glob = src.rglob("*") if inputs["recursive"] else src.iterdir()
            files = [f for f in glob if f.is_file()]
            return {"files": [str(f) for f in files]}

        def plan_moves(
            ctx: WorkflowContext,
            scan: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            strategy = inputs["strategy"]
            dest = Path(inputs["dest"])
            operations: list[dict[str, str]] = []
            for src_str in scan["files"]:
                f = Path(src_str)
                if strategy == "extension":
                    subdir = categorize_by_ext(f.suffix)
                elif strategy == "date":
                    mtime = datetime.fromtimestamp(f.stat().st_mtime)
                    subdir = mtime.strftime("%Y-%m")
                elif strategy == "size":
                    size = f.stat().st_size
                    if size < 1024 * 1024:
                        subdir = "小文件(<1MB)"
                    elif size < 100 * 1024 * 1024:
                        subdir = "中文件(1-100MB)"
                    else:
                        subdir = "大文件(>100MB)"
                else:
                    raise OperatorError(
                        f"Unknown strategy: {strategy!r}",
                        code=ErrorCode.WORKFLOW_INVALID_INPUT,
                    )
                target = dest / subdir / f.name
                operations.append({"from": str(f), "to": str(target), "category": subdir})
            return {"operations": operations, "dest": str(dest)}

        def execute_moves(
            ctx: WorkflowContext,
            plan_moves: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            ops = plan_moves["operations"]
            moved = 0
            executed: list[dict[str, str]] = []
            for op in ops:
                target = Path(op["to"])
                if not inputs["dry_run"]:
                    try:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if not target.exists():
                            Path(op["from"]).rename(target)
                            moved += 1
                            executed.append(op)
                    except Exception as e:
                        executed.append({**op, "error": str(e)})
                else:
                    executed.append(op)
            return {"moved": moved, "executed": executed}

        def format_output(
            ctx: WorkflowContext,
            plan_moves: dict[str, Any],
            execute_moves: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "source": inputs["source"],
                "dest": inputs["dest"],
                "strategy": inputs["strategy"],
                "moved": execute_moves["moved"],
                "operations": execute_moves["executed"],
            }

        return [
            WorkflowStep(name="scan", action=scan),
            WorkflowStep(name="plan_moves", action=plan_moves, depends_on=["scan"]),
            WorkflowStep(name="execute_moves", action=execute_moves, depends_on=["plan_moves"]),
            WorkflowStep(name="format_output", action=format_output,
                         depends_on=["plan_moves", "execute_moves"]),
        ]


__all__ = ["FileOrganizeWorkflow", "FileOrganizeInput", "FileOrganizeOutput"]
