"""BilibiliVideoWorkflow - B 站视频信息抓取.

数据源: B 站 API (无需登录, 公开视频信息)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class BilibiliInput(BaseModel):
    bvid: str = Field(description="B 站视频 BV 号 (如 BV1xx411c7mD)")
    aid: int = Field(default=0, description="AV 号 (可选)")


class BilibiliOutput(BaseModel):
    bvid: str
    aid: int
    title: str
    desc: str
    duration: int  # 秒
    pubdate: int  # 时间戳
    owner: dict[str, Any]
    stat: dict[str, int]  # 播放/弹幕/评论/收藏
    pic: str


class BilibiliVideoWorkflow(BaseWorkflow):
    name = "bilibili_video"
    description = "B 站视频信息 (公开 API)"
    version = "1.0.0"
    category = "resource"
    stealth = 2
    cache_ttl = 3600
    max_duration = 20.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_view(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            bvid = inputs["bvid"]
            aid = inputs.get("aid", 0)
            # 新 API 优先 bvid
            if bvid:
                url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
            elif aid:
                url = f"https://api.bilibili.com/x/web-interface/view?aid={aid}"
            else:
                raise OperatorError(
                    "Must provide bvid or aid",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "Referer": "https://www.bilibili.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                raise OperatorError(
                    f"Fetch B 站 failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            if data.get("code") != 0:
                raise OperatorError(
                    f"B 站 API error: {data.get('message', data)}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                )
            return data["data"]

        def format_output(
            ctx: WorkflowContext,
            fetch_view: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "bvid": fetch_view.get("bvid", inputs["bvid"]),
                "aid": fetch_view.get("aid", 0),
                "title": fetch_view.get("title", ""),
                "desc": fetch_view.get("desc", ""),
                "duration": fetch_view.get("duration", 0),
                "pubdate": fetch_view.get("pubdate", 0),
                "owner": fetch_view.get("owner", {}),
                "stat": fetch_view.get("stat", {}),
                "pic": fetch_view.get("pic", ""),
            }

        return [
            WorkflowStep(name="fetch_view", action=fetch_view, max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_view"]),
        ]


__all__ = ["BilibiliVideoWorkflow", "BilibiliInput", "BilibiliOutput"]
