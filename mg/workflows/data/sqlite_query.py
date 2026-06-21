"""SQLiteQueryWorkflow - SQLite 查询."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class SQLiteQueryInput(BaseModel):
    db: str = Field(description="SQLite 数据库路径")
    query: str = Field(description="SQL 查询")
    params: list[Any] = Field(default_factory=list, description="参数化参数")
    output: str = Field(default="", description="输出 CSV 路径 (空=不导出)")


class SQLiteQueryOutput(BaseModel):
    db: str
    rows: int
    columns: list[str]
    data: list[list[Any]]
    csv_output: str = ""


class SQLiteQueryWorkflow(BaseWorkflow):
    name = "sqlite_query"
    description = "SQLite 查询 + CSV 导出"
    version = "1.0.0"
    category = "data"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def execute(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not Path(inputs["db"]).exists():
                raise OperatorError(
                    f"DB not found: {inputs['db']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            try:
                conn = sqlite3.connect(inputs["db"])
                cur = conn.cursor()
                cur.execute(inputs["query"], inputs.get("params", []))
                columns = [d[0] for d in cur.description] if cur.description else []
                rows = cur.fetchall()
                conn.close()
            except sqlite3.Error as e:
                raise OperatorError(
                    f"SQL error: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                )
            return {"columns": columns, "rows": rows}

        def export_csv(
            ctx: WorkflowContext,
            execute: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            if not inputs.get("output"):
                return {"csv_output": ""}
            import csv
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            with open(output, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(execute["columns"])
                writer.writerows(execute["rows"])
            return {"csv_output": str(output)}

        def format_output(
            ctx: WorkflowContext,
            execute: dict[str, Any],
            export_csv: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "db": inputs["db"],
                "rows": len(execute["rows"]),
                "columns": execute["columns"],
                "data": [list(r) for r in execute["rows"]],
                "csv_output": export_csv["csv_output"],
            }

        return [
            WorkflowStep(name="execute", action=execute),
            WorkflowStep(name="export_csv", action=export_csv, depends_on=["execute"], critical=False),
            WorkflowStep(name="format_output", action=format_output, depends_on=["execute", "export_csv"]),
        ]


__all__ = ["SQLiteQueryWorkflow", "SQLiteQueryInput", "SQLiteQueryOutput"]
