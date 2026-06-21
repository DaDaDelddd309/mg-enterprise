"""WorkflowRegistry - 工作流注册表 (单例).

设计: 类似 OperatorRegistry, 提供 register / get / list / discover.
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import threading
from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


class WorkflowRegistry:
    """工作流注册表.

    线程安全单例:
        reg = WorkflowRegistry.instance()
    """

    _instance: Optional["WorkflowRegistry"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "WorkflowRegistry":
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

    def register(self, workflow_cls: type) -> type:
        """注册工作流类."""
        if not hasattr(workflow_cls, "name") or not workflow_cls.name:
            raise ValueError(
                f"{workflow_cls.__name__} must define non-empty 'name' class attribute",
            )
        if workflow_cls.name in self._registry:
            existing = self._registry[workflow_cls.name]
            if existing is not workflow_cls:
                _log.warning(
                    f"Workflow {workflow_cls.name!r} already registered "
                    f"({existing.__name__}), overwriting with {workflow_cls.__name__}",
                )
        self._registry[workflow_cls.name] = workflow_cls
        # 分类
        cat = getattr(workflow_cls, "category", "general")
        self._categories.setdefault(cat, []).append(workflow_cls.name)
        _log.info(f"Registered workflow: {workflow_cls.name} ({workflow_cls.__name__}) v{workflow_cls.version}")
        return workflow_cls

    def get(self, name: str) -> Optional[type]:
        """按名获取."""
        return self._registry.get(name)

    def create(self, name: str) -> Any:
        """创建实例 (按名)."""
        cls = self.get(name)
        if cls is None:
            raise KeyError(f"Workflow not found: {name!r}")
        return cls()

    def list_all(self) -> dict[str, type]:
        """列出所有."""
        return dict(self._registry)

    def list_by_category(self, category: str) -> list[type]:
        """按分类列."""
        return [self._registry[n] for n in self._categories.get(category, [])]

    def categories(self) -> list[str]:
        """所有分类."""
        return list(self._categories.keys())

    def unregister(self, name: str) -> bool:
        """注销."""
        cls = self._registry.pop(name, None)
        if cls:
            cat = getattr(cls, "category", "general")
            if cat in self._categories and name in self._categories[cat]:
                self._categories[cat].remove(name)
            return True
        return False

    def clear(self) -> None:
        """清空 (测试用)."""
        self._registry.clear()
        self._categories.clear()

    def __len__(self) -> int:
        return len(self._registry)

    def __contains__(self, name: str) -> bool:
        return name in self._registry


# 全局便捷函数
_instance: Optional[WorkflowRegistry] = None


def get_registry() -> WorkflowRegistry:
    """获取全局注册表."""
    global _instance
    if _instance is None:
        _instance = WorkflowRegistry()
    return _instance


__all__ = ["WorkflowRegistry", "get_registry"]
