"""BackupWorkflow - 文件夹备份 (zip/tar/同步复制).

支持:
    - 源目录 -> 目标目录 (递归)
    - 压缩格式: zip / tar / tar.gz
    - 时间戳后缀
    - 保留 N 个最新备份
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class BackupInput(BaseModel):
    source: str = Field(description="源目录")
    dest: str = Field(description="目标目录")
    format: str = Field(default="zip", description="压缩格式 (zip/tar/tar.gz/copy)")
    keep: int = Field(default=5, description="保留最新 N 个备份")


class BackupOutput(BaseModel):
    source: str
    dest: str
    archive_path: str
    size_bytes: int
    files_count: int
    format: str


class BackupWorkflow(BaseWorkflow):
    name = "backup"
    description = "目录备份 (zip/tar/同步复制)"
    version = "1.0.0"
    category = "auto"
    max_duration = 300.0

    def define_steps(self) -> list[WorkflowStep]:
        def validate_paths(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            src = Path(inputs["source"])
            dst = Path(inputs["dest"])
            if not src.exists() or not src.is_dir():
                raise OperatorError(
                    f"Source not found: {src}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            dst.mkdir(parents=True, exist_ok=True)
            return {"src": src, "dst": dst, "src_size": sum(f.stat().st_size for f in src.rglob("*") if f.is_file())}

        def count_files(
            ctx: WorkflowContext,
            validate_paths: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            src = validate_paths["src"]
            files = [f for f in src.rglob("*") if f.is_file()]
            return {"file_count": len(files), "files": [str(f) for f in files]}

        def archive(
            ctx: WorkflowContext,
            validate_paths: dict[str, Any],
            count_files: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            src = validate_paths["src"]
            dst = validate_paths["dst"]
            fmt = inputs["format"]
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            base = dst / f"{src.name}_{ts}"
            if fmt == "copy":
                target = Path(str(base) + "_copy")
                shutil.copytree(src, target)
                size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
            elif fmt == "zip":
                target = Path(str(base) + ".zip")
                shutil.make_archive(str(base), "zip", root_dir=src.parent, base_dir=src.name)
                size = target.stat().st_size
            elif fmt in ("tar", "tar.gz"):
                ext = "tar.gz" if fmt == "tar.gz" else "tar"
                target = Path(str(base) + f".{ext}")
                shutil.make_archive(str(base), ext.replace(".", ""), root_dir=src.parent, base_dir=src.name)
                size = target.stat().st_size
            else:
                raise OperatorError(
                    f"Unknown format: {fmt!r}. Use zip/tar/tar.gz/copy",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {"target": str(target), "size": size}

        def cleanup_old(
            ctx: WorkflowContext,
            archive: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            dst = Path(inputs["dest"])
            keep = inputs["keep"]
            # 找所有同名开头的备份
            src_name = Path(inputs["source"]).name
            backups = sorted(
                [p for p in dst.iterdir() if p.name.startswith(src_name + "_")],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            deleted = []
            for old in backups[keep:]:
                try:
                    if old.is_dir():
                        shutil.rmtree(old)
                    else:
                        old.unlink()
                    deleted.append(str(old))
                except Exception:
                    get_logger(__name__).debug("swallowed", exc_info=True)
            return {"deleted": deleted, "deleted_count": len(deleted)}

        def format_output(
            ctx: WorkflowContext,
            archive: dict[str, Any],
            count_files: dict[str, Any],
            cleanup_old: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "source": inputs["source"],
                "dest": inputs["dest"],
                "archive_path": archive["target"],
                "size_bytes": archive["size"],
                "files_count": count_files["file_count"],
                "format": inputs["format"],
            }

        return [
            WorkflowStep(name="validate_paths", action=validate_paths),
            WorkflowStep(name="count_files", action=count_files, depends_on=["validate_paths"]),
            WorkflowStep(name="archive", action=archive, depends_on=["validate_paths", "count_files"]),
            WorkflowStep(name="cleanup_old", action=cleanup_old, depends_on=["archive"]),
            WorkflowStep(name="format_output", action=format_output,
                         depends_on=["archive", "count_files", "cleanup_old"]),
        ]


__all__ = ["BackupWorkflow", "BackupInput", "BackupOutput"]
