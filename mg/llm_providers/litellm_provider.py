"""MG_MGX LiteLLM Provider - 阶段 1.1 续.

统一接口 20+ LLM:
- OpenAI: gpt-4o / gpt-4o-mini / gpt-5
- Anthropic: claude-sonnet-4-5 / claude-opus-4-6
- Google: gemini-2.5-pro
- 国产: qwen-plus / deepseek-chat / glm-4-plus / MiniMax-abab6.5s
- 本地: ollama/llama3 / ollama/qwen2.5

MG 优势: 一行切模型, 默认 mock, 国内企业立刻能用国内模型.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

from typing import Any

from mg.core.llm_provider import BaseLLMProvider


class LiteLLMProvider(BaseLLMProvider):
    """LiteLLM 统一接口 (推荐生产用)."""

    name = "litellm"
    display_name = "LiteLLM (统一 20+ Provider)"
    description = "通过 LiteLLM 统一调用 OpenAI/Anthropic/Google/国产/本地模型"
    default_model = "gpt-4o-mini"
    # LiteLLM 实际 key 按 model 自动选 (OPENAI_API_KEY / ANTHROPIC_API_KEY / ...)
    # 这里 is_available 会基于默认 model 选 env

    def _env_var(self) -> str:
        # LiteLLM 用 provider-specific env, 默认按 default_model 自动选
        model = self.default_model.lower()
        if "gpt" in model or "openai" in model:
            return "OPENAI_API_KEY"
        if "claude" in model or "anthropic" in model:
            return "ANTHROPIC_API_KEY"
        if "gemini" in model or "google" in model:
            return "GOOGLE_API_KEY"
        if "qwen" in model:
            return "DASHSCOPE_API_KEY"
        if "deepseek" in model:
            return "DEEPSEEK_API_KEY"
        if "glm" in model:
            return "ZHIPUAI_API_KEY"
        if "MiniMax" in model or "abab" in model:
            return "MiniMax_API_KEY"
        return "OPENAI_API_KEY"

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        try:
            from litellm import completion
        except ImportError as e:
            raise RuntimeError(
                "litellm not installed. Run: pip install litellm. "
                "If network slow, use MockProvider (default, no install needed)."
            ) from e
        # 自动根据 model 选 provider
        model = kwargs.pop("model", self.model)
        response = completion(
            model=model,
            messages=messages,
            api_key=self.api_key or None,
            **kwargs,
        )
        return response.choices[0].message.content or ""


class MockProvider(BaseLLMProvider):
    """Mock LLM Provider (本地开发, 无需 API key).

    真实使用场景:
    - 本地开发, 没 API key, 跑通 workflow
    - 单元测试 (deterministic)
    - 演示 (不消耗 token)
    """

    name = "mock"
    display_name = "Mock (本地开发)"
    description = "本地 mock, 无需 API key, 返回固定响应"
    default_model = "mock-1"
    requires_api_key = False

    def _env_var(self) -> str:
        return ""

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        return f"[Mock LLM] Received: {last_user[:100]}"


class OpenAIProvider(BaseLLMProvider):
    """OpenAI Provider (gpt-4o / gpt-4o-mini / gpt-5)."""

    name = "openai"
    display_name = "OpenAI"
    description = "OpenAI GPT 系列 (gpt-4o / gpt-5 等)"
    default_model = "gpt-4o-mini"
    requires_api_key = True

    def _env_var(self) -> str:
        return "OPENAI_API_KEY"

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        try:
            from openai import OpenAI
        except ImportError as e:
            raise RuntimeError("openai not installed. Run: pip install openai") from e
        client = OpenAI(api_key=self.api_key)
        model = kwargs.pop("model", self.model)
        resp = client.chat.completions.create(model=model, messages=messages, **kwargs)
        return resp.choices[0].message.content or ""


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Provider (Claude Sonnet 4.5 / Opus 4.6 / Haiku 4.5)."""

    name = "anthropic"
    display_name = "Anthropic Claude"
    description = "Anthropic Claude (sonnet-4-5 / opus-4-6 / haiku-4-5)"
    default_model = "claude-sonnet-4-5"
    requires_api_key = True

    def _env_var(self) -> str:
        return "ANTHROPIC_API_KEY"

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        try:
            from anthropic import Anthropic
        except ImportError as e:
            raise RuntimeError("anthropic not installed. Run: pip install anthropic") from e
        client = Anthropic(api_key=self.api_key)
        # Anthropic API 格式与 OpenAI 略不同, 转 system
        system = None
        converted = []
        for m in messages:
            if m["role"] == "system":
                system = m["content"]
            else:
                converted.append(m)
        model = kwargs.pop("model", self.model)
        resp = client.messages.create(
            model=model,
            max_tokens=kwargs.pop("max_tokens", 4096),
            system=system or "",
            messages=converted,
            **kwargs,
        )
        return resp.content[0].text if resp.content else ""


class OllamaProvider(BaseLLMProvider):
    """Ollama 本地模型 (llama3 / qwen2.5 等)."""

    name = "ollama"
    display_name = "Ollama (本地)"
    description = "Ollama 本地 LLM (llama3 / qwen2.5 / mistral 等)"
    default_model = "llama3"
    requires_api_key = False

    def _env_var(self) -> str:
        return "OLLAMA_HOST"

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        try:
            import requests
        except ImportError as e:
            raise RuntimeError("requests not installed. Run: pip install requests") from e
        host = self.api_key or "http://localhost:11434"
        model = kwargs.pop("model", self.model)
        resp = requests.post(
            f"{host}/api/chat",
            json={"model": model, "messages": messages, "stream": False, **kwargs},
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "")


__all__ = [
    "LiteLLMProvider",
    "MockProvider",
    "OpenAIProvider",
    "AnthropicProvider",
    "OllamaProvider",
]
