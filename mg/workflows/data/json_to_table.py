"""JSONToTableWorkflow - JSON 数据转表格 (CSV/HTML/Markdown)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class JSONToTableInput(BaseModel):
    json_file: str = Field(description="输入 JSON")
    output: str = Field(description="输出表格文件 (.csv/.html/.md)")
    format: str = Field(default="csv", description="csv/html/markdown")
    root_path: str = Field(default="", description="JSON 中数组的路径 (如 'data.items')")
    limit: int = Field(default=0, description="限制行数 (0=全部)")


class JSONToTableOutput(BaseModel):
    json_file: str
    output: str
    format: str
    rows: int
    size_bytes: int


class JSONToTableWorkflow(BaseWorkflow):
    name = "json_to_table"
    description = "JSON 转表格 (CSV/HTML/Markdown)"
    version = "1.0.0"
    category = "data"
    input_schema = JSONToTableInput
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def load(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            if not Path(inputs["json_file"]).exists():
                raise OperatorError(
                    f"JSON not found: {inputs['json_file']}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            with open(inputs["json_file"], encoding="utf-8") as f:
                data = json.load(f)
            # 提取数组
            if inputs["root_path"]:
                for key in inputs["root_path"].split("."):
                    if isinstance(data, dict):
                        data = data.get(key, [])
                    else:
                        break
            if not isinstance(data, list):
                data = [data]
            return {"data": data}

        def convert(
            ctx: WorkflowContext,
            load: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            data = load["data"]
            if inputs["limit"] > 0:
                data = data[: inputs["limit"]]
            if not data:
                return {"rows": 0, "content": ""}
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            fmt = inputs["format"]
            if fmt == "csv":
                try:
                    import pandas as pd
                    df = pd.json_normalize(data)
                    df.to_csv(output, index=False, encoding="utf-8-sig")
                except ImportError:
                    # 手写 CSV
                    import csv
                    if data and isinstance(data[0], dict):
                        keys = sorted({k for d in data for k in d.keys()})
                        with open(output, "w", newline="", encoding="utf-8-sig") as f:
                            w = csv.DictWriter(f, fieldnames=keys)
                            w.writeheader()
                            w.writerows(data)
            elif fmt == "html":
                try:
                    import pandas as pd
                    df = pd.json_normalize(data)
                    df.to_html(output, index=False, encoding="utf-8")
                except ImportError:
                    # 手写 HTML
                    keys = sorted({k for d in data for k in d.keys()}) if data and isinstance(data[0], dict) else []
                    html = ["<table border='1'>", "<tr>" + "".join(f"<th>{k}</th>" for k in keys) + "</tr>"]
                    for d in data:
                        html.append("<tr>" + "".join(f"<td>{d.get(k, '')}</td>" for k in keys) + "</tr>")
                    html.append("</table>")
                    output.write_text("\n".join(html), encoding="utf-8")
            elif fmt in ("markdown", "md"):
                try:
                    import pandas as pd
                    df = pd.json_normalize(data)
                    output.write_text(df.to_markdown(index=False), encoding="utf-8")
                except ImportError:
                    keys = sorted({k for d in data for k in d.keys()}) if data and isinstance(data[0], dict) else []
                    lines = ["| " + " | ".join(keys) + " |"]
                    lines.append("|" + "|".join(["---"] * len(keys)) + "|")
                    for d in data:
                        lines.append("| " + " | ".join(str(d.get(k, "")) for k in keys) + " |")
                    output.write_text("\n".join(lines), encoding="utf-8")
            else:
                raise OperatorError(
                    f"Unknown format: {fmt!r}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {"rows": len(data), "size": output.stat().st_size}

        def format_output(
            ctx: WorkflowContext,
            load: dict[str, Any],
            convert: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "json_file": inputs["json_file"],
                "output": inputs["output"],
                "format": inputs["format"],
                "rows": convert["rows"],
                "size_bytes": convert["size"],
            }

        return [
            WorkflowStep(name="load", action=load),
            WorkflowStep(name="convert", action=convert, depends_on=["load"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["load", "convert"]),
        ]


__all__ = ["JSONToTableWorkflow", "JSONToTableInput", "JSONToTableOutput"]
