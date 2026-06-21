"""DouyinWorkflow - 抖音视频信息 (stealth=3, 需 cookie + 签名)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class DouyinInput(BaseModel):
    url: str = Field(description="抖音分享链接 (如 https://v.douyin.com/xxx)")
    cookie: str = Field(default="", description="登录 cookie")


class DouyinOutput(BaseModel):
    url: str
    video_id: str
    title: str
    author: str
    play_count: int
    like_count: int
    comment_count: int
    share_count: int
    source: str = "抖音 (stealth=3, 需 cookie+签名)"


class DouyinWorkflow(BaseWorkflow):
    name = "douyin"
    description = "抖音视频抓取 (stealth=3)"
    version = "1.0.0"
    category = "resource"
    stealth = 3
    cache_ttl = 86400
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def extract_video_id(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            url = inputs["url"]
            # 短链 https://v.douyin.com/xxxxx/ 解析后才有真实 ID
            # 完整链接: https://www.douyin.com/video/{video_id}
            m = re.search(r"/video/(\d+)", url)
            if m:
                return {"video_id": m.group(1), "raw_url": url}
            # 短链: 需要访问重定向
            import urllib.request
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0"}, method="HEAD",
                )
                # 不实际 follow redirect, 简化处理
                return {"video_id": "", "raw_url": url, "needs_redirect": True}
            except Exception:
                return {"video_id": "", "raw_url": url}

        def fetch_video(
            ctx: WorkflowContext,
            extract_video_id: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            video_id = extract_video_id.get("video_id", "")
            cookie = inputs.get("cookie", "")
            if not cookie or not video_id:
                raise OperatorError(
                    "Douyin requires video_id and login cookie (stealth=3)",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            import urllib.request
            # 实际需要 X-Bogus 签名, 这里仅示意
            url = f"https://www.douyin.com/aweme/v1/web/aweme/detail/?aweme_id={video_id}"
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0",
                        "Cookie": cookie,
                        "Referer": "https://www.douyin.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                raise OperatorError(
                    f"Fetch Douyin failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return data

        def format_output(
            ctx: WorkflowContext,
            extract_video_id: dict[str, Any],
            fetch_video: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            aweme = fetch_video.get("aweme_detail", {})
            stats = aweme.get("statistics", {})
            return {
                "url": inputs["url"],
                "video_id": extract_video_id.get("video_id", ""),
                "title": aweme.get("desc", ""),
                "author": (aweme.get("author") or {}).get("nickname", ""),
                "play_count": stats.get("play_count", 0),
                "like_count": stats.get("digg_count", 0),
                "comment_count": stats.get("comment_count", 0),
                "share_count": stats.get("share_count", 0),
            }

        return [
            WorkflowStep(name="extract_video_id", action=extract_video_id),
            WorkflowStep(name="fetch_video", action=fetch_video, depends_on=["extract_video_id"], max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["extract_video_id", "fetch_video"]),
        ]


__all__ = ["DouyinWorkflow", "DouyinInput", "DouyinOutput"]
