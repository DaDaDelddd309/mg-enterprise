"""DataVizWorkflow - 数据可视化 (matplotlib)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class DataVizInput(BaseModel):
    csv: str = Field(description="CSV 文件")
    chart_type: str = Field(default="line", description="line/bar/scatter/hist/pie")
    x: str = Field(default="", description="X 轴列")
    y: str = Field(default="", description="Y 轴列 (hist/pie 可空)")
    output: str = Field(description="输出图片路径 (.png/.jpg/.pdf)")
    title: str = Field(default="")
    width: int = Field(default=10, ge=1)
    height: int = Field(default=6, ge=1)


class DataVizOutput(BaseModel):
    output: str
    chart_type: str
    size_bytes: int


class DataVizWorkflow(BaseWorkflow):
    name = "data_viz"
    description = "数据可视化 (matplotlib)"
    version = "1.0.0"
    category = "data"
    input_schema = DataVizInput
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def plot(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            try:
                import pandas as pd
                import matplotlib
                matplotlib.use("Agg")
                import matplotlib.pyplot as plt
            except ImportError as e:
                raise OperatorError(
                    f"Required libs not installed: {e}",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                )
            if not Path(inputs["csv"]).exists():
                raise OperatorError(
                    f"CSV not found: {inputs['csv']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            df = pd.read_csv(inputs["csv"])
            x = inputs.get("x", "")
            y = inputs.get("y", "")
            ct = inputs["chart_type"]
            fig, ax = plt.subplots(figsize=(inputs["width"], inputs["height"]))
            if inputs.get("title"):
                ax.set_title(inputs["title"])
            try:
                if ct == "line":
                    df.plot(x=x, y=y, ax=ax) if y else df.plot(ax=ax)
                elif ct == "bar":
                    df.plot(x=x, y=y, kind="bar", ax=ax) if y else df.plot(kind="bar", ax=ax)
                elif ct == "scatter":
                    if not (x and y):
                        raise OperatorError("scatter needs x and y", code=ErrorCode.WORKFLOW_INVALID_INPUT)
                    df.plot(x=x, y=y, kind="scatter", ax=ax)
                elif ct == "hist":
                    col = y or x
                    df[col].plot.hist(ax=ax, bins=20)
                elif ct == "pie":
                    col = y or x
                    df[col].value_counts().plot.pie(ax=ax, autopct="%1.1f%%")
                else:
                    raise OperatorError(
                        f"Unknown chart type: {ct!r}",
                        code=ErrorCode.WORKFLOW_INVALID_INPUT,
                    )
            except Exception as e:
                raise OperatorError(
                    f"Plot failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                )
            plt.tight_layout()
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            plt.savefig(str(output), dpi=100, bbox_inches="tight")
            plt.close(fig)
            return {"output": str(output), "size": output.stat().st_size}

        def format_output(
            ctx: WorkflowContext,
            plot: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "output": plot["output"],
                "chart_type": inputs["chart_type"],
                "size_bytes": plot["size"],
            }

        return [
            WorkflowStep(name="plot", action=plot),
            WorkflowStep(name="format_output", action=format_output, depends_on=["plot"]),
        ]


__all__ = ["DataVizWorkflow", "DataVizInput", "DataVizOutput"]
