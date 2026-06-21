"""CSVMergeWorkflow - CSV 合并 (多文件 → 一个)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import csv
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class CSVMergeInput(BaseModel):
    inputs: list[str] = Field(description="输入 CSV 列表")
    output: str = Field(description="输出 CSV")
    dedupe: bool = Field(default=False, description="按所有列去重")


class CSVMergeOutput(BaseModel):
    output: str
    total_rows: int
    unique_rows: int
    input_count: int
    size_bytes: int


class CSVMergeWorkflow(BaseWorkflow):
    name = "csv_merge"
    description = "CSV 合并 + 去重"
    version = "1.0.0"
    category = "data"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def validate(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not inputs["inputs"]:
                raise OperatorError("inputs cannot be empty", code=ErrorCode.WORKFLOW_INVALID_INPUT)
            for p in inputs["inputs"]:
                if not Path(p).exists():
                    raise OperatorError(
                        f"CSV not found: {p}",
                        code=ErrorCode.WORKFLOW_INVALID_INPUT,
                    )
            return {}

        def read_all(
            ctx: WorkflowContext,
            validate: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            all_rows: list[dict[str, str]] = []
            fieldnames: list[str] = []
            for path in inputs["inputs"]:
                with open(path, encoding="utf-8-sig", newline="") as f:
                    reader = csv.DictReader(f)
                    if not fieldnames and reader.fieldnames:
                        fieldnames = list(reader.fieldnames)
                    for row in reader:
                        all_rows.append(row)
            return {"rows": all_rows, "fieldnames": fieldnames}

        def merge(
            ctx: WorkflowContext,
            read_all: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            rows = read_all["rows"]
            fieldnames = read_all["fieldnames"]
            unique_count = len(rows)
            if inputs["dedupe"]:
                seen = set()
                unique = []
                for r in rows:
                    key = tuple(sorted(r.items()))
                    if key not in seen:
                        seen.add(key)
                        unique.append(r)
                rows = unique
                unique_count = len(rows)
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            with open(output, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
            return {
                "total": len(read_all["rows"]),
                "unique": unique_count,
                "size": output.stat().st_size,
            }

        def format_output(
            ctx: WorkflowContext,
            merge: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "output": inputs["output"],
                "total_rows": merge["total"],
                "unique_rows": merge["unique"],
                "input_count": len(inputs["inputs"]),
                "size_bytes": merge["size"],
            }

        return [
            WorkflowStep(name="validate", action=validate),
            WorkflowStep(name="read_all", action=read_all, depends_on=["validate"]),
            WorkflowStep(name="merge", action=merge, depends_on=["read_all"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["merge"]),
        ]


__all__ = ["CSVMergeWorkflow", "CSVMergeInput", "CSVMergeOutput"]
