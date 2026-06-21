"""VideoTrimWorkflow - 视频裁剪 (ffmpeg)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class VideoTrimInput(BaseModel):
    video: str = Field(description="输入视频")
    output: str = Field(description="输出视频")
    start_sec: float = Field(default=0.0, ge=0)
    end_sec: float = Field(default=-1.0, description="-1 = 到末尾")


class VideoTrimOutput(BaseModel):
    video: str
    output: str
    duration_sec: float
    size_bytes: int


class VideoTrimWorkflow(BaseWorkflow):
    name = "video_trim"
    description = "视频裁剪 (ffmpeg)"
    version = "1.0.0"
    category = "media"
    max_duration = 120.0

    def define_steps(self) -> list[WorkflowStep]:
        def check(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not shutil.which("ffmpeg"):
                raise OperatorError("ffmpeg not installed", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)
            if not Path(inputs["video"]).exists():
                raise OperatorError(
                    f"Video not found: {inputs['video']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {}

        def trim(
            ctx: WorkflowContext,
            check: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            cmd = ["ffmpeg", "-y", "-ss", str(inputs["start_sec"]), "-i", inputs["video"]]
            if inputs["end_sec"] > 0:
                cmd.extend(["-to", str(inputs["end_sec"])])
            cmd.extend(["-c", "copy", str(output)])
            try:
                cp = subprocess.run(cmd, capture_output=True, timeout=300)
                if cp.returncode != 0:
                    raise OperatorError(
                        f"ffmpeg trim failed: {cp.stderr[-300:].decode('utf-8', errors='replace')}",
                        code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    )
            except Exception as e:
                raise OperatorError(
                    f"Trim failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                )
            return {"output": str(output), "size": output.stat().st_size}

        def get_duration(
            ctx: WorkflowContext,
            trim: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            cmd = [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(trim["output"]),
            ]
            try:
                cp = subprocess.run(cmd, capture_output=True, timeout=10)
                duration = float(cp.stdout.decode().strip()) if cp.returncode == 0 else 0.0
            except Exception:
                duration = 0.0
            return {"duration": duration}

        def format_output(
            ctx: WorkflowContext,
            trim: dict[str, Any],
            get_duration: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "video": inputs["video"],
                "output": trim["output"],
                "duration_sec": get_duration["duration"],
                "size_bytes": trim["size"],
            }

        return [
            WorkflowStep(name="check", action=check),
            WorkflowStep(name="trim", action=trim, depends_on=["check"]),
            WorkflowStep(name="get_duration", action=get_duration, depends_on=["trim"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["trim", "get_duration"]),
        ]


__all__ = ["VideoTrimWorkflow", "VideoTrimInput", "VideoTrimOutput"]
