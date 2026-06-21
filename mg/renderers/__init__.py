"""MG Renderer - 统一输出渲染.

支持格式:
    - rich: 终端 (rich.console)
    - markdown: .md
    - html: .html (jinja2 + 自定义 CSS)
    - json: .json
    - text: 纯文本
    - map: 地图 (Leaflet + OSM, 离线, 无 API key)
"""

# noqa: A-G01 (god module by design)


from mg.renderers.base import BaseRenderer, RenderContext
from mg.renderers.rich_renderer import RichRenderer
from mg.renderers.markdown_renderer import MarkdownRenderer
from mg.renderers.html_renderer import HTMLRenderer
from mg.renderers.json_renderer import JSONRenderer
from mg.renderers.map_renderer import MapRenderer
from mg.renderers.text_renderer import TextRenderer
from mg.renderers.dispatcher import render, save

__all__ = [
    "BaseRenderer",
    "RenderContext",
    "RichRenderer",
    "MarkdownRenderer",
    "HTMLRenderer",
    "JSONRenderer",
    "MapRenderer",
    "TextRenderer",
    "render",
    "save",
]
