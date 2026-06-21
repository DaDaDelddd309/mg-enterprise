"""ImageOCRWorkflow - 图片 OCR (easyocr / paddleocr / tesseract)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ImageOCRInput(BaseModel):
    image: str = Field(description="图片路径")
    engine: str = Field(default="easyocr", description="easyocr/paddleocr/tesseract")
    languages: list[str] = Field(default=["ch_sim", "en"], description="识别语言")


class OCRItem(BaseModel):
    text: str
    confidence: float
    bbox: list[list[int]]


class ImageOCROutput(BaseModel):
    image: str
    text: str
    items: list[dict[str, Any]]
    engine: str


class ImageOCRWorkflow(BaseWorkflow):
    name = "image_ocr"
    description = "图片文字识别 (OCR)"
    version = "1.0.0"
    category = "media"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def validate(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not Path(inputs["image"]).exists():
                raise OperatorError(
                    f"Image not found: {inputs['image']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {}

        def run_ocr(
            ctx: WorkflowContext,
            validate: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            engine = inputs["engine"]
            image = inputs["image"]
            try:
                if engine == "easyocr":
                    import easyocr
                    reader = easyocr.Reader(inputs["languages"], gpu=False, verbose=False)
                    results = reader.readtext(image)
                    items = [
                        {"text": t, "confidence": float(c),
                         "bbox": [[int(p[0]), int(p[1])] for p in bbox]}
                        for bbox, t, c in results
                    ]
                    text = " ".join([t for _, t, _ in results])
                elif engine == "tesseract":
                    import pytesseract
                    from PIL import Image
                    img = Image.open(image)
                    text = pytesseract.image_to_string(img, lang="+".join(inputs["languages"]))
                    items = [{"text": text, "confidence": 1.0, "bbox": []}]
                elif engine == "paddleocr":
                    # PaddleOCR 较重, 占位
                    items = []
                    text = ""
                else:
                    raise OperatorError(
                        f"Unknown engine: {engine!r}",
                        code=ErrorCode.WORKFLOW_INVALID_INPUT,
                    )
            except ImportError as e:
                raise OperatorError(
                    f"OCR engine {engine!r} not installed: {e}",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                )
            return {"text": text, "items": items}

        def format_output(
            ctx: WorkflowContext,
            run_ocr: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "image": inputs["image"],
                "text": run_ocr["text"],
                "items": run_ocr["items"],
                "engine": inputs["engine"],
            }

        return [
            WorkflowStep(name="validate", action=validate),
            WorkflowStep(name="run_ocr", action=run_ocr, depends_on=["validate"], max_retries=1),
            WorkflowStep(name="format_output", action=format_output, depends_on=["run_ocr"]),
        ]


__all__ = ["ImageOCRWorkflow", "ImageOCRInput", "OCRItem", "ImageOCROutput"]
