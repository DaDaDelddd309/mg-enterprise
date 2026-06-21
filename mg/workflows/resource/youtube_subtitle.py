"""YouTubeSubtitleWorkflow - YouTube 视频字幕抓取 (stealth=2, 需 IP 稳定).

数据源: youtube.com (字幕) + youtube-transcript-api (备用)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class YouTubeInput(BaseModel):
    video_id: str = Field(description="YouTube video ID (11 chars, 来自 https://youtu.be/xxxx)")
    lang: str = Field(default="zh-Hans,en", description="字幕语言优先级")


class YouTubeOutput(BaseModel):
    video_id: str
    title: str
    subtitles: list[dict[str, Any]]  # [{text, start, duration}]
    source: str = "YouTube (stealth=2)"


class YouTubeSubtitleWorkflow(BaseWorkflow):
    name = "youtube_subtitle"
    description = "YouTube 字幕抓取 (stealth=2)"
    version = "1.0.0"
    category = "resource"
    stealth = 2
    cache_ttl = 86400
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_meta(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            video_id = inputs["video_id"]
            url = f"https://www.youtube.com/watch?v={video_id}"
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Fetch YouTube failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            # 提取标题
            title_m = re.search(r'<meta name="title" content="([^"]+)"', html)
            title = title_m.group(1) if title_m else "未知"
            # 提取字幕 URL (captionTracks)
            caption_m = re.search(
                r'"captionTracks":\s*(\[.*?\])', html, re.DOTALL,
            )
            captions = []
            if caption_m:
                try:
                    raw = caption_m.group(1).replace("&quot;", '"').replace("&amp;", "&")
                    captions = json.loads(raw)
                except json.JSONDecodeError:
                    captions = []
            return {"title": title, "captions": captions, "html_length": len(html)}

        def fetch_subtitles(
            ctx: WorkflowContext,
            fetch_meta: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            captions = fetch_meta["captions"]
            if not captions:
                raise OperatorError(
                    "No subtitles available for this video",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            # 按语言优先级选
            lang_priority = inputs.get("lang", "zh-Hans,en").split(",")
            chosen = None
            for lang in lang_priority:
                lang = lang.strip()
                for c in captions:
                    if c.get("languageCode") == lang:
                        chosen = c
                        break
                if chosen:
                    break
            if not chosen:
                chosen = captions[0]
            base_url = chosen.get("baseUrl", "")
            if not base_url:
                raise OperatorError("Caption URL empty", code=ErrorCode.WORKFLOW_EXECUTION_FAILED)
            import urllib.request
            try:
                req = urllib.request.Request(
                    base_url, headers={"User-Agent": "Mozilla/5.0"},
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Fetch subtitle failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            # 解析 XML (timedtext 格式)
            entries: list[dict[str, Any]] = []
            text_blocks = re.findall(
                r'<text\s+start="([\d.]+)"\s+dur="([\d.]+)"[^>]*>(.*?)</text>',
                raw, re.DOTALL,
            )
            for start, dur, text in text_blocks:
                # 反转义
                text = (text.replace("&amp;", "&")
                            .replace("&lt;", "<")
                            .replace("&gt;", ">")
                            .replace("&#39;", "'")
                            .replace("&quot;", '"'))
                entries.append({
                    "start": float(start),
                    "duration": float(dur),
                    "text": text.strip(),
                })
            return {"entries": entries}

        def format_output(
            ctx: WorkflowContext,
            fetch_meta: dict[str, Any],
            fetch_subtitles: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "video_id": inputs["video_id"],
                "title": fetch_meta["title"],
                "subtitles": fetch_subtitles["entries"],
            }

        return [
            WorkflowStep(name="fetch_meta", action=fetch_meta, max_retries=2),
            WorkflowStep(name="fetch_subtitles", action=fetch_subtitles, depends_on=["fetch_meta"], max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_meta", "fetch_subtitles"]),
        ]


__all__ = ["YouTubeSubtitleWorkflow", "YouTubeInput", "YouTubeOutput"]
