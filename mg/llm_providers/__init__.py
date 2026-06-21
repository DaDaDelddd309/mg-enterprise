"""MG_MGX LLM Providers 统一导出.

使用:
    from mg.llm_providers import get_provider, list_providers

    # 列出所有 Provider
    print(list_providers())  # ['litellm', 'mock', 'openai', 'anthropic', 'ollama']

    # 默认 mock (无需 API key)
    p = get_provider()
    print(p.chat([{"role": "user", "content": "hi"}]))

    # 切 OpenAI
    p = get_provider("openai", model="gpt-4o-mini")
    print(p.chat([{"role": "user", "content": "hi"}]))

    # 切国内模型 (通义)
    import litellm
    p = get_provider("litellm", model="qwen-plus", api_key="sk-...")
    print(p.chat([{"role": "user", "content": "hi"}]))
"""

# noqa: A-G01 (god module by design)

from mg.core.llm_provider import BaseLLMProvider
from mg.llm_providers.registry import (
    LLMProviderRegistry,
    get_provider,
    list_providers,
)

__all__ = [
    "BaseLLMProvider",
    "LLMProviderRegistry",
    "get_provider",
    "list_providers",
]
