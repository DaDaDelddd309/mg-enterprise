"""MarkdownRenderer - Markdown 渲染."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from typing import Any, Optional

from mg.renderers.base import BaseRenderer, RenderContext


class MarkdownRenderer(BaseRenderer):
    format = "markdown"

    def render(self, data: Any, context: Optional[RenderContext] = None) -> str:
        ctx = context or RenderContext()
        lines: list[str] = []
        if ctx.title:
            lines.append(f"# {ctx.title}\n")
        if isinstance(data, str):
            lines.append(data)
        elif isinstance(data, dict):
            lines.extend(self._render_dict(data, depth=2))
        elif isinstance(data, list):
            lines.extend(self._render_list(data))
        else:
            lines.append(str(data))
        return "\n".join(lines)

    def _render_dict(self, d: dict, depth: int = 2) -> list[str]:
        lines: list[str] = []
        h = "#" * depth
        for k, v in d.items():
            if isinstance(v, (dict, list)):
                lines.append(f"{h} {k}\n")
                if isinstance(v, dict):
                    lines.extend(self._render_dict(v, depth + 1))
                else:
                    lines.extend(self._render_list(v))
            else:
                lines.append(f"- **{k}**: {v}")
        return lines

    def _render_list(self, lst: list) -> list[str]:
        if not lst:
            return ["_(empty)_"]
        if isinstance(lst[0], dict):
            # 表格
            keys = list(lst[0].keys())
            lines = ["| " + " | ".join(keys) + " |"]
            lines.append("|" + "|".join(["---"] * len(keys)) + "|")
            for row in lst:
                lines.append("| " + " | ".join(str(row.get(k, ""))[:50] for k in keys) + " |")
            return lines
        return [f"- {item}" for item in lst]


__all__ = ["MarkdownRenderer"]
