"""BasePersona - 助手性格基类."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


@dataclass
class PersonaContext:
    """Persona 上下文."""
    user_input: str
    task_result: Any = None
    history: list[dict[str, str]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class BasePersona:
    """助手性格基类.

    子类必须定义:
        - name: 性格名
        - display_name: 显示名
        - description: 简介
        - system_prompt: 系统提示词
        - greeting: 开场白
        - signature: 结束语
    """

    name: str = ""
    display_name: str = ""
    description: str = ""
    system_prompt: str = ""
    greeting: str = "你好, 有什么可以帮你?"
    signature: str = ""
    emoji: str = ""
    temperature: float = 0.7

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "description": self.description,
            "greeting": self.greeting,
            "signature": self.signature,
            "emoji": self.emoji,
            "temperature": self.temperature,
        }

    def format_response(
        self,
        content: str,
        context: Optional[PersonaContext] = None,
    ) -> str:
        """格式化响应 (套性格风格)."""
        return content

    def introspect(self) -> dict[str, Any]:
        """自描述."""
        return self.to_dict()


__all__ = ["BasePersona", "PersonaContext"]
