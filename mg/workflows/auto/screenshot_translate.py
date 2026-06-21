"""ScreenshotTranslateWorkflow - 截屏 + OCR + 翻译."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ScreenshotTranslateInput(BaseModel):
    region: list[int] = Field(default=[0, 0, 800, 600], description="截图区域 [x, y, w, h]")
    target_lang: str = Field(default="en", description="目标语言 (en/zh/ja/...)")
    output_text: str = Field(default="", description="OCR 文本保存路径")
    translate_engine: str = Field(default="mock", description="mock/openai/matrix")


class ScreenshotTranslateOutput(BaseModel):
    original_text: str
    translated_text: str
    source_lang: str
    target_lang: str
    screenshot_path: str


class ScreenshotTranslateWorkflow(BaseWorkflow):
    name = "screenshot_translate"
    description = "截屏 + OCR + 翻译"
    version = "1.0.0"
    category = "auto"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def screenshot(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            try:
                import pyautogui
            except ImportError as e:
                raise OperatorError(
                    "pyautogui not installed",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )
            x, y, w, h = inputs["region"]
            out = Path(r"D:\MG_MGX\outputs\screenshots") / f"translate_{int(__import__('time').time())}.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            img = pyautogui.screenshot(region=(x, y, w, h))
            img.save(str(out))
            return {"path": str(out), "width": w, "height": h}

        def ocr(
            ctx: WorkflowContext,
            screenshot: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            try:
                import easyocr
                reader = easyocr.Reader(["ch_sim", "en"], gpu=False, verbose=False)
                result = reader.readtext(screenshot["path"])
                text = " ".join([r[1] for r in result])
                return {"text": text, "source_lang": "auto"}
            except ImportError:
                # 降级: pytesseract
                try:
                    import pytesseract
                    from PIL import Image
                    text = pytesseract.image_to_string(Image.open(screenshot["path"]))
                    return {"text": text, "source_lang": "auto"}
                except ImportError:
                    return {"text": "[OCR not available, install easyocr or pytesseract]",
                            "source_lang": "unknown"}

        def translate(
            ctx: WorkflowContext,
            ocr: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            engine = inputs["translate_engine"]
            text = ocr["text"]
            if engine == "mock" or not text.strip():
                # Mock 翻译: 简单反转 + 标识
                translated = "[MOCK " + inputs["target_lang"] + "] " + text[::-1]
                return {"translated": translated}
            # 真实翻译走 matrix MCP
            return {"translated": f"[{engine} translate pending] {text[:200]}"}

        def format_output(
            ctx: WorkflowContext,
            screenshot: dict[str, Any],
            ocr: dict[str, Any],
            translate: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "original_text": ocr["text"],
                "translated_text": translate["translated"],
                "source_lang": ocr["source_lang"],
                "target_lang": inputs["target_lang"],
                "screenshot_path": screenshot["path"],
            }

        return [
            WorkflowStep(name="screenshot", action=screenshot),
            WorkflowStep(name="ocr", action=ocr, depends_on=["screenshot"]),
            WorkflowStep(name="translate", action=translate, depends_on=["ocr"]),
            WorkflowStep(name="format_output", action=format_output,
                         depends_on=["screenshot", "ocr", "translate"]),
        ]


__all__ = ["ScreenshotTranslateWorkflow", "ScreenshotTranslateInput", "ScreenshotTranslateOutput"]
