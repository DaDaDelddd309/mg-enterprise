"""Renderer dispatcher - 统一入口."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from typing import Any, Optional

from mg.renderers.base import RenderContext
from mg.renderers.markdown_renderer import MarkdownRenderer
from mg.renderers.html_renderer import HTMLRenderer
from mg.renderers.json_renderer import JSONRenderer
from mg.renderers.text_renderer import TextRenderer
from mg.renderers.rich_renderer import RichRenderer
from mg.renderers.map_renderer import MapRenderer


_RENDERERS = {
    "markdown": MarkdownRenderer,
    "md": MarkdownRenderer,
    "html": HTMLRenderer,
    "json": JSONRenderer,
    "text": TextRenderer,
    "txt": TextRenderer,
    "rich": RichRenderer,
    "map": MapRenderer,
}


def render(
    data: Any,
    format: str = "markdown",
    context: Optional[RenderContext] = None,
) -> str:
    """统一渲染入口."""
    fmt = format.lower()
    cls = _RENDERERS.get(fmt)
    if cls is None:
        return str(data)
    # 兼容 dict context: 转 RenderContext
    if context is not None and not isinstance(context, RenderContext):
        if isinstance(context, dict):
            context = RenderContext(**{k: v for k, v in context.items() if k in RenderContext.__dataclass_fields__})
        else:
            context = RenderContext()
    return cls().render(data, context)


def save(
    data: Any,
    path: str,
    format: str = "auto",
) -> None:
    """保存到文件 (auto = 根据扩展名)."""
    from pathlib import Path
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fmt = format
    if fmt == "auto":
        ext_map = {
            ".md": "markdown", ".html": "html", ".htm": "html",
            ".json": "json", ".txt": "text", ".map.html": "map",
        }
        # 优先匹配 .map.html
        name = p.name.lower()
        if name.endswith(".map.html"):
            fmt = "map"
        else:
            fmt = ext_map.get(p.suffix.lower(), "markdown")
    content = render(data, fmt)
    p.write_text(content, encoding="utf-8")


__all__ = ["render", "save"]
