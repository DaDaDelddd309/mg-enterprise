"""WechatArticleWorkflow - 微信公众号文章抓取.

stealth=3: 微信公众号反爬极严, 这里提供入口框架.
真实实现需要: cookie 登录 + 代理 IP + 浏览器自动化.
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class WechatArticleInput(BaseModel):
    url: str = Field(description="微信文章 URL (mp.weixin.qq.com/s/...)")


class WechatArticleOutput(BaseModel):
    url: str
    title: str
    author: str
    publish_time: str
    content_html: str
    content_text: str
    images: list[str]
    source: str = "微信公众号 (需 cookie/stealth)"


class WechatArticleWorkflow(BaseWorkflow):
    name = "wechat_article"
    description = "微信公众号文章抓取 (stealth=3)"
    version = "1.0.0"
    category = "resource"
    stealth = 3
    cache_ttl = 86400
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_article(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            url = inputs["url"]
            if not re.match(r"^https?://mp\.weixin\.qq\.com/s", url):
                raise OperatorError(
                    f"Invalid WeChat URL: {url!r}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            # 微信需要特殊 header, 否则返回 "环境异常" 页面
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 "
                                      "MicroMessenger/8.0.49",
                        "Referer": "https://mp.weixin.qq.com/",
                        "Accept": "text/html,application/xhtml+xml",
                    },
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Fetch WeChat article failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            # 提取
            title_m = re.search(r'<meta property="og:title" content="([^"]+)"', html)
            title = title_m.group(1) if title_m else "未知标题"
            author_m = re.search(r'<meta name="author" content="([^"]+)"', html)
            author = author_m.group(1) if author_m else ""
            # 内容在 <div id="js_content"> 里
            content_m = re.search(
                r'<div[^>]*id="js_content"[^>]*>(.*?)</div>\s*</div>\s*</div>',
                html, re.DOTALL,
            )
            content_html = content_m.group(1) if content_m else ""
            # 去标签
            content_text = re.sub(r"<[^>]+>", "", content_html).strip()
            # 提取图片
            images = re.findall(r'data-src="([^"]+)"', content_html) or \
                     re.findall(r'<img[^>]+src="([^"]+)"', content_html)
            return {
                "title": title, "author": author,
                "content_html": content_html, "content_text": content_text,
                "images": images,
                "raw_html_length": len(html),
            }

        def format_output(
            ctx: WorkflowContext,
            fetch_article: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "url": inputs["url"],
                "title": fetch_article["title"],
                "author": fetch_article["author"],
                "publish_time": "",
                "content_html": fetch_article["content_html"],
                "content_text": fetch_article["content_text"],
                "images": fetch_article["images"],
            }

        return [
            WorkflowStep(name="fetch_article", action=fetch_article, max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_article"]),
        ]


__all__ = ["WechatArticleWorkflow", "WechatArticleInput", "WechatArticleOutput"]
