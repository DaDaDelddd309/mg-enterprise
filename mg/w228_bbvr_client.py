# -*- coding: utf-8 -*-
"""
W228 BBVR 远程算力客户端 + 本地 LM Studio fall back

BBVR 配置 (F:\RemoteCompute\lm_config.json):
- server_ip: 192.168.2.103
- llama_port: 19998
- available_models: qwen2.5-7b / qwen3.5-9b / deepseek-7b

本地 LM Studio fall back:
- http://localhost:1234/v1/chat/completions
- 56 模型 (含 qwen3.5-9b / qwen2.5-coder-7b / deepseek-r1-distill-qwen-7b)

策略:
1. BBVR 通了 → 走 BBVR (大模型快, 9B 50 tok/sec)
2. BBVR 不通 → fall back 本地 LM Studio (9B 2 tok/sec, 但够 demo)
3. 都没了 → mock

集成:
- W224 业务评分: 客户风险评估 / SLA 风险 / 续约概率
"""
import json
import time
import os
from pathlib import Path
from typing import Optional, Dict, List, Any
from dataclasses import dataclass, field, asdict


@dataclass
class BBVRConfig:
    """BBVR 配置"""
    server_ip: str = "192.168.2.103"
    llama_port: int = 19998
    lm_studio_port: int = 1234
    api_key: str = ""
    timeout_seconds: float = 5.0
    fallback_to_local: bool = True


@dataclass
class BBVRModel:
    """BBVR 可用模型"""
    id: str
    name: str
    type: str = "gguf"
    quantization: str = "Q4_K_M"
    size_gb: float = 5.0
    recommended_for: List[str] = field(default_factory=list)


class BBVRClient:
    """
    BBVR 远程算力客户端 (自动 fall back 到本地 LM Studio)

    用法:
        client = BBVRClient()
        if client.is_bbvr_available():
            print("BBVR 在线, 走 BBVR")
        else:
            print("BBVR 不通, fall back 本地 LM Studio")

        result = client.chat(
            model="qwen3.5-9b",
            messages=[{"role": "user", "content": "你好"}],
            max_tokens=200,
        )
    """

    # BBVR 远程模型 (从 F:\RemoteCompute\lm_config.json)
    BBVR_MODELS = [
        BBVRModel(id="qwen2.5-7b", name="Qwen2.5-7B-Instruct", size_gb=4.5,
                  recommended_for=["code", "chat"]),
        BBVRModel(id="qwen3.5-9b", name="Qwen3.5-9B", size_gb=5.5,
                  recommended_for=["reasoning", "analysis"]),
        BBVRModel(id="deepseek-7b", name="DeepSeek-R1-Distill-Qwen-7B", size_gb=4.5,
                  recommended_for=["reasoning", "math"]),
    ]

    # 本地 LM Studio 模型 (fall back)
    LOCAL_LM_STUDIO_URL = "http://localhost:1234/v1"

    # 模型名映射 (BBVR 短名 → LM Studio 全名)
    MODEL_MAPPING = {
        "qwen2.5-7b": "qwen2.5-coder-7b-instruct",
        "qwen3.5-9b": "qwen/qwen3.5-9b",
        "deepseek-7b": "oreal-deepseek-r1-distill-qwen-7b",
        "gemma-2-2b": "gemma-2-2b-it",
    }

    def __init__(self, config: Optional[BBVRConfig] = None):
        self.config = config or BBVRConfig()
        self._bbvr_status: Optional[bool] = None
        self._last_check: float = 0.0

    def is_bbvr_available(self, force_check: bool = False) -> bool:
        """检查 BBVR 是否可达"""
        if not force_check and self._bbvr_status is not None and (time.time() - self._last_check) < 30:
            return self._bbvr_status

        try:
            import requests
            url = f"http://{self.config.server_ip}:{self.config.llama_port}/health"
            r = requests.get(url, timeout=self.config.timeout_seconds)
            self._bbvr_status = r.status_code == 200
        except Exception:
            self._bbvr_status = False

        self._last_check = time.time()
        return self._bbvr_status

    def is_local_available(self) -> bool:
        """检查本地 LM Studio"""
        try:
            import requests
            r = requests.get(f"{self.LOCAL_LM_STUDIO_URL}/models", timeout=3)
            return r.status_code == 200
        except Exception:
            return False

    def list_models(self) -> Dict[str, List[str]]:
        """列出可用模型"""
        return {
            "bbvr": [m.id for m in self.BBVR_MODELS] if self.is_bbvr_available() else [],
            "local": self._list_local_models() if self.is_local_available() else [],
        }

    def _list_local_models(self) -> List[str]:
        """列出本地 LM Studio 模型"""
        try:
            import requests
            r = requests.get(f"{self.LOCAL_LM_STUDIO_URL}/models", timeout=3)
            if r.status_code == 200:
                return [m["id"] for m in r.json().get("data", [])]
        except Exception:
            pass
        return []

    def chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        max_tokens: int = 200,
        temperature: float = 0.7,
        use_bbvr: bool = True,
    ) -> Dict[str, Any]:
        """
        真 chat 推理 (BBVR 优先, 自动 fall back)

        Args:
            model: 模型短名 (qwen2.5-7b / qwen3.5-9b / deepseek-7b)
                    或 LM Studio 全名
            messages: chat messages
            max_tokens: 最大输出 token
            temperature: 温度
            use_bbvr: 是否优先用 BBVR (True 时 BBVR → 本地 → mock)

        Returns:
            {"content": str, "model": str, "backend": "bbvr|local|mock",
             "tokens": int, "elapsed_ms": float, "tok_per_sec": float,
             "success": bool, "error": str}
        """
        # 1. BBVR
        if use_bbvr and self.is_bbvr_available():
            result = self._chat_bbvr(model, messages, max_tokens, temperature)
            if result["success"]:
                return result

        # 2. 本地 LM Studio
        if self.is_local_available() and self.config.fallback_to_local:
            result = self._chat_local(model, messages, max_tokens, temperature)
            if result["success"]:
                return result

        # 3. Mock
        return self._chat_mock(model, messages, max_tokens)

    def _chat_bbvr(
        self, model: str, messages: List[Dict[str, str]],
        max_tokens: int, temperature: float,
    ) -> Dict[str, Any]:
        """调 BBVR 远程 llama.cpp server (OpenAI-compatible)"""
        import requests
        url = f"http://{self.config.server_ip}:{self.config.llama_port}/v1/chat/completions"
        full_model = self.MODEL_MAPPING.get(model, model)
        try:
            t0 = time.time()
            r = requests.post(
                url,
                json={
                    "model": full_model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
                timeout=120,
                headers={"Authorization": f"Bearer {self.config.api_key}"} if self.config.api_key else {},
            )
            elapsed = (time.time() - t0) * 1000
            if r.status_code == 200:
                data = r.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                tokens = data.get("usage", {}).get("completion_tokens", 0)
                return {
                    "content": content,
                    "model": model,
                    "backend": "bbvr",
                    "tokens": tokens,
                    "elapsed_ms": elapsed,
                    "tok_per_sec": round(tokens / (elapsed / 1000), 2) if elapsed > 0 else 0,
                    "success": True,
                }
            return {"content": "", "backend": "bbvr", "error": f"HTTP {r.status_code}", "elapsed_ms": elapsed, "success": False}
        except Exception as e:
            return {"content": "", "backend": "bbvr", "error": str(e), "success": False}

    def _chat_local(
        self, model: str, messages: List[Dict[str, str]],
        max_tokens: int, temperature: float,
    ) -> Dict[str, Any]:
        """调本地 LM Studio (fall back)"""
        import requests
        full_model = self.MODEL_MAPPING.get(model, model)
        try:
            t0 = time.time()
            r = requests.post(
                f"{self.LOCAL_LM_STUDIO_URL}/chat/completions",
                json={
                    "model": full_model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
                timeout=180,
            )
            elapsed = (time.time() - t0) * 1000
            if r.status_code == 200:
                data = r.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                tokens = data.get("usage", {}).get("completion_tokens", 0)
                return {
                    "content": content,
                    "model": full_model,
                    "backend": "local",
                    "tokens": tokens,
                    "elapsed_ms": elapsed,
                    "tok_per_sec": round(tokens / (elapsed / 1000), 2) if elapsed > 0 else 0,
                    "success": True,
                }
            return {"content": "", "backend": "local", "error": f"HTTP {r.status_code}", "elapsed_ms": elapsed, "success": False}
        except Exception as e:
            return {"content": "", "backend": "local", "error": str(e), "success": False}

    def _chat_mock(self, model: str, messages: List[Dict[str, str]], max_tokens: int) -> Dict[str, Any]:
        """Mock fallback"""
        user_msg = messages[-1].get("content", "") if messages else ""
        return {
            "content": f"[MOCK:{model}] 收到: {user_msg[:50]}...",
            "model": model,
            "backend": "mock",
            "tokens": 0,
            "elapsed_ms": 0,
            "tok_per_sec": 0,
            "success": True,
        }

    def score_customer_risk(self, customer: Dict[str, Any]) -> Dict[str, Any]:
        """用大模型评分客户风险 (集成 W224 业务, 默认 gemma-2-2b 中文轻量)"""
        prompt = f"""分析这个客户的风险等级 (0-100 分, 越高越危险):

客户名: {customer.get('name', 'N/A')}
行业: {customer.get('industry', 'N/A')}
层级: {customer.get('tier', 'N/A')}
MRR: ¥{customer.get('mrr', 0):,}
合作时间: {customer.get('since', 'N/A')}

请只输出一个数字 0-100, 简短理由 (10 字内)."""
        result = self.chat(
            model="gemma-2-2b",  # 轻量中文, 2.6 tok/sec 真出内容
            messages=[{"role": "user", "content": prompt}],
            max_tokens=80,
            temperature=0.3,
        )
        return {
            "customer_id": customer.get("id"),
            "customer_name": customer.get("name"),
            "risk_score_raw": result.get("content", ""),
            "backend": result.get("backend"),
            "model": result.get("model"),
            "tok_per_sec": result.get("tok_per_sec"),
            "elapsed_ms": result.get("elapsed_ms"),
        }


def demo():
    """真跑 demo"""
    print(f"[W228] BBVR 远程算力客户端")
    client = BBVRClient()

    bbvr = client.is_bbvr_available(force_check=True)
    local = client.is_local_available()
    print(f"[W228] BBVR 可达: {bbvr}")
    print(f"[W228] 本地 LM Studio: {local}")

    models = client.list_models()
    print(f"[W228] 可用模型:")
    print(f"  BBVR: {len(models['bbvr'])} 个")
    print(f"  本地: {len(models['local'])} 个")

    # 真 chat 测试
    print(f"\n[W228] 真推理测试 (qwen3.5-9b, '用中文介绍 Python'):")
    result = client.chat(
        model="qwen3.5-9b",
        messages=[{"role": "user", "content": "用一句话介绍 Python 语言"}],
        max_tokens=80,
    )
    print(f"  backend: {result.get('backend')}")
    print(f"  tokens: {result.get('tokens')}")
    print(f"  tok/sec: {result.get('tok_per_sec')}")
    print(f"  content: {result.get('content', '')[:150]}")

    # 业务集成: 评分
    print(f"\n[W228] 客户风险评分 (deepseek-7b):")
    sample_customer = {
        "id": "C003",
        "name": "华信银行总行",
        "industry": "finance",
        "tier": "enterprise",
        "mrr": 99999,
        "since": "2023-03-10",
    }
    risk = client.score_customer_risk(sample_customer)
    print(f"  {risk['customer_id']} {risk['customer_name']}")
    print(f"  risk: {risk['risk_score_raw']}")
    print(f"  backend: {risk['backend']}  model: {risk['model']}")

    # 保存报告
    out = r"D:\MG_MGX\outputs\w228_bbvr_demo.json"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({
            "bbvr_available": bbvr,
            "local_available": local,
            "models": models,
            "chat_test": result,
            "risk_score": risk,
        }, f, ensure_ascii=False, indent=2)
    print(f"\n[W228] 报告: {out}")


if __name__ == "__main__":
    demo()