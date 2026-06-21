"""WechatMpListWorkflow - 微信公众号列表 (搜狗微信搜索)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class WechatMpListInput(BaseModel):
    query: str = Field(description="搜索关键词")
    page: int = Field(default=1, ge=1, le=10)


class WechatMpListOutput(BaseModel):
    query: str
    count: int
    items: list[dict[str, Any]]
    source: str = "搜狗微信 (stealth=3)"


class WechatMpListWorkflow(BaseWorkflow):
    name = "wechat_mp_list"
    description = "微信公众号搜索 (搜狗微信, stealth=3)"
    version = "1.0.0"
    category = "resource"
    stealth = 3
    cache_ttl = 3600
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def search(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            import urllib.parse
            url = f"https://weixin.sogou.com/weixin?query={urllib.parse.quote(inputs['query'])}&type=2&page={inputs['page']}"
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "Referer": "https://weixin.sogou.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Search 搜狗微信 failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return {"html": html}

        def parse_results(
            ctx: WorkflowContext,
            search: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            html = search["html"]
            items: list[dict[str, Any]] = []
            # 简化: 提取公众号名 + 简介
            # 实际是 <li class="wx-rb">
            blocks = re.findall(
                r'<li class="wx-rb">.*?<a[^>]*>([^<]+)</a>.*?<p class="txt-info">([^<]+)</p>',
                html, re.DOTALL,
            )
            for name, desc in blocks[:10]:
                items.append({
                    "name": re.sub(r"<[^>]+>", "", name).strip(),
                    "desc": re.sub(r"<[^>]+>", "", desc).strip()[:200],
                })
            return {"items": items}

        def format_output(
            ctx: WorkflowContext,
            search: dict[str, Any],
            parse_results: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "query": inputs["query"],
                "count": len(parse_results["items"]),
                "items": parse_results["items"],
            }

        return [
            WorkflowStep(name="search", action=search, max_retries=2),
            WorkflowStep(name="parse_results", action=parse_results, depends_on=["search"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["search", "parse_results"]),
        ]


__all__ = ["WechatMpListWorkflow", "WechatMpListInput", "WechatMpListOutput"]
