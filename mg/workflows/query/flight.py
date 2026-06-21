"""FlightQueryWorkflow - 航班查询 (携程公开页).

stealth=2: 反爬中等,需要 User-Agent + Cookie
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class FlightInput(BaseModel):
    origin: str = Field(description="出发城市 (如 BJS / 上海)")
    dest: str = Field(description="到达城市 (如 SHA / 北京)")
    date: str = Field(description="出发日期 (YYYY-MM-DD)")


class FlightOutput(BaseModel):
    origin: str
    dest: str
    date: str
    flights: list[dict[str, Any]]
    source: str = "携程 (公开页, 仅供参考)"


class FlightQueryWorkflow(BaseWorkflow):
    name = "flight_query"
    description = "航班查询 (携程公开页)"
    version = "1.0.0"
    category = "query"
    stealth = 2
    cache_ttl = 1800
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_flights(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            import urllib.parse
            # 携程公开搜索 URL (简化)
            params = {
                "DCity1": inputs["origin"],
                "ACity1": inputs["dest"],
                "DDate1": inputs["date"],
            }
            url = "https://flights.ctrip.com/online/list/oneway-" + urllib.parse.urlencode(params)
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                        "Referer": "https://flights.ctrip.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Fetch flight failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return {"html": html, "url": url}

        def parse_flights(
            ctx: WorkflowContext,
            fetch_flights: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            html = fetch_flights["html"]
            # 携程页面通常用 JS 渲染, 纯 HTML 难以解析完整数据
            # 这里简单提取航班号 + 价格片段
            flights: list[dict[str, Any]] = []
            # 尝试匹配航班号 (2字母+数字)
            flight_nos = re.findall(r'([A-Z]{2}\d{3,4})', html)
            prices = re.findall(r'¥(\d{2,5})', html)
            # 简单配对
            for i, fn in enumerate(flight_nos[:20]):
                p = int(prices[i]) if i < len(prices) else 0
                flights.append({
                    "flight_no": fn,
                    "price": p,
                    "currency": "CNY",
                })
            return {"flights": flights}

        def format_output(
            ctx: WorkflowContext,
            fetch_flights: dict[str, Any],
            parse_flights: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "origin": inputs["origin"],
                "dest": inputs["dest"],
                "date": inputs["date"],
                "flights": parse_flights["flights"],
            }

        return [
            WorkflowStep(name="fetch_flights", action=fetch_flights, max_retries=2),
            WorkflowStep(name="parse_flights", action=parse_flights, depends_on=["fetch_flights"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_flights", "parse_flights"]),
        ]


__all__ = ["FlightQueryWorkflow", "FlightInput", "FlightOutput"]
