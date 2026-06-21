"""ZhihuWorkflow - 知乎内容抓取."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class ZhihuInput(BaseModel):
    type: str = Field(default="question", description="question/answer/article")
    id: str = Field(description="问题/回答/文章的 ID")


class ZhihuOutput(BaseModel):
    type: str
    id: str
    title: str
    content: str
    author: str
    voteup_count: int
    comment_count: int
    source: str = "知乎 (公开 API)"


class ZhihuWorkflow(BaseWorkflow):
    name = "zhihu"
    description = "知乎内容抓取"
    version = "1.0.0"
    category = "resource"
    stealth = 2
    cache_ttl = 3600
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_content(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            t = inputs["type"]
            i = inputs["id"]
            if t == "question":
                url = f"https://www.zhihu.com/api/v4/questions/{i}"
            elif t == "answer":
                url = f"https://www.zhihu.com/api/v4/answers/{i}"
            elif t == "article":
                url = f"https://zhuanlan.zhihu.com/api/posts/{i}"
            else:
                raise OperatorError(
                    f"Unknown type: {t!r}. Use question/answer/article.",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "Referer": "https://www.zhihu.com/",
                        "Authorization": "",  # 公开 API 不需要
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                raise OperatorError(
                    f"Fetch 知乎 failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return data

        def format_output(
            ctx: WorkflowContext,
            fetch_content: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            t = inputs["type"]
            d = fetch_content
            if t == "question":
                return {
                    "type": t, "id": inputs["id"],
                    "title": d.get("title", ""),
                    "content": d.get("detail", ""),
                    "author": (d.get("author") or {}).get("name", ""),
                    "voteup_count": d.get("voteup_count", 0),
                    "comment_count": d.get("comment_count", 0),
                }
            elif t == "answer":
                return {
                    "type": t, "id": inputs["id"],
                    "title": d.get("question", {}).get("title", ""),
                    "content": d.get("content", ""),
                    "author": (d.get("author") or {}).get("name", ""),
                    "voteup_count": d.get("voteup_count", 0),
                    "comment_count": d.get("comment_count", 0),
                }
            elif t == "article":
                return {
                    "type": t, "id": inputs["id"],
                    "title": d.get("title", ""),
                    "content": d.get("content", ""),
                    "author": (d.get("author") or {}).get("name", ""),
                    "voteup_count": d.get("voteup_count", 0),
                    "comment_count": d.get("comment_count", 0),
                }
            return {"error": "unknown type"}

        return [
            WorkflowStep(name="fetch_content", action=fetch_content, max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_content"]),
        ]


__all__ = ["ZhihuWorkflow", "ZhihuInput", "ZhihuOutput"]
