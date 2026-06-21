"""RichRenderer - 终端渲染 (rich.console)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import io
from typing import Any, Optional

from mg.renderers.base import BaseRenderer, RenderContext


class RichRenderer(BaseRenderer):
    """终端 rich 渲染."""

    format = "rich"

    def render(self, data: Any, context: Optional[RenderContext] = None) -> str:
        try:
            from rich.console import Console
            from rich.table import Table
            from rich.panel import Panel
            from rich.markdown import Markdown
            from rich.json import JSON
        except ImportError:
            return str(data)
        buf = io.StringIO()
        console = Console(file=buf, force_terminal=True, width=120, record=True)
        ctx = context or RenderContext()
        if ctx.title:
            console.print(Panel(ctx.title, style="bold blue"))
        # 根据 data 类型渲染
        if isinstance(data, str):
            console.print(Markdown(data))
        elif isinstance(data, dict):
            console.print(JSON.from_data(data))
        elif isinstance(data, list):
            if data and isinstance(data[0], dict):
                # 表格
                table = Table(show_header=True, header_style="bold magenta")
                keys = list(data[0].keys())
                for k in keys:
                    table.add_column(str(k))
                for row in data:
                    table.add_row(*[str(row.get(k, ""))[:50] for k in keys])
                console.print(table)
            else:
                for item in data:
                    console.print(f"  - {item}")
        else:
            console.print(str(data))
        return buf.getvalue()


__all__ = ["RichRenderer"]
