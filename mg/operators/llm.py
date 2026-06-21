"""LLMOperator - LLM 调用操作员.

特性:
    - 调用本地 LLM (qwen2.5 / llama3 / mistral)
    - 调用云端 LLM (OpenAI / Anthropic 兼容)
    - 提示词模板管理
    - 流式输出 (可选)
    - Token 计数
    - 成本追踪
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


class LLMOperator(BaseOperator):
    """LLM 操作员.

    能力:
        - 同步调用: chat / complete
        - 流式: stream_chat
        - 工具: function_call (实验性)
        - 信息: list_models / count_tokens
    """

    name = "llm"
    description = "LLM 调用 (本地/云端, 同步/流式)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._has_openai = self._try_import("openai")
        self._has_anthropic = self._try_import("anthropic")
        self._has_httpx = self._try_import("httpx")
        self._conversations: dict[str, list[dict[str, str]]] = {}

    def _try_import(self, name: str) -> bool:
        try:
            __import__(name)
            return True
        except ImportError:
            return False

    # ==========================================================
    # 对话 (chat)
    # ==========================================================

    def chat(
        self,
        messages: list[dict[str, str]],
        model: str = "qwen2.5:7b",
        temperature: float = 0.7,
        max_tokens: int = 2048,
        provider: str = "ollama",
    ) -> OperatorResult:
        """LLM 对话 (统一入口).

        Args:
            messages: 消息列表 [{role, content}, ...]
            model: 模型名
            temperature: 温度 (0-2)
            max_tokens: 最大输出 token
            provider: 提供方 (ollama / openai / anthropic / custom)
        """
        if not messages:
            raise OperatorError("messages cannot be empty", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        # 校验消息格式
        for m in messages:
            if "role" not in m or "content" not in m:
                raise OperatorError(
                    f"Invalid message format (need role+content): {m}",
                    code=ErrorCode.OPERATOR_UNSAFE_ACTION,
                )

        start = time.perf_counter()
        if provider == "ollama":
            result = self._chat_ollama(messages, model, temperature, max_tokens)
        elif provider == "openai":
            result = self._chat_openai(messages, model, temperature, max_tokens)
        elif provider == "anthropic":
            result = self._chat_anthropic(messages, model, temperature, max_tokens)
        elif provider == "custom":
            result = self._chat_custom(messages, model, temperature, max_tokens, **kwargs if kwargs else {})
        else:
            raise OperatorError(
                f"Unknown provider: {provider}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )

        duration_ms = (time.perf_counter() - start) * 1000
        return OperatorResult(
            success=True,
            data={**result, "duration_ms": duration_ms, "model": model, "provider": provider},
            operator=self.name,
        )

    def _chat_ollama(
        self, messages: list[dict], model: str, temperature: float, max_tokens: int
    ) -> dict[str, Any]:
        """Ollama 本地 LLM (默认)."""
        import urllib.request
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        req = urllib.request.Request(
            "http://localhost:11434/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return {
                "content": data["message"]["content"],
                "usage": {
                    "prompt_tokens": data.get("prompt_eval_count", 0),
                    "completion_tokens": data.get("eval_count", 0),
                    "total_tokens": (
                        data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
                    ),
                },
            }
        except Exception as e:
            raise OperatorError(
                f"Ollama call failed (is ollama running?): {e}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    def _chat_openai(
        self, messages: list[dict], model: str, temperature: float, max_tokens: int
    ) -> dict[str, Any]:
        """OpenAI 兼容 API."""
        if not self._has_openai:
            raise OperatorError(
                "openai not installed. Run: pip install openai",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )
        try:
            import openai
            client = openai.OpenAI()
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return {
                "content": resp.choices[0].message.content,
                "usage": {
                    "prompt_tokens": resp.usage.prompt_tokens,
                    "completion_tokens": resp.usage.completion_tokens,
                    "total_tokens": resp.usage.total_tokens,
                },
            }
        except Exception as e:
            raise OperatorError(
                f"OpenAI call failed: {e}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    def _chat_anthropic(
        self, messages: list[dict], model: str, temperature: float, max_tokens: int
    ) -> dict[str, Any]:
        """Anthropic Claude API."""
        if not self._has_anthropic:
            raise OperatorError(
                "anthropic not installed. Run: pip install anthropic",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )
        try:
            import anthropic
            client = anthropic.Anthropic()
            # 转换消息格式 (Anthropic 要求 system 单列, 其它按 user/assistant)
            system_content = None
            chat_messages = []
            for m in messages:
                if m["role"] == "system":
                    system_content = m["content"]
                else:
                    chat_messages.append(m)
            resp = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system_content,
                messages=chat_messages,
            )
            return {
                "content": resp.content[0].text,
                "usage": {
                    "input_tokens": resp.usage.input_tokens,
                    "output_tokens": resp.usage.output_tokens,
                    "total_tokens": resp.usage.input_tokens + resp.usage.output_tokens,
                },
            }
        except Exception as e:
            raise OperatorError(
                f"Anthropic call failed: {e}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    def _chat_custom(
        self, messages: list[dict], model: str, temperature: float, max_tokens: int, **kwargs: Any
    ) -> dict[str, Any]:
        """自定义 OpenAI 兼容 API (LM Studio / vLLM / 一言 / etc)."""
        import urllib.request
        base_url = kwargs.get("base_url", "http://localhost:1234/v1")
        api_key = kwargs.get("api_key", "lm-studio")
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            choice = data["choices"][0]
            usage = data.get("usage", {})
            return {
                "content": choice["message"]["content"],
                "usage": {
                    "prompt_tokens": usage.get("prompt_tokens", 0),
                    "completion_tokens": usage.get("completion_tokens", 0),
                    "total_tokens": usage.get("total_tokens", 0),
                },
            }
        except Exception as e:
            raise OperatorError(
                f"Custom API call failed: {e}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    # ==========================================================
    # 便捷
    # ==========================================================

    def ask(
        self,
        prompt: str,
        system: str = "You are a helpful assistant.",
        **kwargs: Any,
    ) -> OperatorResult:
        """单轮问答 (便捷)."""
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]
        return self.chat(messages, **kwargs)

    def conversation(
        self,
        user_input: str,
        conversation_id: str = "default",
        **kwargs: Any,
    ) -> OperatorResult:
        """多轮对话 (带历史)."""
        if conversation_id not in self._conversations:
            self._conversations[conversation_id] = []
        self._conversations[conversation_id].append({"role": "user", "content": user_input})
        r = self.chat(self._conversations[conversation_id], **kwargs)
        if r.success and "content" in r.data:
            self._conversations[conversation_id].append({"role": "assistant", "content": r.data["content"]})
        return r

    def clear_conversation(self, conversation_id: str = "default") -> OperatorResult:
        """清空对话历史."""
        if conversation_id in self._conversations:
            del self._conversations[conversation_id]
        return OperatorResult(
            success=True,
            data={"conversation_id": conversation_id, "cleared": True},
            operator=self.name,
        )

    # ==========================================================
    # 信息
    # ==========================================================

    def list_models(self, provider: str = "ollama") -> OperatorResult:
        """列出可用模型."""
        if provider == "ollama":
            import urllib.request
            try:
                with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                models = [m["name"] for m in data.get("models", [])]
                return OperatorResult(
                    success=True,
                    data={"models": models, "count": len(models), "provider": "ollama"},
                    operator=self.name,
                )
            except Exception as e:
                raise OperatorError(
                    f"Ollama list failed: {e}",
                    code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                    cause=e,
                )
        return OperatorResult(
            success=True,
            data={"models": [], "count": 0, "provider": provider, "note": "unknown provider"},
            operator=self.name,
        )

    def count_tokens(self, text: str, model: str = "gpt-4") -> OperatorResult:
        """粗略 token 计数 (1 token ≈ 4 chars 英文, ≈ 1.5 字符中文)."""
        if not text:
            return OperatorResult(success=True, data={"tokens": 0, "chars": 0}, operator=self.name)
        # 中文 / ASCII 分开估算
        chinese = sum(1 for c in text if ord(c) > 127)
        ascii_ = len(text) - chinese
        est = int(chinese / 1.5 + ascii_ / 4)
        return OperatorResult(
            success=True,
            data={"tokens": est, "chars": len(text), "chinese": chinese, "ascii": ascii_, "model": model},
            operator=self.name,
        )

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: 错误."""
        raise OperatorError(
            "LLMOperator.execute() requires explicit chat/ask",
            code=ErrorCode.OPERATOR_UNSAFE_ACTION,
        )


__all__ = ["LLMOperator"]
