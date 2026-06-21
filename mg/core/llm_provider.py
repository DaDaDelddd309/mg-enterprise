"""MG_MGX LLM Provider 抽象层 - 阶段 1.1.

设计:
- BaseLLMProvider 抽象基类 (类似 BaseOperator)
- LiteLLMProvider 统一接口 (20+ LLM 一行切换)
- ProviderRegistry 单例, 框架级 __init_subclass__ 自动注册
- 替换 matrix MCP 调用点 → 走 LiteLLM

为什么需要:
- Claude Code 绑死 Claude (0 切换)
- OpenClaw 20+ Provider (但用户自己接, 体验割裂)
- MiniMax Agent 绑死 MiniMax
- MG 目标: 一行配置切 20+ Provider, 默认 mock 不需要 API key (本地优先)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import Any, Optional


class BaseLLMProvider(ABC):
    """LLM Provider 抽象基类 - MG 所有 LLM 调用的统一接口.

    设计原则:
    - 同步 + 异步双 API (workflow 是同步, 但留 async 给未来)
    - 不绑死特定 LLM (LiteLLM/Ollama/OpenAI/Anthropic/...)
    - 默认 mock (无需 API key 即可跑通, 适合本地开发)
    - chat() 返回统一 Message 类型
    """

    name: str = ""
    display_name: str = ""
    description: str = ""
    requires_api_key: bool = False
    default_model: str = ""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None, **kwargs: Any) -> None:
        self.api_key = api_key or os.environ.get(self._env_var(), "")
        self.model = model or self.default_model
        self.kwargs = kwargs

    @abstractmethod
    def _env_var(self) -> str:
        """返回 API key 的环境变量名."""

    @abstractmethod
    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        """同步对话. messages = [{"role": "user", "content": "..."}, ...]"""

    async def achat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        """异步对话 (默认用 sync 实现)."""
        return self.chat(messages, **kwargs)

    def is_available(self) -> bool:
        """Provider 是否可用 (有 API key 或本地服务)."""
        if not self.requires_api_key:
            return True
        return bool(self.api_key)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name} model={self.model} available={self.is_available()}>"
