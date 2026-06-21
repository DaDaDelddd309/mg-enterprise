"""
MG Web搜索工具
使用DuckDuckGo Lite API (免费无key) + 浏览器fallback
"""
import re
import json
import logging
from typing import Dict, Any, Optional, List
from urllib.parse import quote_plus

logger = logging.getLogger("mg.tools.web_search")


def register_tools(agent):
    """注册Web搜索工具到 Agent"""
    from mg.agent import Tool

    agent.register_tool(Tool(
        name="web_search",
        description="搜索互联网获取信息 (DuckDuckGo, 免费无需API key)",
        parameters={
            "query": {"type": "string", "description": "搜索关键词"},
            "max_results": {"type": "integer", "description": "最大结果数 (默认5)", "default": 5},
        },
        function=_search_duckduckgo,
        group="knowledge",
    ))

    agent.register_tool(Tool(
        name="web_fetch",
        description="获取网页内容",
        parameters={
            "url": {"type": "string", "description": "网页URL"},
        },
        function=_fetch_webpage,
        group="knowledge",
    ))


def _search_duckduckgo(query: str, max_results: int = 5) -> str:
    """使用DuckDuckGo Lite API搜索"""
    try:
        import requests

        url = "https://lite.duckduckgo.com/lite/"
        params = {"q": query, "kl": "cn-zh"}

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }

        resp = requests.post(url, data=params, headers=headers, timeout=15)
        resp.raise_for_status()

        # 解析HTML结果 (DuckDuckGo Lite返回HTML)
        results = _parse_ddg_lite(resp.text, max_results)

        if not results:
            return f"搜索 '{query}' 无结果。建议: 尝试更具体的关键词"

        output_lines = [f"搜索 '{query}' 结果:"]
        for i, r in enumerate(results, 1):
            output_lines.append(f"\n{i}. {r['title']}")
            output_lines.append(f"   URL: {r['url']}")
            output_lines.append(f"   摘要: {r['snippet'][:200]}")

        return "\n".join(output_lines)

    except ImportError:
        return "【搜索失败】需要 requests 库, 请安装: pip install requests"
    except Exception as e:
        error_msg = str(e).lower()
        if "connection" in error_msg or "网络" in error_msg:
            return f"【搜索失败 - 网络连接错误】无法连接到 DuckDuckGo。当前网络可能受限，无法执行 web_search。请尝试使用本地工具或检查网络连接。"
        elif "timeout" in error_msg or "timed out" in error_msg:
            return f"【搜索失败 - 超时】搜索 '{query}' 超时。网络可能不稳定，请稍后重试。"
        else:
            return f"【搜索失败】{e}\n提示: 如果网络受限, 可以使用浏览器手动搜索 '{query}'"


def _parse_ddg_lite(html: str, max_results: int = 5) -> List[Dict[str, str]]:
    """解析DuckDuckGo Lite HTML结果"""
    results = []

    # 简单的HTML解析: 提取链接和摘要
    # DuckDuckGo Lite 的结果在 <a class="result-link"> 和 <td class="result-snippet"> 中
    link_pattern = r'<a[^>]*class="result-link"[^>]*href="([^"]*)"[^>]*>(.*?)</a>'
    snippet_pattern = r'<td[^>]*class="result-snippet"[^>]*>(.*?)</td>'

    links = re.findall(link_pattern, html, re.DOTALL)
    snippets = re.findall(snippet_pattern, html, re.DOTALL)

    for i in range(min(len(links), max_results)):
        url = links[i][0]
        title = re.sub(r'<[^>]+>', '', links[i][1]).strip()
        snippet = ""
        if i < len(snippets):
            snippet = re.sub(r'<[^>]+>', '', snippets[i]).strip()

        if url and not url.startswith("/"):
            results.append({"url": url, "title": title, "snippet": snippet})

    return results


def _fetch_webpage(url: str) -> str:
    """获取网页内容"""
    try:
        import requests
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()

        # 简单的HTML→文本转换
        text = re.sub(r'<script[^>]*>.*?</script>', '', resp.text, flags=re.DOTALL)
        text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()

        return text[:5000] if len(text) > 5000 else text

    except ImportError:
        return "需要 requests 库"
    except Exception as e:
        return f"获取网页失败: {e}"
