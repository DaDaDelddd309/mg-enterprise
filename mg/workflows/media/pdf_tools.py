"""PDFMergeWorkflow / PDFExtractWorkflow - PDF 合并与提取."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

_log = get_logger(__name__)


class PDFMergeInput(BaseModel):
    inputs: list[str] = Field(description="输入 PDF 列表")
    output: str = Field(description="输出 PDF 路径")


class PDFMergeOutput(BaseModel):
    output: str
    merged_count: int
    size_bytes: int


class PDFMergeWorkflow(BaseWorkflow):
    name = "pdf_merge"
    description = "PDF 合并 (pypdf)"
    version = "1.0.0"
    category = "media"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def validate(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not inputs["inputs"]:
                raise OperatorError("inputs cannot be empty", code=ErrorCode.WORKFLOW_INVALID_INPUT)
            for p in inputs["inputs"]:
                if not Path(p).exists():
                    raise OperatorError(
                        f"PDF not found: {p}",
                        code=ErrorCode.WORKFLOW_INVALID_INPUT,
                    )
            return {}

        def merge(
            ctx: WorkflowContext,
            validate: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            try:
                from pypdf import PdfWriter, PdfReader
            except ImportError as e:
                raise OperatorError(
                    "pypdf not installed. Run: pip install pypdf",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                )
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            writer = PdfWriter()
            merged = 0
            for pdf in inputs["inputs"]:
                try:
                    reader = PdfReader(pdf)
                    for page in reader.pages:
                        writer.add_page(page)
                    merged += 1
                except Exception as e:
                    # 单个 PDF 失败不阻塞整体 (PARTIAL)
                    _log.warning(f"[pdf_merge] skip {pdf}: {e}")
                    continue
            if merged == 0:
                raise OperatorError(
                    f"No PDF merged successfully. {len(inputs['inputs'])} files all failed.",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                )
            with open(output, "wb") as f:
                writer.write(f)
            return {"output": str(output), "count": merged, "size": output.stat().st_size}

        def format_output(
            ctx: WorkflowContext,
            merge: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "output": merge["output"],
                "merged_count": merge["count"],
                "size_bytes": merge["size"],
            }

        return [
            WorkflowStep(name="validate", action=validate),
            WorkflowStep(name="merge", action=merge, depends_on=["validate"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["merge"]),
        ]


# ==========================================================
# PDF Extract
# ==========================================================

class PDFExtractInput(BaseModel):
    pdf: str = Field(description="输入 PDF")
    pages: list[int] = Field(default=[], description="指定页码 (空=全部)")
    output: str = Field(description="输出 PDF 路径")


class PDFExtractOutput(BaseModel):
    output: str
    extracted_pages: int
    size_bytes: int


class PDFExtractWorkflow(BaseWorkflow):
    name = "pdf_extract"
    description = "PDF 提取页 (pypdf)"
    version = "1.0.0"
    category = "media"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def validate(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not Path(inputs["pdf"]).exists():
                raise OperatorError(
                    f"PDF not found: {inputs['pdf']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {}

        def extract_pages(
            ctx: WorkflowContext,
            validate: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            try:
                from pypdf import PdfWriter, PdfReader
            except ImportError as e:
                raise OperatorError(
                    "pypdf not installed",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                )
            reader = PdfReader(inputs["pdf"])
            total = len(reader.pages)
            pages = inputs["pages"] or list(range(total))
            # 0-indexed
            pages = [p - 1 if p > 0 else p for p in pages]
            pages = [p for p in pages if 0 <= p < total]
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            writer = PdfWriter()
            for p in pages:
                writer.add_page(reader.pages[p])
            with open(output, "wb") as f:
                writer.write(f)
            return {"output": str(output), "count": len(pages), "size": output.stat().st_size}

        def format_output(
            ctx: WorkflowContext,
            extract_pages: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "output": extract_pages["output"],
                "extracted_pages": extract_pages["count"],
                "size_bytes": extract_pages["size"],
            }

        return [
            WorkflowStep(name="validate", action=validate),
            WorkflowStep(name="extract_pages", action=extract_pages, depends_on=["validate"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["extract_pages"]),
        ]


__all__ = ["PDFMergeWorkflow", "PDFExtractWorkflow", "PDFMergeInput", "PDFExtractInput"]
