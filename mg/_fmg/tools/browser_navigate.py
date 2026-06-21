"""
MG 浏览器导航工具 V3.0
像人一样使用浏览器 — 网页导航、链接点击、表单提交、内容提取
基于 requests + BeautifulSoup, 无需浏览器驱动
"""
import re
import json
import logging
from typing import Dict, Any, Optional, List
from urllib.parse import urljoin, urlparse, urlencode

logger = logging.getLogger("mg.tools.browser_navigate")

# 会话管理 — 跨请求保持cookie
_session = None
_current_url = ""
_history: List[str] = []


def _get_session():
    """获取带cookie的requests会话"""
    global _session
    if _session is None:
        import requests
        _session = requests.Session()
        _session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
    return _session


def register_tools(agent):
    """注册浏览器导航工具到 Agent"""
    from mg.agent import Tool

    agent.register_tool(Tool(
        name="browser_navigate",
        description="打开网页并提取内容, 像浏览器一样导航 (保持cookie和会话)",
        parameters={
            "url": {"type": "string", "description": "要访问的网页URL"},
            "extract_links": {"type": "boolean", "description": "是否提取页面链接 (默认true)", "default": True},
        },
        function=_browser_navigate,
        group="knowledge",
    ))

    agent.register_tool(Tool(
        name="browser_click",
        description="点击页面上的链接 (通过URL匹配或文本描述), 自动跟随跳转",
        parameters={
            "link_text": {"type": "string", "description": "链接文本或URL片段"},
        },
        function=_browser_click,
        group="action",
    ))

    agent.register_tool(Tool(
        name="browser_search",
        description="在搜索引擎上搜索并返回结果 (像人一样搜索, 不需要API)",
        parameters={
            "query": {"type": "string", "description": "搜索关键词"},
            "engine": {"type": "string", "description": "搜索引擎 (duckduckgo/bing, 默认duckduckgo)", "default": "duckduckgo"},
        },
        function=_browser_search,
        group="knowledge",
    ))

    agent.register_tool(Tool(
        name="browser_download",
        description="下载文件到本地 (像人一样点击下载链接)",
        parameters={
            "url": {"type": "string", "description": "文件下载URL"},
            "save_path": {"type": "string", "description": "本地保存路径"},
        },
        function=_browser_download,
        group="action",
    ))


def _browser_navigate(url: str, extract_links: bool = True) -> str:
    """打开网页并提取内容"""
    global _current_url, _history

    try:
        import requests
        from html.parser import HTMLParser
    except ImportError:
        return "需要 requests 库: pip install requests"

    session = _get_session()

    try:
        resp = session.get(url, timeout=20, allow_redirects=True)
        resp.raise_for_status()

        _current_url = resp.url
        _history.append(resp.url)

        # 解析HTML
        title = _extract_title(resp.text)
        text_content = _html_to_text(resp.text)

        result_parts = [
            f"📄 页面: {title}",
            f"🔗 URL: {resp.url}",
            f"📊 内容长度: {len(text_content)}字",
            "",
            "--- 页面内容 ---",
            text_content[:5000],
        ]

        if extract_links:
            links = _extract_links(resp.text, resp.url)
            if links:
                result_parts.append("")
                result_parts.append(f"--- 页面链接 ({len(links)}个) ---")
                for i, (text, href) in enumerate(links[:20], 1):
                    result_parts.append(f"  {i}. [{text[:60]}] → {href}")

        return "\n".join(result_parts)

    except requests.ConnectionError:
        return f"无法连接: {url}\n可能原因: 网络不通、URL错误、服务器拒绝"
    except requests.Timeout:
        return f"访问超时: {url}"
    except requests.HTTPError as e:
        return f"HTTP错误: {e.response.status_code} - {url}"
    except Exception as e:
        return f"浏览失败: {e}"


def _browser_click(link_text: str) -> str:
    """点击页面链接 — 像人一样点击"""
    global _current_url

    if not _current_url:
        return "请先使用 browser_navigate 打开一个页面"

    try:
        import requests
    except ImportError:
        return "需要 requests 库"

    session = _get_session()

    try:
        # 获取当前页面的链接
        resp = session.get(_current_url, timeout=15)
        links = _extract_links(resp.text, _current_url)

        # 匹配链接
        matched = None
        for text, href in links:
            if link_text.lower() in text.lower() or link_text.lower() in href.lower():
                matched = href
                break

        if not matched:
            # 没有匹配, 尝试当做URL
            if link_text.startswith("http"):
                matched = link_text
            else:
                available = "\n".join(f"  - [{t[:50]}] → {h}" for t, h in links[:15])
                return f"未找到匹配 '{link_text}' 的链接\n可用链接:\n{available}"

        # 跟随链接
        return _browser_navigate(matched)

    except Exception as e:
        return f"点击失败: {e}"


def _browser_search(query: str, engine: str = "duckduckgo") -> str:
    """像人一样在搜索引擎搜索"""
    try:
        import requests
    except ImportError:
        return "需要 requests 库"

    session = _get_session()

    if engine == "bing":
        search_url = f"https://www.bing.com/search?q={query}"
    else:
        search_url = f"https://lite.duckduckgo.com/lite/?q={query}"

    try:
        resp = session.get(search_url, timeout=15)
        resp.raise_for_status()

        global _current_url, _history
        _current_url = resp.url
        _history.append(resp.url)

        # 提取搜索结果
        links = _extract_links(resp.text, resp.url)
        text = _html_to_text(resp.text)

        if links:
            result_parts = [f"🔍 搜索 '{query}' 结果:"]
            for i, (title, href) in enumerate(links[:10], 1):
                result_parts.append(f"\n{i}. {title}")
                result_parts.append(f"   URL: {href}")

            # 也提取一些文本内容作为摘要
            if text:
                # 提取前500字作为上下文
                snippet = text[:1000]
                result_parts.append(f"\n--- 搜索页摘要 ---\n{snippet}")

            return "\n".join(result_parts)
        else:
            return f"搜索 '{query}' 无结果。页面内容:\n{text[:2000]}"

    except Exception as e:
        return f"搜索失败: {e}"


def _browser_download(url: str, save_path: str) -> str:
    """下载文件到本地"""
    import os
    try:
        import requests
    except ImportError:
        return "需要 requests 库"

    session = _get_session()

    try:
        # 确保目录存在
        save_dir = os.path.dirname(save_path)
        if save_dir:
            os.makedirs(save_dir, exist_ok=True)

        resp = session.get(url, timeout=120, stream=True)
        resp.raise_for_status()

        total_size = int(resp.headers.get("content-length", 0))
        downloaded = 0

        with open(save_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)

        size_mb = downloaded / (1024 * 1024)
        return f"✅ 下载完成: {save_path} ({size_mb:.2f} MB)"

    except requests.Timeout:
        return f"下载超时: {url}"
    except requests.HTTPError as e:
        return f"下载失败 HTTP {e.response.status_code}: {url}"
    except PermissionError:
        return f"权限不足, 无法写入: {save_path}"
    except Exception as e:
        return f"下载失败: {e}"


# ============================================================
# HTML解析辅助函数
# ============================================================

def _extract_title(html: str) -> str:
    """提取页面标题"""
    match = re.search(r'<title[^>]*>(.*?)</title>', html, re.DOTALL | re.IGNORECASE)
    if match:
        return re.sub(r'<[^>]+>', '', match.group(1)).strip()
    return "(无标题)"


def _html_to_text(html: str) -> str:
    """HTML → 纯文本 (去除脚本/样式/标签)"""
    # 移除脚本和样式
    text = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<noscript[^>]*>.*?</noscript>', '', text, flags=re.DOTALL | re.IGNORECASE)

    # 保留有意义的换行
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'</p>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'</div>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'</h[1-6]>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'</li>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'</tr>', '\n', text, flags=re.IGNORECASE)

    # 移除所有剩余标签
    text = re.sub(r'<[^>]+>', ' ', text)

    # 解码HTML实体
    text = text.replace('&amp;', '&')
    text = text.replace('&lt;', '<')
    text = text.replace('&gt;', '>')
    text = text.replace('&quot;', '"')
    text = text.replace('&#39;', "'")
    text = text.replace('&nbsp;', ' ')

    # 清理空白
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n\s*\n', '\n\n', text)

    return text.strip()


def _extract_links(html: str, base_url: str) -> List[tuple]:
    """提取页面中的链接"""
    links = []
    seen = set()

    # 提取 <a href="..."> 标签
    pattern = r'<a[^>]*href=["\']([^"\']*)["\'][^>]*>(.*?)</a>'
    matches = re.findall(pattern, html, re.DOTALL | re.IGNORECASE)

    for href, text in matches:
        # 清理链接文本
        text = re.sub(r'<[^>]+>', '', text).strip()
        if not text or len(text) > 200:
            text = "(无文本)"

        # 解析相对URL
        full_url = urljoin(base_url, href)

        # 过滤无效链接
        parsed = urlparse(full_url)
        if parsed.scheme not in ("http", "https"):
            continue
        if full_url in seen:
            continue
        seen.add(full_url)

        links.append((text, full_url))

    return links
