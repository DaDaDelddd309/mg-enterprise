"""PersonaRenderer - 用 persona 风格渲染内容."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from typing import Any, Optional

from mg.persona.base import BasePersona, PersonaContext
from mg.renderers.base import RenderContext
from mg.renderers import render as _render
from mg.utils.logger import get_logger

_log = get_logger(__name__)


class PersonaRenderer:
    """Persona 渲染器.

    作用: 把内容套上 persona 风格.
    """

    def __init__(self, persona: BasePersona) -> None:
        self.persona = persona

    def render(
        self,
        content: Any,
        context: Optional[RenderContext] = None,
        format: str = "markdown",
    ) -> str:
        """渲染."""
        ctx = context or RenderContext(format=format, title=self.persona.display_name)
        # 先用 renderer 渲染
        rendered = _render(content, format=format, context=ctx)
        # 套 persona (greeting + signature)
        parts: list[str] = []
        parts.append(f"> {self.persona.greeting}\n")
        parts.append(rendered)
        parts.append(f"\n*— {self.persona.signature}*")
        return "\n".join(parts)

    def save(
        self,
        content: Any,
        path: str,
        format: str = "auto",
    ) -> None:
        from pathlib import Path
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        if format == "auto":
            from mg.renderers.dispatcher import _RENDERERS
            name = p.name.lower()
            if name.endswith(".map.html"):
                fmt = "map"
            else:
                fmt = {".html": "html", ".json": "json", ".txt": "text"}.get(p.suffix.lower(), "markdown")
        rendered = self.render(content, format=fmt)
        p.write_text(rendered, encoding="utf-8")


def render_with_persona(
    content: Any,
    persona: BasePersona,
    format: str = "markdown",
) -> str:
    """便捷渲染 (用 persona)."""
    return PersonaRenderer(persona).render(content, format=format)


__all__ = ["PersonaRenderer", "render_with_persona"]
