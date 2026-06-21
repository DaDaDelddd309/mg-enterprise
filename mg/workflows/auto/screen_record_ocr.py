"""ScreenRecordOCRWorkflow - 录屏 + 抽帧 OCR (监控/审计用).

特性:
    - 录制屏幕 N 秒 (mss + ffmpeg)
    - 抽帧 (每 N 秒)
    - 对每帧 OCR
    - 输出时间戳 + 文本
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ScreenRecordOCRInput(BaseModel):
    duration_sec: float = Field(default=10.0, ge=1, le=600)
    fps: int = Field(default=2, ge=1, le=10, description="抽帧频率")
    region: list[int] = Field(default=[0, 0, 0, 0], description="区域 (0=全屏)")
    ocr_engine: str = Field(default="tesseract", description="tesseract/easyocr")
    output_dir: str = Field(default=r"D:\MG_MGX\outputs\recordings")


class ScreenRecordOCROutput(BaseModel):
    duration_sec: float
    frames: int
    results: list[dict[str, Any]]


class ScreenRecordOCRWorkflow(BaseWorkflow):
    name = "screen_record_ocr"
    description = "录屏 + 抽帧 OCR"
    version = "1.0.0"
    category = "auto"
    max_duration = 120.0

    def define_steps(self) -> list[WorkflowStep]:
        def record(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not shutil.which("ffmpeg"):
                raise OperatorError("ffmpeg not installed", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)
            out_dir = Path(inputs["output_dir"])
            out_dir.mkdir(parents=True, exist_ok=True)
            video = out_dir / f"record_{int(time.time())}.mp4"
            duration = inputs["duration_sec"]
            # ffmpeg gdigrab (Windows)
            if inputs["region"][2] > 0 and inputs["region"][3] > 0:
                x, y, w, h = inputs["region"]
                crop = f"video_size={w}x{h}:offset={x},{y}:desktop_x=0:desktop_y=0"
            else:
                crop = ""
            cmd = [
                "ffmpeg", "-y",
                "-f", "gdigrab",
                "-framerate", "10",
                "-t", str(duration),
                "-i", "desktop" if not crop else f"desktop",
            ]
            if crop:
                cmd.extend(["-vf", f"crop={inputs['region'][2]}:{inputs['region'][3]}:{inputs['region'][0]}:{inputs['region'][1]}"])
            cmd.extend(["-c:v", "libx264", "-preset", "ultrafast", str(video)])
            try:
                cp = subprocess.run(cmd, capture_output=True, timeout=duration + 30)
                if cp.returncode != 0:
                    return {"video": None, "duration": 0, "error": cp.stderr[-300:].decode("utf-8", errors="replace")}
            except Exception as e:
                return {"video": None, "duration": 0, "error": str(e)}
            return {"video": str(video), "duration": duration}

        def extract_frames(
            ctx: WorkflowContext,
            record: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            if not record.get("video"):
                return {"frames": []}
            video = Path(record["video"])
            frame_dir = video.parent / f"frames_{video.stem}"
            frame_dir.mkdir(exist_ok=True)
            # ffmpeg 抽帧
            cmd = [
                "ffmpeg", "-y", "-i", str(video),
                "-vf", f"fps={inputs['fps']}",
                str(frame_dir / "frame_%04d.png"),
            ]
            try:
                subprocess.run(cmd, capture_output=True, timeout=30)
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
            frames = sorted(frame_dir.glob("frame_*.png"))
            return {"frames": [str(f) for f in frames], "dir": str(frame_dir)}

        def ocr_frames(
            ctx: WorkflowContext,
            extract_frames: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            results: list[dict[str, Any]] = []
            if not extract_frames.get("frames"):
                return {"results": []}
            engine = inputs["ocr_engine"]
            for i, frame_str in enumerate(extract_frames["frames"]):
                text = ""
                try:
                    if engine == "easyocr":
                        import easyocr
                        reader = easyocr.Reader(["ch_sim", "en"], gpu=False, verbose=False)
                        r = reader.readtext(frame_str)
                        text = " ".join([x[1] for x in r])
                    else:
                        import pytesseract
                        from PIL import Image
                        text = pytesseract.image_to_string(Image.open(frame_str))
                except ImportError:
                    text = "[OCR engine not installed]"
                except Exception as e:
                    text = f"[OCR error: {e}]"
                results.append({
                    "frame_index": i,
                    "frame_path": frame_str,
                    "timestamp_sec": i / inputs["fps"],
                    "text": text.strip()[:500],
                })
            return {"results": results}

        def format_output(
            ctx: WorkflowContext,
            record: dict[str, Any],
            ocr_frames: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "duration_sec": inputs["duration_sec"],
                "frames": len(ocr_frames["results"]),
                "results": ocr_frames["results"],
            }

        return [
            WorkflowStep(name="record", action=record, max_retries=1),
            WorkflowStep(name="extract_frames", action=extract_frames, depends_on=["record"], critical=False),
            WorkflowStep(name="ocr_frames", action=ocr_frames, depends_on=["extract_frames"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["record", "ocr_frames"]),
        ]


__all__ = ["ScreenRecordOCRWorkflow", "ScreenRecordOCRInput", "ScreenRecordOCROutput"]
