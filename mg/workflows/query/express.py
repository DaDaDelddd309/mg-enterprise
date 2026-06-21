"""ExpressQueryWorkflow - 快递查询 (通过 kuaidi100 公开页).

stealth=1: 简单 User-Agent + 速率限制
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ExpressInput(BaseModel):
    nu: str = Field(description="快递单号")
    company: str = Field(default="auto", description="快递公司 (auto=自动识别)")


class ExpressOutput(BaseModel):
    nu: str
    company: str
    status: str  # 在途中/已签收/...
    traces: list[dict[str, Any]]


# 常见快递公司识别
_COMPANY_PATTERNS = {
    "顺丰": re.compile(r"^SF\d+", re.IGNORECASE),
    "圆通": re.compile(r"^YT\d+", re.IGNORECASE),
    "中通": re.compile(r"^ZTO\d+", re.IGNORECASE),
    "申通": re.compile(r"^STO\d+", re.IGNORECASE),
    "韵达": re.compile(r"^YD\d+", re.IGNORECASE),
    "京东": re.compile(r"^JD\w+", re.IGNORECASE),
    "邮政": re.compile(r"^(11|9\d)\d+", re.IGNORECASE),  # 简化
    "百世": re.compile(r"^BS\d+", re.IGNORECASE),
}


class ExpressQueryWorkflow(BaseWorkflow):
    name = "express_query"
    description = "快递查询 (kuaidi100 公开页)"
    version = "1.0.0"
    category = "query"
    stealth = 1
    cache_ttl = 600
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def detect_company(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            nu = inputs["nu"]
            for company, pattern in _COMPANY_PATTERNS.items():
                if pattern.match(nu):
                    return {"company": company, "company_code": company}
            return {"company": "未知", "company_code": "auto"}

        def fetch_traces(
            ctx: WorkflowContext,
            detect_company: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            import urllib.request
            import urllib.parse
            company = detect_company["company"]
            nu = inputs["nu"]
            # kuaidi100 公开查询 URL
            url = f"https://www.kuaidi100.com/query?type={urllib.parse.quote(company)}&postid={urllib.parse.quote(nu)}"
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                        "Referer": "https://www.kuaidi100.com/",
                        "Accept": "application/json, text/plain, */*",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                # 尝试解析 JSON
                try:
                    data = json.loads(raw)
                    return {
                        "status": data.get("state", "未知"),
                        "traces": data.get("data", []),
                        "company_returned": data.get("com", company),
                    }
                except json.JSONDecodeError:
                    # HTML 页面, 简单解析
                    return {
                        "status": "查询接口返回非 JSON (可能需登录或限流)",
                        "traces": [{"raw": raw[:200]}],
                        "company_returned": company,
                    }
            except Exception as e:
                raise OperatorError(
                    f"Fetch express failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )

        def format_output(
            ctx: WorkflowContext,
            detect_company: dict[str, Any],
            fetch_traces: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "nu": inputs["nu"],
                "company": detect_company["company"],
                "status": fetch_traces["status"],
                "traces": fetch_traces["traces"],
            }

        return [
            WorkflowStep(name="detect_company", action=detect_company),
            WorkflowStep(name="fetch_traces", action=fetch_traces, depends_on=["detect_company"], max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["detect_company", "fetch_traces"]),
        ]


__all__ = ["ExpressQueryWorkflow", "ExpressInput", "ExpressOutput"]
