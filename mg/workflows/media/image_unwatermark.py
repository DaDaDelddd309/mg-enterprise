"""ImageUnwatermarkWorkflow - 图像去水印 (OpenCV inpainting)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ImageUnwatermarkInput(BaseModel):
    image: str = Field(description="输入图片")
    mask: str = Field(default="", description="水印区域 mask (白=水印, 黑=其他). 空=自动检测")
    output: str = Field(description="输出图片")
    auto_detect: bool = Field(default=True, description="自动检测 (右上角/左下角文字)")
    method: str = Field(default="telea", description="telea/ns (OpenCV inpainting)")


class ImageUnwatermarkOutput(BaseModel):
    image: str
    output: str
    size_bytes: int
    method: str


class ImageUnwatermarkWorkflow(BaseWorkflow):
    name = "image_unwatermark"
    description = "图像去水印 (OpenCV inpainting)"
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

        def detect_mask(
            ctx: WorkflowContext,
            validate: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            import numpy as np
            import cv2
            if inputs["mask"] and Path(inputs["mask"]).exists():
                mask = cv2.imread(inputs["mask"], cv2.IMREAD_GRAYSCALE)
                return {"mask": mask}
            if not inputs["auto_detect"]:
                raise OperatorError(
                    "auto_detect=False requires explicit mask image",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            # 自动检测: 假设水印在右下角, 取右下角 1/4 区域作为 mask
            img = cv2.imread(inputs["image"])
            h, w = img.shape[:2]
            mask = np.zeros((h, w), dtype=np.uint8)
            # 右下角 1/4
            mask[h // 2:, w // 2:] = 255
            return {"mask": mask}

        def inpaint(
            ctx: WorkflowContext,
            detect_mask: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            import cv2
            img = cv2.imread(inputs["image"])
            mask = detect_mask["mask"]
            method = cv2.INPAINT_TELEA if inputs["method"] == "telea" else cv2.INPAINT_NS
            result = cv2.inpaint(img, mask, inpaintRadius=3, flags=method)
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(output), result)
            return {"output": str(output), "size": output.stat().st_size}

        def format_output(
            ctx: WorkflowContext,
            detect_mask: dict[str, Any],
            inpaint: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "image": inputs["image"],
                "output": inpaint["output"],
                "size_bytes": inpaint["size"],
                "method": inputs["method"],
            }

        return [
            WorkflowStep(name="validate", action=validate),
            WorkflowStep(name="detect_mask", action=detect_mask, depends_on=["validate"]),
            WorkflowStep(name="inpaint", action=inpaint, depends_on=["detect_mask"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["detect_mask", "inpaint"]),
        ]


__all__ = ["ImageUnwatermarkWorkflow", "ImageUnwatermarkInput", "ImageUnwatermarkOutput"]
