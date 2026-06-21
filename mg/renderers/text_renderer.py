"""TextRenderer - 纯文本."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from typing import Any, Optional

from mg.renderers.base import BaseRenderer, RenderContext


class TextRenderer(BaseRenderer):
    format = "text"

    def render(self, data: Any, context: Optional[RenderContext] = None) -> str:
        ctx = context or RenderContext()
        out: list[str] = []
        if ctx.title:
            out.append(ctx.title)
            out.append("=" * len(ctx.title))
            out.append("")
        if isinstance(data, str):
            out.append(data)
        elif isinstance(data, dict):
            for k, v in data.items():
                out.append(f"{k}: {v}")
        elif isinstance(data, list):
            for i, item in enumerate(data, 1):
                out.append(f"{i}. {item}")
        else:
            out.append(str(data))
        return "\n".join(out)


__all__ = ["TextRenderer"]
