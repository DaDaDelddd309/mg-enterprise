"""XiaohongshuWorkflow - 小红书笔记抓取.

stealth=3: 小红书反爬严, 需 cookie + 签名.
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class XiaohongshuInput(BaseModel):
    url: str = Field(description="小红书分享链接 / explore URL")
    cookie: str = Field(default="", description="登录 cookie (必需)")


class XiaohongshuOutput(BaseModel):
    url: str
    title: str
    desc: str
    note_id: str
    images: list[str]
    tags: list[str]
    source: str = "小红书 (需 cookie + 签名, stealth=3)"


class XiaohongshuWorkflow(BaseWorkflow):
    name = "xiaohongshu"
    description = "小红书笔记抓取 (stealth=3)"
    version = "1.0.0"
    category = "resource"
    stealth = 3
    cache_ttl = 86400
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def extract_note_id(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            url = inputs["url"]
            # /explore/{note_id} 或 /discovery/item/{note_id}
            m = re.search(r"/(explore|discovery/item)/([a-f0-9]+)", url)
            if not m:
                raise OperatorError(
                    f"Cannot extract note_id from URL: {url!r}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {"note_id": m.group(2)}

        def fetch_note(
            ctx: WorkflowContext,
            extract_note_id: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            import urllib.request
            note_id = extract_note_id["note_id"]
            cookie = inputs.get("cookie", "")
            if not cookie:
                raise OperatorError(
                    "XiaoHongShu requires login cookie (stealth=3)",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            # 实际 API 需要 X-S + X-T 签名 (反爬), 这里仅示意
            url = f"https://www.xiaohongshu.com/api/sns/web/v1/feed?note_id={note_id}"
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0",
                        "Cookie": cookie,
                        "Referer": "https://www.xiaohongshu.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                raise OperatorError(
                    f"Fetch XiaoHongShu failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return data

        def format_output(
            ctx: WorkflowContext,
            extract_note_id: dict[str, Any],
            fetch_note: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            # 实际数据提取取决于 API 响应结构
            return {
                "url": inputs["url"],
                "title": fetch_note.get("title", ""),
                "desc": fetch_note.get("desc", ""),
                "note_id": extract_note_id["note_id"],
                "images": fetch_note.get("images", []),
                "tags": fetch_note.get("tags", []),
            }

        return [
            WorkflowStep(name="extract_note_id", action=extract_note_id),
            WorkflowStep(name="fetch_note", action=fetch_note, depends_on=["extract_note_id"], max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["extract_note_id", "fetch_note"]),
        ]


__all__ = ["XiaohongshuWorkflow", "XiaohongshuInput", "XiaohongshuOutput"]
