"""ExchangeRateWorkflow - 中国银行外汇牌价.

数据源: 中国银行公开汇率页面
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ExchangeRateInput(BaseModel):
    currency: str = Field(default="USD", description="币种代码 (USD/EUR/JPY/GBP/HKD/...)")


class ExchangeRateOutput(BaseModel):
    currency: str
    name: str
    buy_rate: float  # 现汇买入价
    sell_rate: float  # 现汇卖出价
    cash_buy: float
    cash_sell: float
    middle_rate: float
    date: str
    source: str = "中国银行"


class ExchangeRateWorkflow(BaseWorkflow):
    name = "exchange_rate"
    description = "中国银行外汇牌价"
    version = "1.0.0"
    category = "query"
    stealth = 0
    cache_ttl = 3600  # 1 小时
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_rates(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            url = "https://www.boc.cn/sourcedb/whpj/"
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Fetch exchange rate failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            # 解析表格 (简化, 真实场景用 BeautifulSoup)
            # 匹配货币行: 货币名称 现汇买入价 现钞买入价 现汇卖出价 ... 中行折算价
            rows = re.findall(
                r'<td[^>]*>([A-Z]{3})</td>.*?'
                r'<td[^>]*>([\d.]+)</td>.*?'  # 现汇买入
                r'<td[^>]*>([\d.]+)</td>.*?'  # 现钞买入
                r'<td[^>]*>([\d.]+)</td>.*?'  # 现汇卖出
                r'<td[^>]*>([\d.]+)</td>.*?'  # 现钞卖出
                r'<td[^>]*>([\d.]+)</td>.*?'  # 中行折算价
                r'<td[^>]*>([\d-]+)</td>',     # 发布时间
                html, re.DOTALL,
            )
            return {"raw_rows": rows, "html_length": len(html)}

        def parse_target(
            ctx: WorkflowContext,
            fetch_rates: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            target = inputs["currency"].upper()
            for row in fetch_rates["raw_rows"]:
                code, buy, cash_buy, sell, cash_sell, middle, date = row
                if code == target:
                    return {
                        "currency": target,
                        "buy_rate": float(buy),
                        "sell_rate": float(sell),
                        "cash_buy": float(cash_buy),
                        "cash_sell": float(cash_sell),
                        "middle_rate": float(middle),
                        "date": date,
                    }
            raise OperatorError(
                f"Currency not found: {target!r}. "
                f"Available: {[r[0] for r in fetch_rates['raw_rows'][:5]]}...",
                code=ErrorCode.WORKFLOW_INVALID_INPUT,
            )

        def format_output(
            ctx: WorkflowContext,
            fetch_rates: dict[str, Any],
            parse_target: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            # 货币名映射
            names = {
                "USD": "美元", "EUR": "欧元", "JPY": "日元", "GBP": "英镑",
                "HKD": "港币", "AUD": "澳元", "CAD": "加元", "CHF": "瑞士法郎",
            }
            return {
                "currency": parse_target["currency"],
                "name": names.get(parse_target["currency"], parse_target["currency"]),
                **parse_target,
            }

        return [
            WorkflowStep(name="fetch_rates", action=fetch_rates, max_retries=2),
            WorkflowStep(name="parse_target", action=parse_target, depends_on=["fetch_rates"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_rates", "parse_target"]),
        ]


__all__ = ["ExchangeRateWorkflow", "ExchangeRateInput", "ExchangeRateOutput"]
