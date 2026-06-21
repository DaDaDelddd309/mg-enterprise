"""DouyinHotWorkflow - 抖音热搜榜."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class DouyinHotInput(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)


class DouyinHotOutput(BaseModel):
    count: int
    items: list[dict[str, Any]]
    source: str = "抖音热搜"


class DouyinHotWorkflow(BaseWorkflow):
    name = "douyin_hot"
    description = "抖音热搜榜"
    version = "1.0.0"
    category = "resource"
    stealth = 1
    cache_ttl = 300
    max_duration = 15.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_hot(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            # 抖音公开热搜 (经常变, 需用 jQuery 解析)
            url = "https://www.douyin.com/aweme/v1/web/hot/search/list/?aid=6383"
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0",
                        "Referer": "https://www.douyin.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                raise OperatorError(
                    f"Fetch 抖音热搜 failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return data

        def format_output(
            ctx: WorkflowContext,
            fetch_hot: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            word_list = fetch_hot.get("data", {}).get("word_list", [])
            items = []
            for i, w in enumerate(word_list[: inputs["limit"]]):
                items.append({
                    "rank": i + 1,
                    "word": w.get("word", ""),
                    "hot_value": w.get("hot_value", 0),
                    "view_count": w.get("view_count", 0),
                })
            return {"count": len(items), "items": items}

        return [
            WorkflowStep(name="fetch_hot", action=fetch_hot, max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_hot"]),
        ]


__all__ = ["DouyinHotWorkflow", "DouyinHotInput", "DouyinHotOutput"]
