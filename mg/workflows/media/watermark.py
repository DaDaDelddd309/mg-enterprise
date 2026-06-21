"""WatermarkWorkflow - 图片/视频水印 (PIL / ffmpeg)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class WatermarkInput(BaseModel):
    source: str = Field(description="源文件 (图片或视频)")
    output: str = Field(description="输出文件路径")
    text: str = Field(default="", description="文字水印")
    image: str = Field(default="", description="图片水印路径")
    position: str = Field(default="bottom-right", description="位置: top-left/.../center")
    opacity: float = Field(default=0.5, ge=0.0, le=1.0)


class WatermarkOutput(BaseModel):
    source: str
    output: str
    type: str  # image/video
    size_bytes: int


class WatermarkWorkflow(BaseWorkflow):
    name = "watermark"
    description = "图片/视频水印"
    version = "1.0.0"
    category = "media"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def detect_type(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            src = Path(inputs["source"])
            if not src.exists():
                raise OperatorError(
                    f"Source not found: {src}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            ext = src.suffix.lower().lstrip(".")
            is_video = ext in ("mp4", "mkv", "avi", "mov", "webm", "flv")
            is_image = ext in ("jpg", "jpeg", "png", "bmp", "webp")
            if not (is_video or is_image):
                raise OperatorError(
                    f"Unsupported file type: {ext}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {"is_video": is_video, "is_image": is_image, "ext": ext}

        def add_watermark(
            ctx: WorkflowContext,
            detect_type: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            if detect_type["is_image"]:
                try:
                    from PIL import Image, ImageDraw, ImageFont
                except ImportError as e:
                    raise OperatorError(
                        "Pillow not installed",
                        code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    )
                img = Image.open(inputs["source"]).convert("RGBA")
                overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
                draw = ImageDraw.Draw(overlay)
                if inputs["text"]:
                    # 默认字体
                    try:
                        font = ImageFont.truetype("arial.ttf", 36)
                    except Exception:
                        font = ImageFont.load_default()
                    text_w = draw.textlength(inputs["text"], font=font)
                    x, y = self._calc_position(img.size, text_w, 50, inputs["position"])
                    draw.text((x, y), inputs["text"], fill=(255, 255, 255, int(255 * inputs["opacity"])), font=font)
                if inputs["image"]:
                    wm = Image.open(inputs["image"]).convert("RGBA")
                    x, y = self._calc_position(img.size, wm.size[0], wm.size[1], inputs["position"])
                    overlay.paste(wm, (x, y), wm)
                result = Image.alpha_composite(img, overlay)
                result.convert("RGB").save(output)
            else:
                # 视频走 ffmpeg
                if not shutil.which("ffmpeg"):
                    raise OperatorError("ffmpeg not installed", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)
                # 简化: 文字水印
                if inputs["text"]:
                    filter_text = inputs["text"].replace(":", "\\:").replace("'", "\\'")
                    vf = f"drawtext=text='{filter_text}':fontcolor=white@{inputs['opacity']}:fontsize=24:x=w-tw-20:y=h-th-20"
                else:
                    vf = ""
                cmd = ["ffmpeg", "-y", "-i", inputs["source"]]
                if vf:
                    cmd.extend(["-vf", vf])
                cmd.extend(["-c:a", "copy", str(output)])
                try:
                    cp = subprocess.run(cmd, capture_output=True, timeout=300)
                    if cp.returncode != 0:
                        raise OperatorError(
                            f"ffmpeg watermark failed: {cp.stderr[-300:].decode('utf-8', errors='replace')}",
                            code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                        )
                except Exception as e:
                    raise OperatorError(
                        f"Video watermark failed: {e}",
                        code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    )
            return {"output": str(output), "size": output.stat().st_size}

        def format_output(
            ctx: WorkflowContext,
            detect_type: dict[str, Any],
            add_watermark: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "source": inputs["source"],
                "output": add_watermark["output"],
                "type": "video" if detect_type["is_video"] else "image",
                "size_bytes": add_watermark["size"],
            }

        return [
            WorkflowStep(name="detect_type", action=detect_type),
            WorkflowStep(name="add_watermark", action=add_watermark, depends_on=["detect_type"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["detect_type", "add_watermark"]),
        ]

    @staticmethod
    def _calc_position(canvas_size, w, h, position: str) -> tuple[int, int]:
        cw, ch = canvas_size
        pad = 20
        if position == "top-left":
            return pad, pad
        elif position == "top-right":
            return cw - w - pad, pad
        elif position == "bottom-left":
            return pad, ch - h - pad
        elif position == "bottom-right":
            return cw - w - pad, ch - h - pad
        else:  # center
            return (cw - w) // 2, (ch - h) // 2


__all__ = ["WatermarkWorkflow", "WatermarkInput", "WatermarkOutput"]
