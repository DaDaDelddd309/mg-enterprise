"""MG_MGX LLM Provider 测试 - 阶段 1.1 测试.

覆盖:
- MockProvider (默认, 无需 API key)
- ProviderRegistry (单例 + 注册)
- get_provider (默认 mock)
- 所有 Provider 类的实例化和基本属性
- is_available 逻辑 (API key 缺失)
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, r"D:\MG_MGX")

from mg.llm_providers import (
    BaseLLMProvider,
    LLMProviderRegistry,
    get_provider,
    list_providers,
)
from mg.llm_providers.litellm_provider import (
    AnthropicProvider,
    LiteLLMProvider,
    MockProvider,
    OllamaProvider,
    OpenAIProvider,
)


def test_mock_provider_basic() -> None:
    """Mock Provider 基础功能."""
    p = MockProvider()
    assert p.name == "mock"
    assert p.display_name == "Mock (本地开发)"
    assert p.requires_api_key is False
    assert p.is_available() is True
    resp = p.chat([{"role": "user", "content": "hello world"}])
    assert "[Mock LLM]" in resp
    assert "hello world" in resp
    print("  [PASS] test_mock_provider_basic")


def test_mock_provider_empty_messages() -> None:
    """Mock Provider 空消息 (没有 user)."""
    p = MockProvider()
    resp = p.chat([{"role": "system", "content": "you are a helper"}])
    assert "[Mock LLM]" in resp
    print("  [PASS] test_mock_provider_empty_messages")


def test_registry_singleton() -> None:
    """Registry 是单例."""
    r1 = LLMProviderRegistry()
    r2 = LLMProviderRegistry()
    assert r1 is r2
    print("  [PASS] test_registry_singleton")


def test_registry_auto_register() -> None:
    """Registry 自动注册了 5 个 Provider."""
    r = LLMProviderRegistry()
    providers = r.list_all()
    assert "mock" in providers
    assert "openai" in providers
    assert "anthropic" in providers
    assert "ollama" in providers
    assert "litellm" in providers
    assert len(providers) >= 5
    print(f"  [PASS] test_registry_auto_register ({len(providers)} providers)")


def test_get_provider_default() -> None:
    """get_provider() 默认返回 mock."""
    p = get_provider()
    assert isinstance(p, MockProvider)
    print("  [PASS] test_get_provider_default")


def test_get_provider_by_name() -> None:
    """get_provider(name) 返回指定 Provider."""
    p = get_provider("mock")
    assert isinstance(p, MockProvider)
    print("  [PASS] test_get_provider_by_name")


def test_get_provider_not_found() -> None:
    """get_provider 找不到时报错."""
    try:
        get_provider("nonexistent_provider_xyz")
        assert False, "Should have raised KeyError"
    except KeyError as e:
        assert "nonexistent_provider_xyz" in str(e)
        assert "Available" in str(e)
        print("  [PASS] test_get_provider_not_found")


def test_list_providers() -> None:
    """list_providers() 列出所有 Provider."""
    providers = list_providers()
    assert "mock" in providers
    assert "openai" in providers
    print(f"  [PASS] test_list_providers ({len(providers)} providers)")


def test_provider_availability() -> None:
    """is_available 根据 API key 判断."""
    mock = MockProvider()
    assert mock.is_available() is True

    # 显式传 api_key="" 强制无 key
    openai_no_key = OpenAIProvider(api_key="")
    # 清掉 env 防止污染
    os.environ.pop("OPENAI_API_KEY", None)
    openai_no_key.api_key = ""  # 强制覆盖
    assert openai_no_key.is_available() is False

    with_key = OpenAIProvider(api_key="sk-test-123")
    assert with_key.is_available() is True
    print("  [PASS] test_provider_availability")


def test_provider_repr() -> None:
    """Provider __repr__ 包含关键信息."""
    p = MockProvider()
    r = repr(p)
    assert "MockProvider" in r
    assert "mock" in r
    assert "available=True" in r
    print("  [PASS] test_provider_repr")


def test_provider_model_default() -> None:
    """Provider 使用 default_model 当 model 不传."""
    mock = MockProvider()
    assert mock.model == "mock-1"
    openai = OpenAIProvider()
    assert openai.model == "gpt-4o-mini"
    anthropic = AnthropicProvider()
    assert anthropic.model == "claude-sonnet-4-5"
    ollama = OllamaProvider()
    assert ollama.model == "llama3"
    print("  [PASS] test_provider_model_default")


def test_env_var_lookup() -> None:
    """Provider 知道自己的 API key 环境变量名."""
    assert OpenAIProvider()._env_var() == "OPENAI_API_KEY"
    assert AnthropicProvider()._env_var() == "ANTHROPIC_API_KEY"
    assert OllamaProvider()._env_var() == "OLLAMA_HOST"
    print("  [PASS] test_env_var_lookup")


def test_inheritance() -> None:
    """所有 Provider 继承自 BaseLLMProvider."""
    for cls in [LiteLLMProvider, MockProvider, OpenAIProvider, AnthropicProvider, OllamaProvider]:
        assert issubclass(cls, BaseLLMProvider), f"{cls.__name__} not subclass of BaseLLMProvider"
    print("  [PASS] test_inheritance")


def test_provider_singleton_cached() -> None:
    """Provider 实例被缓存 (singleton pattern)."""
    r = LLMProviderRegistry()
    p1 = r.get("mock")
    p2 = r.get("mock")
    assert p1 is p2, "Provider should be cached"
    print("  [PASS] test_provider_singleton_cached")


if __name__ == "__main__":
    print("=" * 60)
    print("MG LLM Provider 测试 (阶段 1.1)")
    print("=" * 60)
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    for t in tests:
        try:
            t()
        except Exception as e:
            print(f"  [FAIL] {t.__name__}: {type(e).__name__}: {e}")
    print(f"\nTotal: {len(tests)} tests")
