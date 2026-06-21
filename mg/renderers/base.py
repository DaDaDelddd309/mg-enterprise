"""BaseRenderer + RenderContext."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


@dataclass
class RenderContext:
    """渲染上下文."""
    format: str = "rich"
    title: str = ""
    output_path: str = ""
    theme: str = "default"
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseRenderer:
    """渲染器基类."""

    format: str = ""

    def render(self, data: Any, context: Optional[RenderContext] = None) -> str:
        """渲染数据 -> str."""
        raise NotImplementedError

    def save(self, data: Any, path: str, context: Optional[RenderContext] = None) -> None:
        """保存到文件."""
        from pathlib import Path
        ctx = context or RenderContext()
        content = self.render(data, ctx)
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


__all__ = ["BaseRenderer", "RenderContext"]
