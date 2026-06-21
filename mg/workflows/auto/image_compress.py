"""ImageCompressWorkflow - 图片批量压缩 (PIL)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ImageCompressInput(BaseModel):
    source: str = Field(description="源目录 / 单文件")
    dest: str = Field(description="目标目录 (不存在则创建)")
    quality: int = Field(default=85, ge=1, le=100, description="JPEG quality")
    max_width: int = Field(default=1920, ge=100, description="最大宽度 (超出则等比缩放)")
    recursive: bool = Field(default=False)
    formats: list[str] = Field(default=["jpg", "jpeg", "png", "webp"])


class ImageCompressOutput(BaseModel):
    source: str
    dest: str
    processed: int
    original_total: int
    compressed_total: int
    ratio: float
    operations: list[dict[str, Any]]


class ImageCompressWorkflow(BaseWorkflow):
    name = "image_compress"
    description = "图片批量压缩 (PIL, JPEG/WebP/PNG)"
    version = "1.0.0"
    category = "auto"
    max_duration = 300.0

    def define_steps(self) -> list[WorkflowStep]:
        def scan(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            src = Path(inputs["source"])
            if not src.exists():
                raise OperatorError(
                    f"Source not found: {src}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            formats = [f.lower().lstrip(".") for f in inputs["formats"]]
            if src.is_file():
                files = [src] if src.suffix.lower().lstrip(".") in formats else []
            else:
                glob = src.rglob("*") if inputs["recursive"] else src.iterdir()
                files = [f for f in glob if f.is_file() and f.suffix.lower().lstrip(".") in formats]
            dest = Path(inputs["dest"])
            dest.mkdir(parents=True, exist_ok=True)
            return {"files": [str(f) for f in files], "dest": str(dest)}

        def compress_all(
            ctx: WorkflowContext,
            scan: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            try:
                from PIL import Image
            except ImportError as e:
                raise OperatorError(
                    "Pillow not installed. Run: pip install pillow",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )
            dest = Path(scan["dest"])
            operations: list[dict[str, Any]] = []
            original_total = 0
            compressed_total = 0
            for src_str in scan["files"]:
                src = Path(src_str)
                try:
                    img = Image.open(src)
                    orig_size = src.stat().st_size
                    original_total += orig_size
                    # 转 RGB (for JPEG)
                    if img.mode in ("RGBA", "P", "LA") and src.suffix.lower() in (".jpg", ".jpeg"):
                        img = img.convert("RGB")
                    # 缩放
                    if img.width > inputs["max_width"]:
                        ratio = inputs["max_width"] / img.width
                        new_size = (inputs["max_width"], int(img.height * ratio))
                        img = img.resize(new_size, Image.LANCZOS)
                    # 输出
                    rel = src.name
                    out = dest / rel
                    if src.suffix.lower() in (".jpg", ".jpeg"):
                        img.save(out, "JPEG", quality=inputs["quality"], optimize=True)
                    elif src.suffix.lower() == ".png":
                        img.save(out, "PNG", optimize=True)
                    elif src.suffix.lower() == ".webp":
                        img.save(out, "WEBP", quality=inputs["quality"])
                    else:
                        img.save(out)
                    new_size = out.stat().st_size
                    compressed_total += new_size
                    operations.append({
                        "from": str(src), "to": str(out),
                        "original": orig_size, "compressed": new_size,
                        "ratio": round(new_size / orig_size, 3) if orig_size > 0 else 1.0,
                    })
                except Exception as e:
                    operations.append({"from": str(src), "error": str(e)})
            return {
                "operations": operations,
                "original_total": original_total,
                "compressed_total": compressed_total,
            }

        def format_output(
            ctx: WorkflowContext,
            scan: dict[str, Any],
            compress_all: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            ops = [o for o in compress_all["operations"] if "compressed" in o]
            ratio = (compress_all["compressed_total"] / compress_all["original_total"]
                     if compress_all["original_total"] > 0 else 1.0)
            return {
                "source": inputs["source"],
                "dest": inputs["dest"],
                "processed": len(ops),
                "original_total": compress_all["original_total"],
                "compressed_total": compress_all["compressed_total"],
                "ratio": round(ratio, 3),
                "operations": compress_all["operations"],
            }

        return [
            WorkflowStep(name="scan", action=scan),
            WorkflowStep(name="compress_all", action=compress_all, depends_on=["scan"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["scan", "compress_all"]),
        ]


__all__ = ["ImageCompressWorkflow", "ImageCompressInput", "ImageCompressOutput"]
