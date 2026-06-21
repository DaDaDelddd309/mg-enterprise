"""AudioTranscribeWorkflow - 音频转写 (whisper)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class AudioTranscribeInput(BaseModel):
    audio: str = Field(description="音频文件路径")
    model: str = Field(default="base", description="whisper 模型 (tiny/base/small/medium/large)")
    language: str = Field(default="zh", description="zh/en/auto")
    output_format: str = Field(default="text", description="text/srt/json/vtt")


class Segment(BaseModel):
    start: float
    end: float
    text: str


class AudioTranscribeOutput(BaseModel):
    audio: str
    text: str
    segments: list[dict[str, Any]] = []
    language: str
    output_format: str


class AudioTranscribeWorkflow(BaseWorkflow):
    name = "audio_transcribe"
    description = "音频转文字 (whisper / matrix MCP)"
    version = "1.0.0"
    category = "media"
    max_duration = 600.0

    def define_steps(self) -> list[WorkflowStep]:
        def detect_engine(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not Path(inputs["audio"]).exists():
                raise OperatorError(
                    f"Audio not found: {inputs['audio']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            # 优先用本地 whisper
            try:
                import whisper
                return {"engine": "whisper", "model_loaded": False}
            except ImportError:
                pass
            # 降级到 matrix MCP
            return {"engine": "matrix", "model_loaded": False}

        def transcribe(
            ctx: WorkflowContext,
            detect_engine: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            if detect_engine["engine"] == "whisper":
                import whisper
                model = whisper.load_model(inputs["model"])
                result = model.transcribe(
                    inputs["audio"],
                    language=None if inputs["language"] == "auto" else inputs["language"],
                    verbose=False,
                )
                return {
                    "text": result["text"],
                    "segments": result.get("segments", []),
                    "language": result.get("language", inputs["language"]),
                }
            else:
                # 调 matrix MCP (返回指令, 上层执行)
                return {
                    "text": f"[matrix MCP transcribe {inputs['audio']}]",
                    "segments": [],
                    "language": inputs["language"],
                    "command": (
                        f"mavis mcp call matrix matrix_transcribe_audio "
                        f"'{{\"file\": {json.dumps(inputs['audio'])}, "
                        f"\"language\": {json.dumps(inputs['language'])}}}'"
                    ),
                }

        def format_output(
            ctx: WorkflowContext,
            transcribe: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "audio": inputs["audio"],
                "text": transcribe["text"],
                "segments": transcribe.get("segments", []),
                "language": transcribe["language"],
                "output_format": inputs["output_format"],
            }

        return [
            WorkflowStep(name="detect_engine", action=detect_engine),
            WorkflowStep(name="transcribe", action=transcribe, depends_on=["detect_engine"], max_retries=1),
            WorkflowStep(name="format_output", action=format_output, depends_on=["transcribe"]),
        ]


__all__ = ["AudioTranscribeWorkflow", "AudioTranscribeInput", "AudioTranscribeOutput", "Segment"]
