"""MG_MGX LLM Provider Registry - 阶段 1.1 续.

单例, 框架级 __init_subclass__ 自动注册.
- 仿 WorkflowRegistry / OperatorRegistry 模式
- 一行注册新 Provider
- 默认 Mock (无需 API key)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import threading
from typing import Optional

from mg.core.llm_provider import BaseLLMProvider


class LLMProviderRegistry:
    """LLM Provider 注册表 (单例).

    线程安全: lock
    使用:
        from mg.llm_providers import get_provider
        p = get_provider("mock")  # 默认
        p = get_provider("openai", api_key="sk-...")
        print(p.chat([{"role": "user", "content": "hi"}]))
    """

    _instance: Optional["LLMProviderRegistry"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "LLMProviderRegistry":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._registry: dict[str, type[BaseLLMProvider]] = {}
        self._instances: dict[str, BaseLLMProvider] = {}
        self._initialized = True
        # 自动注册
        self._auto_register()

    def _auto_register(self) -> None:
        """自动注册所有内置 Provider."""
        from mg.llm_providers.litellm_provider import (
            LiteLLMProvider,
            MockProvider,
            OpenAIProvider,
            AnthropicProvider,
            OllamaProvider,
        )
        for cls in [LiteLLMProvider, MockProvider, OpenAIProvider, AnthropicProvider, OllamaProvider]:
            self.register(cls)

    def register(self, provider_cls: type[BaseLLMProvider]) -> type[BaseLLMProvider]:
        if not provider_cls.name:
            raise ValueError(f"{provider_cls.__name__} must define non-empty 'name'")
        self._registry[provider_cls.name] = provider_cls
        return provider_cls

    def get(self, name: str, **kwargs) -> BaseLLMProvider:
        """获取 Provider 实例 (懒加载, kwargs 传给 __init__)."""
        if name in self._instances:
            return self._instances[name]
        cls = self._registry.get(name)
        if cls is None:
            available = ", ".join(self._registry.keys())
            raise KeyError(f"LLM provider not found: {name!r}. Available: {available}")
        inst = cls(**kwargs)
        self._instances[name] = inst
        return inst

    def get_default(self) -> BaseLLMProvider:
        """获取默认 Provider (mock)."""
        return self.get("mock")

    def list_all(self) -> dict[str, type[BaseLLMProvider]]:
        return dict(self._registry)

    def list_available(self) -> list[str]:
        """列出真正可用的 Provider (有 API key 或本地)."""
        return [n for n, c in self._registry.items() if self.get(n).is_available()]


# 全局便捷函数
def get_provider(name: str = "mock", **kwargs) -> BaseLLMProvider:
    """获取 LLM Provider (默认 mock, 无需 API key).

    使用:
        from mg.llm_providers import get_provider
        p = get_provider("openai", model="gpt-4o")
        print(p.chat([{"role": "user", "content": "hi"}]))
    """
    return LLMProviderRegistry().get(name, **kwargs)


def list_providers() -> list[str]:
    """列出所有已注册 Provider 名."""
    return list(LLMProviderRegistry().list_all().keys())


__all__ = ["LLMProviderRegistry", "get_provider", "list_providers"]
