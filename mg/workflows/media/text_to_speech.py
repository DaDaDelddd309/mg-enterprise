"""TextToSpeechWorkflow - 文本转语音 (matrix MCP)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class TTSInput(BaseModel):
    text: str = Field(description="要合成的文本")
    output: str = Field(description="输出音频路径 (.mp3/.wav)")
    voice: str = Field(default="default", description="声音 ID")
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    engine: str = Field(default="matrix", description="matrix/edge_tts/pyttsx3")


class TTSOutput(BaseModel):
    text: str
    output: str
    voice: str
    speed: float
    size_bytes: int
    engine: str
    command: str = ""


class TextToSpeechWorkflow(BaseWorkflow):
    name = "text_to_speech"
    description = "文本转语音 (TTS)"
    version = "1.0.0"
    category = "media"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def validate(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not inputs["text"].strip():
                raise OperatorError("text cannot be empty", code=ErrorCode.WORKFLOW_INVALID_INPUT)
            Path(inputs["output"]).parent.mkdir(parents=True, exist_ok=True)
            return {}

        def synth(
            ctx: WorkflowContext,
            validate: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            engine = inputs["engine"]
            output = inputs["output"]
            text = inputs["text"]
            cmd_str = ""
            if engine == "matrix":
                cmd_str = (
                    f"mavis mcp call matrix matrix_synthesize_speech "
                    f"'{{\"text\": {json.dumps(text)}, "
                    f"\"output\": {json.dumps(output)}, "
                    f"\"voice\": {json.dumps(inputs['voice'])}, "
                    f"\"speed\": {inputs['speed']}}}'"
                )
                return {"command": cmd_str, "size": 0}
            elif engine == "edge_tts":
                try:
                    import edge_tts
                    import asyncio
                    async def _run():
                        voice = inputs["voice"] if inputs["voice"] != "default" else "zh-CN-XiaoxiaoNeural"
                        communicate = edge_tts.Communicate(text, voice, rate=f"{int((inputs['speed']-1)*100):+d}%")
                        await communicate.save(output)
                    # 显式 loop 创建/关闭, 避免 asyncio.run 残留 loop 影响后续 get_running_loop
                    loop = asyncio.new_event_loop()
                    try:
                        asyncio.set_event_loop(loop)
                        loop.run_until_complete(_run())
                    finally:
                        try:
                            loop.close()
                        finally:
                            asyncio.set_event_loop(None)
                    return {"command": "", "size": Path(output).stat().st_size}
                except ImportError as e:
                    raise OperatorError(
                        f"edge_tts not installed: {e}",
                        code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    )
            elif engine == "pyttsx3":
                try:
                    import pyttsx3
                    engine_obj = pyttsx3.init()
                    engine_obj.setProperty("rate", int(200 * inputs["speed"]))
                    engine_obj.save_to_file(text, output)
                    engine_obj.runAndWait()
                    return {"command": "", "size": Path(output).stat().st_size}
                except ImportError as e:
                    raise OperatorError(
                        f"pyttsx3 not installed: {e}",
                        code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    )
            else:
                raise OperatorError(
                    f"Unknown engine: {engine!r}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )

        def format_output(
            ctx: WorkflowContext,
            synth: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "text": inputs["text"],
                "output": inputs["output"],
                "voice": inputs["voice"],
                "speed": inputs["speed"],
                "size_bytes": synth["size"],
                "engine": inputs["engine"],
                "command": synth["command"],
            }

        return [
            WorkflowStep(name="validate", action=validate),
            WorkflowStep(name="synth", action=synth, depends_on=["validate"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["synth"]),
        ]


__all__ = ["TextToSpeechWorkflow", "TTSInput", "TTSOutput"]
