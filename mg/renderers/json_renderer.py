"""JSONRenderer - JSON 格式化."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from typing import Any, Optional

from mg.renderers.base import BaseRenderer, RenderContext


class JSONRenderer(BaseRenderer):
    format = "json"

    def render(self, data: Any, context: Optional[RenderContext] = None) -> str:
        try:
            return json.dumps(data, ensure_ascii=False, indent=2, default=str)
        except Exception:
            return json.dumps(str(data), ensure_ascii=False, indent=2)


__all__ = ["JSONRenderer"]
