"""CSVStatsWorkflow - CSV 统计 (pandas)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class CSVStatsInput(BaseModel):
    csv: str = Field(description="CSV 文件路径")
    columns: list[str] = Field(default=[], description="指定列 (空=全部)")
    include_corr: bool = Field(default=True, description="是否包含相关矩阵")


class CSVStatsOutput(BaseModel):
    csv: str
    rows: int
    cols: int
    column_names: list[str]
    dtypes: dict[str, str]
    numeric_summary: dict[str, dict[str, Any]]
    missing: dict[str, int]
    correlation: dict[str, dict[str, float]] = Field(default_factory=dict)


class CSVStatsWorkflow(BaseWorkflow):
    name = "csv_stats"
    description = "CSV 统计分析"
    version = "1.0.0"
    category = "data"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def load(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            try:
                import pandas as pd
            except ImportError as e:
                raise OperatorError(
                    "pandas not installed",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                )
            if not Path(inputs["csv"]).exists():
                raise OperatorError(
                    f"CSV not found: {inputs['csv']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            df = pd.read_csv(inputs["csv"])
            return {"df": df, "pd": pd}

        def summarize(
            ctx: WorkflowContext,
            load: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            df = load["df"]
            pd = load["pd"]
            cols = inputs["columns"] or list(df.columns)
            # 数值列
            numeric = df[cols].select_dtypes(include="number")
            # 统计
            desc = numeric.describe().to_dict() if not numeric.empty else {}
            # 相关矩阵
            corr = {}
            if inputs["include_corr"] and not numeric.empty and len(numeric.columns) > 1:
                corr = numeric.corr().round(3).to_dict()
            return {
                "row_count": len(df),
                "col_count": len(df.columns),
                "columns": list(df.columns),
                "dtypes": {c: str(t) for c, t in df.dtypes.items()},
                "summary": {k: {kk: (None if pd.isna(vv) else vv) for kk, vv in v.items()} for k, v in desc.items()},
                "missing": {c: int(df[c].isna().sum()) for c in df.columns},
                "corr": corr,
            }

        def format_output(
            ctx: WorkflowContext,
            load: dict[str, Any],
            summarize: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "csv": inputs["csv"],
                "rows": summarize["row_count"],
                "cols": summarize["col_count"],
                "column_names": summarize["columns"],
                "dtypes": summarize["dtypes"],
                "numeric_summary": summarize["summary"],
                "missing": summarize["missing"],
                "correlation": summarize["corr"],
            }

        return [
            WorkflowStep(name="load", action=load),
            WorkflowStep(name="summarize", action=summarize, depends_on=["load"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["load", "summarize"]),
        ]


__all__ = ["CSVStatsWorkflow", "CSVStatsInput", "CSVStatsOutput"]
