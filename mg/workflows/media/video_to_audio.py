"""VideoToAudioWorkflow - 视频提取音频 (ffmpeg)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class VideoToAudioInput(BaseModel):
    video: str = Field(description="输入视频路径")
    output: str = Field(description="输出音频路径 (.mp3/.wav/.aac)")
    format: str = Field(default="mp3", description="mp3/wav/aac")
    bitrate: str = Field(default="192k", description="码率 (192k/320k/...)")


class VideoToAudioOutput(BaseModel):
    video: str
    output: str
    format: str
    size_bytes: int
    duration_sec: float


class VideoToAudioWorkflow(BaseWorkflow):
    name = "video_to_audio"
    description = "视频提取音频 (ffmpeg)"
    version = "1.0.0"
    category = "media"
    max_duration = 120.0

    def define_steps(self) -> list[WorkflowStep]:
        def check_deps(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not shutil.which("ffmpeg"):
                raise OperatorError(
                    "ffmpeg not installed",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                )
            if not Path(inputs["video"]).exists():
                raise OperatorError(
                    f"Video not found: {inputs['video']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {}

        def extract(
            ctx: WorkflowContext,
            check_deps: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            cmd = [
                "ffmpeg", "-y", "-i", inputs["video"],
                "-vn", "-acodec", "libmp3lame" if inputs["format"] == "mp3" else "pcm_s16le",
                "-ab", inputs["bitrate"],
                str(output),
            ]
            try:
                cp = subprocess.run(cmd, capture_output=True, timeout=300)
                if cp.returncode != 0:
                    raise OperatorError(
                        f"ffmpeg failed: {cp.stderr[-500:].decode('utf-8', errors='replace')}",
                        code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    )
            except Exception as e:
                raise OperatorError(
                    f"Extract audio failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return {"output": str(output), "size": output.stat().st_size}

        def get_duration(
            ctx: WorkflowContext,
            extract: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            cmd = [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(extract["output"]),
            ]
            try:
                cp = subprocess.run(cmd, capture_output=True, timeout=10)
                duration = float(cp.stdout.decode().strip()) if cp.returncode == 0 else 0.0
            except Exception:
                duration = 0.0
            return {"duration": duration}

        def format_output(
            ctx: WorkflowContext,
            extract: dict[str, Any],
            get_duration: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "video": inputs["video"],
                "output": extract["output"],
                "format": inputs["format"],
                "size_bytes": extract["size"],
                "duration_sec": get_duration["duration"],
            }

        return [
            WorkflowStep(name="check_deps", action=check_deps),
            WorkflowStep(name="extract", action=extract, depends_on=["check_deps"]),
            WorkflowStep(name="get_duration", action=get_duration, depends_on=["extract"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["extract", "get_duration"]),
        ]


__all__ = ["VideoToAudioWorkflow", "VideoToAudioInput", "VideoToAudioOutput"]
