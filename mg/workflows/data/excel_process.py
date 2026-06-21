"""ExcelProcessWorkflow - Excel 处理 (openpyxl)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ExcelProcessInput(BaseModel):
    excel: str = Field(description="输入 Excel")
    output: str = Field(description="输出 Excel")
    sheet: str = Field(default="", description="Sheet 名 (空=当前活跃)")
    operation: str = Field(default="summary", description="summary/clean/format")
    fill_value: Any = Field(default=None, description="clean 操作的填充值")


class ExcelProcessOutput(BaseModel):
    output: str
    rows: int
    cols: int
    size_bytes: int


class ExcelProcessWorkflow(BaseWorkflow):
    name = "excel_process"
    description = "Excel 处理 (openpyxl)"
    version = "1.0.0"
    category = "data"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def load(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            try:
                from openpyxl import load_workbook
            except ImportError as e:
                raise OperatorError(
                    "openpyxl not installed",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                )
            if not Path(inputs["excel"]).exists():
                raise OperatorError(
                    f"Excel not found: {inputs['excel']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            wb = load_workbook(inputs["excel"])
            ws = wb[inputs["sheet"]] if inputs["sheet"] else wb.active
            return {"wb": wb, "ws": ws}

        def process(
            ctx: WorkflowContext,
            load: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            ws = load["ws"]
            op = inputs["operation"]
            if op == "summary":
                rows = list(ws.iter_rows(values_only=True))
                row_count = len(rows)
                col_count = len(rows[0]) if rows else 0
            elif op == "clean":
                # 填充 None
                for row in ws.iter_rows():
                    for cell in row:
                        if cell.value is None:
                            cell.value = inputs["fill_value"]
                rows = list(ws.iter_rows(values_only=True))
                row_count = len(rows)
                col_count = len(rows[0]) if rows else 0
            elif op == "format":
                # 加粗首行
                from openpyxl.styles import Font
                for cell in ws[1]:
                    cell.font = Font(bold=True)
                rows = list(ws.iter_rows(values_only=True))
                row_count = len(rows)
                col_count = len(rows[0]) if rows else 0
            else:
                raise OperatorError(
                    f"Unknown operation: {op!r}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            load["wb"].save(str(output))
            return {"output": str(output), "rows": row_count, "cols": col_count, "size": output.stat().st_size}

        def format_output(
            ctx: WorkflowContext,
            process: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "output": process["output"],
                "rows": process["rows"],
                "cols": process["cols"],
                "size_bytes": process["size"],
            }

        return [
            WorkflowStep(name="load", action=load),
            WorkflowStep(name="process", action=process, depends_on=["load"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["process"]),
        ]


__all__ = ["ExcelProcessWorkflow", "ExcelProcessInput", "ExcelProcessOutput"]
