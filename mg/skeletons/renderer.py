"""SkeletonRenderer - 多格式输出 (markdown / html / rich terminal)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


class SkeletonRenderer:
    """骨架渲染器 (输出格式转换)."""

    def render(
        self,
        content: str,
        format: str = "markdown",
        title: str = "",
    ) -> str:
        """渲染指定格式."""
        fmt = format.lower()
        if fmt in ("md", "markdown"):
            return self._render_markdown(content, title)
        elif fmt == "html":
            return self._render_html(content, title)
        elif fmt in ("rich", "terminal", "text"):
            return self._render_rich(content, title)
        else:
            return content

    def _render_markdown(self, content: str, title: str = "") -> str:
        md = ""
        if title:
            md += f"# {title}\n\n"
        md += content
        return md

    def _render_html(self, content: str, title: str = "") -> str:
        """基础 HTML (含简易 CSS)."""
        t = title or "MG Output"
        # 简单 markdown -> html 转换
        body = content
        for line in content.split("\n"):
            if line.startswith("# "):
                body = body.replace(line, f"<h1>{line[2:]}</h1>", 1)
            elif line.startswith("## "):
                body = body.replace(line, f"<h2>{line[3:]}</h2>", 1)
            elif line.startswith("### "):
                body = body.replace(line, f"<h3>{line[4:]}</h3>", 1)
            elif line.startswith("- "):
                body = body.replace(line, f"<li>{line[2:]}</li>", 1)
        body = body.replace("\n\n", "</p><p>").replace("\n", "<br>")
        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{t}</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; max-width: 900px; margin: 40px auto; padding: 0 20px; line-height: 1.6; color: #333; }}
h1 {{ color: #2563eb; border-bottom: 2px solid #2563eb; padding-bottom: 8px; }}
h2 {{ color: #1e40af; margin-top: 24px; }}
h3 {{ color: #1e3a8a; }}
li {{ margin: 4px 0; }}
pre {{ background: #f1f5f9; padding: 12px; border-radius: 6px; overflow-x: auto; }}
</style>
</head>
<body>
<h1>{t}</h1>
<p>{body}</p>
</body>
</html>"""

    def _render_rich(self, content: str, title: str = "") -> str:
        """rich 终端 (实际用 rich.console; 这里返回 ANSI 标记的 plain text)."""
        try:
            from rich.console import Console
            from rich.markdown import Markdown
            import io
            buf = io.StringIO()
            console = Console(file=buf, force_terminal=True, width=100)
            if title:
                console.print(f"[bold blue]{title}[/bold blue]\n")
            console.print(Markdown(content))
            return buf.getvalue()
        except ImportError:
            # Fallback: 简单 ANSI
            out = ""
            if title:
                out += f"\033[1;34m{title}\033[0m\n\n"
            for line in content.split("\n"):
                if line.startswith("# "):
                    out += f"\033[1;34m{line[2:]}\033[0m\n"
                elif line.startswith("## "):
                    out += f"\033[1;36m{line[3:]}\033[0m\n"
                elif line.startswith("### "):
                    out += f"\033[1;33m{line[4:]}\033[0m\n"
                elif line.startswith("- "):
                    out += f"  • {line[2:]}\n"
                else:
                    out += f"{line}\n"
            return out

    def save(self, content: str, path: str, format: str = "auto") -> None:
        """保存到文件."""
        from pathlib import Path
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        if format == "auto":
            ext = p.suffix.lower()
            format = {".html": "html", ".md": "markdown", ".txt": "rich"}.get(ext, "markdown")
        rendered = self.render(content, format=format)
        p.write_text(rendered, encoding="utf-8")


__all__ = ["SkeletonRenderer"]
