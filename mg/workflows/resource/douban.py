"""DoubanWorkflow - 豆瓣电影/图书/音乐信息."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class DoubanInput(BaseModel):
    type: str = Field(default="movie", description="movie/book/music")
    id: str = Field(description="豆瓣 ID")


class DoubanOutput(BaseModel):
    type: str
    id: str
    title: str
    rating: float
    rating_count: int
    summary: str
    info: dict[str, Any]
    source: str = "豆瓣"


class DoubanWorkflow(BaseWorkflow):
    name = "douban"
    description = "豆瓣条目信息"
    version = "1.0.0"
    category = "resource"
    stealth = 1
    cache_ttl = 86400
    max_duration = 20.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_item(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            t = inputs["type"]
            i = inputs["id"]
            # 豆瓣 API 已关闭, 这里用页面解析
            if t == "movie":
                url = f"https://movie.douban.com/subject/{i}/"
            elif t == "book":
                url = f"https://book.douban.com/subject/{i}/"
            elif t == "music":
                url = f"https://music.douban.com/subject/{i}/"
            else:
                raise OperatorError(
                    f"Unknown type: {t!r}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "Referer": f"https://{t}.douban.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Fetch 豆瓣 failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return {"html": html}

        def parse_item(
            ctx: WorkflowContext,
            fetch_item: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            html = fetch_item["html"]
            title_m = re.search(r'<title>([^<]+)</title>', html)
            title = title_m.group(1).strip() if title_m else "未知"
            # 评分
            rating_m = re.search(
                r'<strong[^>]*class="ll rating_num"[^>]*>([\d.]+)</strong>', html
            )
            rating = float(rating_m.group(1)) if rating_m else 0.0
            # 评价人数
            count_m = re.search(r'<span[^>]*property="v:votes">(\d+)</span>', html)
            count = int(count_m.group(1)) if count_m else 0
            # 简介
            summary_m = re.search(
                r'<div[^>]*class="intro"[^>]*>(.*?)</div>', html, re.DOTALL
            )
            summary = re.sub(r"<[^>]+>", "", summary_m.group(1)).strip() if summary_m else ""
            return {
                "title": title.split("(")[0].strip(),
                "rating": rating,
                "rating_count": count,
                "summary": summary,
            }

        def format_output(
            ctx: WorkflowContext,
            fetch_item: dict[str, Any],
            parse_item: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "type": inputs["type"],
                "id": inputs["id"],
                "title": parse_item["title"],
                "rating": parse_item["rating"],
                "rating_count": parse_item["rating_count"],
                "summary": parse_item["summary"],
                "info": {},
            }

        return [
            WorkflowStep(name="fetch_item", action=fetch_item, max_retries=2),
            WorkflowStep(name="parse_item", action=parse_item, depends_on=["fetch_item"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_item", "parse_item"]),
        ]


__all__ = ["DoubanWorkflow", "DoubanInput", "DoubanOutput"]
