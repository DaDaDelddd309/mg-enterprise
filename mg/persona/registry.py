"""PersonaRegistry - 性格注册表."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import threading
from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


class PersonaRegistry:
    """性格注册表 (单例)."""

    _instance: Optional["PersonaRegistry"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "PersonaRegistry":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._registry: dict[str, BasePersona] = {}
        self._initialized = True

    def register(self, persona: BasePersona) -> BasePersona:
        if not persona.name:
            raise ValueError("Persona must have name")
        self._registry[persona.name] = persona
        _log.info(f"Registered persona: {persona.name} ({persona.display_name})")
        return persona

    def get(self, name: str) -> Optional[BasePersona]:
        return self._registry.get(name)

    def create(self, name: str) -> BasePersona:
        p = self.get(name)
        if p is None:
            raise KeyError(f"Persona not found: {name!r}")
        return p

    def list_all(self) -> dict[str, BasePersona]:
        return dict(self._registry)

    def __len__(self) -> int:
        return len(self._registry)

    def __contains__(self, name: str) -> bool:
        return name in self._registry

    def clear(self) -> None:
        """清空 (测试用)."""
        self._registry.clear()


__all__ = ["PersonaRegistry"]
