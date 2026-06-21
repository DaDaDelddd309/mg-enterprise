"""
MG Cloud API 路由层 V3.0
统一 local/cloud 调用接口, 支持混合推理
"""
import json
import logging
from typing import Optional, Dict, Any, Generator

from config import MGConfig

logger = logging.getLogger("mg.cloud_provider")


class CloudProvider:
    """云端API适配器基类"""

    def __init__(self, config: MGConfig):
        self.config = config
        self.api_key = config.get("cloud", "api_key", default="")
        self.base_url = config.get("cloud", "base_url", default="https://api.openai.com/v1")
        self.model = config.get("cloud", "model", default="gpt-4o-mini")

    def is_available(self) -> bool:
        return bool(self.api_key)

    def chat(self, messages: list, temperature: float = 0.7, max_tokens: int = 1024) -> Dict[str, Any]:
        """同步调用云端API"""
        if not self.is_available():
            raise RuntimeError("Cloud API key not configured")

        try:
            import requests
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }

            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers=headers, json=payload, timeout=60
            )
            resp.raise_for_status()
            return resp.json()

        except ImportError:
            raise RuntimeError("requests library required for cloud API")
        except Exception as e:
            raise RuntimeError(f"Cloud API call failed: {e}")

    def generate(self, prompt: str, temperature: float = 0.7, max_tokens: int = 512) -> str:
        """简单文本生成"""
        messages = [{"role": "user", "content": prompt}]
        result = self.chat(messages, temperature, max_tokens)
        return result.get("choices", [{}])[0].get("message", {}).get("content", "")

    def generate_streaming(self, prompt: str, temperature: float = 0.7, max_tokens: int = 512) -> Generator[str, None, None]:
        """流式文本生成"""
        if not self.is_available():
            raise RuntimeError("Cloud API key not configured")

        try:
            import requests
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
            }

            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers=headers, json=payload, timeout=60, stream=True
            )
            resp.raise_for_status()

            for line in resp.iter_lines():
                if line:
                    line = line.decode('utf-8')
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                        except json.JSONDecodeError:
                            continue
        except Exception as e:
            raise RuntimeError(f"Cloud stream failed: {e}")


class CloudRouter:
    """
    LLM路由层: 统一 local/cloud 调用接口
    根据天机OS决策选择使用本地模型还是云端模型
    """

    def __init__(self, config: MGConfig):
        self.config = config
        self.provider = CloudProvider(config)
        self.delegate_threshold = config.get("cloud", "delegate_threshold", default=0.7)
        self.enabled = config.get("cloud", "enabled", default=False) and self.provider.is_available()

        if self.enabled:
            logger.info(f"Cloud bridge enabled: {self.provider.base_url} / {self.provider.model}")
        else:
            logger.info("Cloud bridge disabled (no API key or not enabled)")

    def should_delegate_to_cloud(self, complexity_score: float) -> bool:
        """判断是否应该委托给云端"""
        if not self.enabled:
            return False
        return complexity_score >= self.delegate_threshold

    def chat(self, messages: list, use_cloud: bool = False,
             temperature: float = 0.7, max_tokens: int = 1024) -> Dict[str, Any]:
        """统一聊天接口"""
        if use_cloud and self.enabled:
            return self.provider.chat(messages, temperature, max_tokens)
        raise RuntimeError("Local model not available through router - use brain.chat()")

    def generate(self, prompt: str, use_cloud: bool = False,
                 temperature: float = 0.7, max_tokens: int = 512) -> str:
        """统一生成接口"""
        if use_cloud and self.enabled:
            return self.provider.generate(prompt, temperature, max_tokens)
        raise RuntimeError("Local model not available through router - use brain.generate()")

    def get_status(self) -> dict:
        """获取路由状态"""
        return {
            "enabled": self.enabled,
            "provider": self.config.get("cloud", "provider", default="openai"),
            "model": self.provider.model if self.enabled else "N/A",
            "delegate_threshold": self.delegate_threshold,
        }
