"""SkeletonRegistry - 骨架注册表."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import threading
from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


class SkeletonRegistry:
    """骨架注册表 (单例)."""

    _instance: Optional["SkeletonRegistry"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "SkeletonRegistry":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._registry: dict[str, type] = {}
        self._categories: dict[str, list[str]] = {}
        self._initialized = True

    def register(self, skeleton_cls: type) -> type:
        if not hasattr(skeleton_cls, "name") or not skeleton_cls.name:
            raise ValueError(
                f"{skeleton_cls.__name__} must define non-empty 'name' class attribute",
            )
        self._registry[skeleton_cls.name] = skeleton_cls
        cat = getattr(skeleton_cls, "category", "general")
        self._categories.setdefault(cat, []).append(skeleton_cls.name)
        _log.info(f"Registered skeleton: {skeleton_cls.name} ({skeleton_cls.__name__})")
        return skeleton_cls

    def get(self, name: str) -> Optional[type]:
        return self._registry.get(name)

    def create(self, name: str) -> Any:
        cls = self.get(name)
        if cls is None:
            raise KeyError(f"Skeleton not found: {name!r}")
        return cls()

    def list_all(self) -> dict[str, type]:
        return dict(self._registry)

    def list_by_category(self, category: str) -> list[type]:
        return [self._registry[n] for n in self._categories.get(category, [])]

    def categories(self) -> list[str]:
        return list(self._categories.keys())

    def clear(self) -> None:
        self._registry.clear()
        self._categories.clear()

    def __len__(self) -> int:
        return len(self._registry)


__all__ = ["SkeletonRegistry"]
