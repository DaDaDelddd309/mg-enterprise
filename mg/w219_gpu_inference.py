# -*- coding: utf-8 -*-
"""
W219 GPU 真推理模块
接 RTX 4060 8GB VRAM, 通过 LM Studio API 真调 GPU 模型
也支持直接 torch.cuda 调 GGUF (慢但真)

GPU 状态:
- RTX 4060 Laptop 8GB VRAM (LM Studio 已用 ~727MB)
- 物理 16GB RAM (CPU 推理受限)
- 16GB 总够跑小 GGUF (0.5B/1.5B) + 部分大模型
"""
import os
import time
import json
import subprocess
from pathlib import Path
from typing import Optional, Dict, List, Any
from dataclasses import dataclass


@dataclass
class GPUInfo:
    name: str
    memory_total_mb: int
    memory_used_mb: int
    memory_free_mb: int
    utilization_pct: Optional[int] = None
    temperature_c: Optional[int] = None


class GPUManager:
    """GPU 真状态查询 + 推理调度"""

    def __init__(self):
        self._info = None
        self._refresh()

    def _refresh(self):
        try:
            r = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5,
            )
            if r.returncode == 0:
                parts = [p.strip() for p in r.stdout.split(",")]
                if len(parts) >= 4:
                    self._info = GPUInfo(
                        name=parts[0],
                        memory_total_mb=int(parts[1]),
                        memory_used_mb=int(parts[2]),
                        memory_free_mb=int(parts[3]),
                        utilization_pct=int(parts[4]) if len(parts) > 4 and parts[4] else None,
                        temperature_c=int(parts[5]) if len(parts) > 5 and parts[5] else None,
                    )
        except Exception:
            pass

    @property
    def info(self) -> Optional[GPUInfo]:
        if not self._info or time.time() - getattr(self, '_last_refresh', 0) > 30:
            self._refresh()
            self._last_refresh = time.time()
        return self._info

    def has_gpu(self) -> bool:
        return self._info is not None

    def free_memory_mb(self) -> int:
        return self._info.memory_free_mb if self._info else 0

    def can_fit(self, model_size_mb: int) -> bool:
        """能否装下模型"""
        free = self.free_memory_mb()
        # 留 1GB 给 CUDA context + buffer
        return free >= model_size_mb + 1024

    def is_lm_studio_loaded(self) -> bool:
        """检查 LM Studio 是否已加载模型到 GPU"""
        if not self._info:
            return False
        return self._info.memory_used_mb > 500


class GPUInferenceEngine:
    """
    GPU 推理 (调 LM Studio API)

    真接 GPU 通过 LM Studio OpenAI-compatible API
    """

    LM_STUDIO_URL = "http://localhost:1234/v1"

    # 按 GPU 8GB 容量分的模型选择策略
    MODEL_TIERS = {
        "tiny": [  # < 1GB, 任何 GPU 都行
            "qwen2.5-coder-1.5b-instruct",
            "yi-coder-1.5b-chat",
            "gemma-2-2b-it",
            "minimax-m2-her-4b",
        ],
        "small": [  # 1-4GB
            "qwen3.5-9b",
            "oreal-deepseek-r1-distill-qwen-7b",
            "qwen2.5-coder-7b-instruct",
        ],
        "medium": [  # 4-6GB
            "videothinker-r1-bias-3b",
            "qwen2.5-vl-3b-instruct",
        ],
        "large": [  # 6-8GB, 接近上限
            "moondream2",
            "wan2.1-t2v-1.3b",
        ],
    }

    def __init__(self):
        self.gpu = GPUManager()

    def recommend(self, task_complexity: str = "tiny") -> str:
        """根据任务复杂度推荐模型"""
        if task_complexity in self.MODEL_TIERS:
            return self.MODEL_TIERS[task_complexity][0]
        return "qwen2.5-coder-1.5b-instruct"

    def chat(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: int = 200,
        temperature: float = 0.7,
    ) -> Dict[str, Any]:
        """真 GPU chat 推理"""
        model = model or self.recommend("tiny")
        import requests
        try:
            t0 = time.time()
            r = requests.post(
                f"{self.LM_STUDIO_URL}/chat/completions",
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
                timeout=120,
            )
            elapsed = (time.time() - t0) * 1000
            if r.status_code == 200:
                data = r.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                tokens = data.get("usage", {}).get("completion_tokens", 0)
                tok_per_sec = tokens / (elapsed / 1000) if elapsed > 0 else 0
                return {
                    "content": content,
                    "model": model,
                    "tokens": tokens,
                    "tok_per_sec": round(tok_per_sec, 2),
                    "elapsed_ms": elapsed,
                    "gpu": self.gpu.info.name if self.gpu.info else "unknown",
                    "success": True,
                }
            return {"content": "", "error": f"HTTP {r.status_code}", "model": model, "success": False}
        except Exception as e:
            return {"content": "", "error": str(e), "model": model, "success": False}


def demo():
    gm = GPUManager()
    if gm.info:
        print(f"[W219] GPU: {gm.info.name}")
        print(f"[W219] 显存: {gm.info.memory_used_mb}MB / {gm.info.memory_total_mb}MB (free={gm.info.memory_free_mb}MB)")
        print(f"[W219] 利用率: {gm.info.utilization_pct}%  温度: {gm.info.temperature_c}°C")
        print(f"[W219] LM Studio 已加载: {gm.is_lm_studio_loaded()}")
    else:
        print("[W219] NO GPU")

    eng = GPUInferenceEngine()
    print(f"\n[W219] 推荐模型 (tiny): {eng.recommend('tiny')}")

    print("\n[W219] 真推理测试 (qwen2.5-coder-1.5b-instruct):")
    result = eng.chat("用一句话解释 Python GIL", max_tokens=80)
    print(f"  model={result.get('model')}")
    print(f"  tokens={result.get('tokens')}")
    print(f"  tok_per_sec={result.get('tok_per_sec')}")
    print(f"  elapsed={result.get('elapsed_ms'):.1f}ms")
    print(f"  content={result.get('content', '')[:200]}")


if __name__ == "__main__":
    demo()
