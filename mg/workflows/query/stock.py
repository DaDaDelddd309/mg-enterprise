"""StockQueryWorkflow - A 股股票查询 (东方财富, 公开接口).

数据源: https://push2.eastmoney.com/api/qt/stock/get
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class StockInput(BaseModel):
    code: str = Field(description="股票代码 (如 600519 贵州茅台 / 000001 平安银行)")
    market: str = Field(default="auto", description="市场 (sh=沪 / sz=深 / auto)")


class StockOutput(BaseModel):
    code: str
    name: str
    price: float
    change: float
    change_pct: float
    volume: int
    turnover: float
    high: float
    low: float
    open: float
    prev_close: float
    timestamp: str


class StockQueryWorkflow(BaseWorkflow):
    name = "stock_query"
    description = "A 股实时行情 (东方财富)"
    version = "1.0.0"
    category = "query"
    stealth = 0
    cache_ttl = 10  # 10 秒 (行情变化快)
    max_duration = 15.0

    def define_steps(self) -> list[WorkflowStep]:
        def resolve_market(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            code = inputs["code"]
            market = inputs["market"]
            if market == "auto":
                # 6 开头 = 沪, 0/3 开头 = 深
                if code.startswith("6"):
                    market = "sh"
                elif code.startswith(("0", "3")):
                    market = "sz"
                else:
                    raise OperatorError(
                        f"Cannot auto-detect market for code: {code!r}. Specify sh/sz.",
                        code=ErrorCode.WORKFLOW_INVALID_INPUT,
                    )
            secid = f"{market.upper()}{code}"
            return {"secid": secid, "market": market}

        def fetch_quote(
            ctx: WorkflowContext,
            resolve_market: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            import urllib.request
            secid = resolve_market["secid"]
            url = (
                f"https://push2.eastmoney.com/api/qt/stock/get?"
                f"secid={secid}&fields=f43,f44,f45,f46,f47,f48,f60,f169,f170,"
                f"f171,f168,f50,f167,f117"
            )
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                raise OperatorError(
                    f"Fetch stock failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            if not data or "data" not in data or data["data"] is None:
                raise OperatorError(
                    f"Stock data not found: {secid}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            d = data["data"]
            # 字段映射 (东方财富 f43..f60)
            # f43=当前价(分), f44=最高(分), f45=最低(分), f46=开盘(分), f47=成交量(手),
            # f48=成交额, f60=昨收(分), f169=涨跌额(分), f170=涨跌幅(%), f117=总市值
            return {
                "name": d.get("f58", "未知"),
                "code": str(d.get("f57", "")),
                "price": d.get("f43", 0) / 100.0,
                "high": d.get("f44", 0) / 100.0,
                "low": d.get("f45", 0) / 100.0,
                "open": d.get("f46", 0) / 100.0,
                "volume": d.get("f47", 0),
                "turnover": d.get("f48", 0) / 100.0,
                "prev_close": d.get("f60", 0) / 100.0,
                "change": d.get("f169", 0) / 100.0,
                "change_pct": d.get("f170", 0) / 100.0,
                "timestamp": str(d.get("f86", "")),
            }

        def format_output(
            ctx: WorkflowContext,
            resolve_market: dict[str, Any],
            fetch_quote: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "code": inputs["code"],
                **fetch_quote,
            }

        return [
            WorkflowStep(name="resolve_market", action=resolve_market),
            WorkflowStep(name="fetch_quote", action=fetch_quote, depends_on=["resolve_market"], max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["resolve_market", "fetch_quote"]),
        ]


__all__ = ["StockQueryWorkflow", "StockInput", "StockOutput"]
