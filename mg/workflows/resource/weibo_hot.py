"""WeiboHotWorkflow - 微博热搜榜."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class WeiboHotInput(BaseModel):
    limit: int = Field(default=20, ge=1, le=50, description="返回条数")


class WeiboHotOutput(BaseModel):
    count: int
    items: list[dict[str, Any]]
    source: str = "微博热搜"


class WeiboHotWorkflow(BaseWorkflow):
    name = "weibo_hot"
    description = "微博热搜榜"
    version = "1.0.0"
    category = "resource"
    stealth = 1
    cache_ttl = 300  # 5 分钟
    max_duration = 15.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_hot(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            # 微博公开热搜接口 (无需登录, 但经常变)
            url = "https://weibo.com/ajax/side/hotSearch"
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "Referer": "https://weibo.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                raise OperatorError(
                    f"Fetch 微博热搜 failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return data

        def format_output(
            ctx: WorkflowContext,
            fetch_hot: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            realtime = fetch_hot.get("data", {}).get("realtime", [])
            items = []
            for it in realtime[: inputs["limit"]]:
                items.append({
                    "rank": it.get("rank", 0),
                    "word": it.get("word", ""),
                    "label": it.get("label_name", ""),
                    "num": it.get("num", 0),
                    "url": f"https://s.weibo.com/weibo?q={it.get('word', '')}",
                })
            return {"count": len(items), "items": items}

        return [
            WorkflowStep(name="fetch_hot", action=fetch_hot, max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_hot"]),
        ]


__all__ = ["WeiboHotWorkflow", "WeiboHotInput", "WeiboHotOutput"]
