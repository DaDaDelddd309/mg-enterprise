"""NewsQueryWorkflow - 百度新闻 RSS.

数据源: http://www.baidu.com/rss/rss.xml (百度新闻 RSS)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class NewsInput(BaseModel):
    category: str = Field(default="热点", description="新闻分类: 热点/财经/科技/体育/娱乐")
    limit: int = Field(default=10, ge=1, le=50, description="返回条数")


class NewsOutput(BaseModel):
    category: str
    count: int
    items: list[dict[str, Any]]
    source: str = "百度新闻 RSS"


class NewsQueryWorkflow(BaseWorkflow):
    name = "news_query"
    description = "百度新闻 RSS 查询"
    version = "1.0.0"
    category = "query"
    stealth = 0
    cache_ttl = 300  # 5 分钟
    max_duration = 20.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_rss(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            # 百度新闻 RSS 不同分类
            cat_map = {
                "热点": "http://www.baidu.com/rss/rss.xml",
                "财经": "https://feed.mix.sina.com.cn/api/2.0/count/news?source=top&cat=finance",  # 备用
                "科技": "https://rsshub.app/36kr/news",  # 备用
                "体育": "http://rss.sina.com.cn/news/marquee/ddt.xml",
                "娱乐": "http://rss.sina.com.cn/news/ent/celebrity.xml",
            }
            url = cat_map.get(inputs["category"], cat_map["热点"])
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    xml = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Fetch news RSS failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return {"xml": xml}

        def parse_rss(
            ctx: WorkflowContext,
            fetch_rss: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            xml = fetch_rss["xml"]
            # 解析 RSS 2.0 格式
            items: list[dict[str, Any]] = []
            item_blocks = re.findall(r"<item[^>]*>(.*?)</item>", xml, re.DOTALL)
            for block in item_blocks[: inputs["limit"] * 2]:
                title_m = re.search(r"<title[^>]*>(.*?)</title>", block, re.DOTALL)
                link_m = re.search(r"<link[^>]*>(.*?)</link>", block, re.DOTALL)
                pub_m = re.search(r"<pubDate[^>]*>(.*?)</pubDate>", block, re.DOTALL)
                desc_m = re.search(r"<description[^>]*>(.*?)</description>", block, re.DOTALL)
                if not title_m:
                    continue
                title = re.sub(r"<!\[CDATA\[|\]\]>", "", title_m.group(1)).strip()
                link = re.sub(r"<!\[CDATA\[|\]\]>", "", link_m.group(1)).strip() if link_m else ""
                pub = pub_m.group(1).strip() if pub_m else ""
                desc = re.sub(r"<!\[CDATA\[|\]\]>", "", desc_m.group(1)).strip() if desc_m else ""
                items.append({
                    "title": title,
                    "link": link,
                    "pub_date": pub,
                    "description": desc[:200],  # 截断
                })
                if len(items) >= inputs["limit"]:
                    break
            return {"items": items}

        def format_output(
            ctx: WorkflowContext,
            fetch_rss: dict[str, Any],
            parse_rss: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "category": inputs["category"],
                "count": len(parse_rss["items"]),
                "items": parse_rss["items"],
            }

        return [
            WorkflowStep(name="fetch_rss", action=fetch_rss, max_retries=2),
            WorkflowStep(name="parse_rss", action=parse_rss, depends_on=["fetch_rss"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_rss", "parse_rss"]),
        ]


__all__ = ["NewsQueryWorkflow", "NewsInput", "NewsOutput"]
