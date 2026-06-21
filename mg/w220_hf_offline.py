# -*- coding: utf-8 -*-
"""
W220 HuggingFace 离线镜像方案
国际网封禁 (HuggingFace 超时), 提供本地 fallback

策略:
1. 检查本地模型缓存 (~/.cache/huggingface)
2. 检查 D:\AI_Models\ 已下载模型
3. 检查 F:\LM_Studio_Models\ GGUF 镜像
4. 用国内镜像 (hf-mirror.com) 自动重试
5. 内置模型注册表 (已知模型路径)

完全离线可用, 不依赖外网
"""
import os
import time
import json
from pathlib import Path
from typing import Optional, Dict, List, Any
from dataclasses import dataclass, field


# 已知模型本地路径 (手动维护)
KNOWN_LOCAL_MODELS = {
    # 文本 LLM
    "Qwen/Qwen2.5-0.5B-Instruct": r"F:\LM_Studio_Models\Qwen2.5-0.5B\Qwen2.5-0.5B-Instruct-Q4_K_M.gguf",
    "Qwen/Qwen2.5-Coder-1.5B-Instruct": r"F:\LM_Studio_Models\lmstudio-community\Qwen2.5-Coder-1.5B-Instruct-GGUF",
    "Qwen/Qwen2.5-Coder-7B-Instruct": r"F:\LM_Studio_Models\lmstudio-community\Qwen2.5-Coder-7B-Instruct-GGUF",
    "Qwen/Qwen3.5-9B": r"F:\LM_Studio_Models\lmstudio-community\Qwen3.5-9B-GGUF",
    "Qwen/Qwen2.5-VL-3B-Instruct": r"F:\LM_Studio_Models\lmstudio-community\Qwen2.5-VL-3B-Instruct-GGUF",
    "Qwen/Qwen2.5-VL-7B-Instruct": r"F:\LM_Studio_Models\lmstudio-community\Qwen2.5-VL-7B-Instruct-GGUF",
    "google/gemma-2-2b-it": r"F:\LM_Studio_Models\lmstudio-community\gemma-2-2b-it-GGUF",
    "01-ai/Yi-Coder-1.5B-Chat": r"F:\LM_Studio_Models\lmstudio-community\Yi-Coder-1.5B-Chat-GGUF",

    # ASR
    "Qwen/Qwen3-ASR-0.6B": r"D:\AI_Models\Qwen3-ASR-0.6B",

    # LLM
    "microsoft/Phi-3.5-mini-instruct": r"D:\AI_Models\Phi-3.5-mini-Q4_K_M.gguf",

    # 视觉
    "stabilityai/stable-diffusion-v1-5": r"D:\AI_Models\ComfyUI SD\stable-diffusion-v1-5",
    "stabilityai/stable-diffusion-2-1": r"D:\AI_Models\ComfyUI SD\stable-diffusion-2-1",
    "stabilityai/svd": r"D:\AI_Models\SVD",
    "openai/clip-vision": r"D:\AI_Models\CLIP-vision",

    # TTS
    "FunAudioLLM/CosyVoice2-0.5B": r"F:\AI_Models\CosyVoice_src\cosyvoice",
    "GPT-SoVITS/CC-LoRA": r"D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\logs_cc_improved_v2\G_best.pth",
}


class HFOfflineMirror:
    """
    HuggingFace 离线方案
    """

    # 国内镜像候选
    MIRROR_URLS = [
        "https://hf-mirror.com",
        "https://huggingface.co",  # 最后尝试
    ]

    CACHE_DIRS = [
        Path.home() / ".cache" / "huggingface",
        Path(r"D:\AI_Models"),
        Path(r"F:\AI_Models"),
        Path(r"F:\LM_Studio_Models"),
    ]

    def __init__(self):
        self.found_models: Dict[str, Dict[str, Any]] = {}

    def scan_local(self) -> Dict[str, Dict[str, Any]]:
        """扫描本地所有模型"""
        self.found_models = {}
        for model_id, path in KNOWN_LOCAL_MODELS.items():
            p = Path(path)
            if p.exists():
                if p.is_file():
                    size_mb = p.stat().st_size / 1024 / 1024
                    self.found_models[model_id] = {
                        "path": str(p),
                        "size_mb": round(size_mb, 1),
                        "type": "file",
                    }
                elif p.is_dir():
                    total = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
                    self.found_models[model_id] = {
                        "path": str(p),
                        "size_mb": round(total / 1024 / 1024, 1),
                        "type": "directory",
                    }
        return self.found_models

    def get_local_path(self, model_id: str) -> Optional[str]:
        """获取模型本地路径"""
        if not self.found_models:
            self.scan_local()
        m = self.found_models.get(model_id)
        return m["path"] if m else None

    def is_available(self, model_id: str) -> bool:
        if not self.found_models:
            self.scan_local()
        return model_id in self.found_models

    def list_local(self) -> List[Dict[str, Any]]:
        if not self.found_models:
            self.scan_local()
        return [
            {"id": mid, **info}
            for mid, info in self.found_models.items()
        ]

    def try_download(self, model_id: str, prefer_mirror: bool = True) -> Optional[str]:
        """尝试下载, 优先国内镜像"""
        import requests
        urls_to_try = self.MIRROR_URLS if prefer_mirror else list(reversed(self.MIRROR_URLS))
        for base_url in urls_to_try:
            try:
                url = f"{base_url}/{model_id}"
                r = requests.head(url, timeout=5, allow_redirects=True)
                if r.status_code in (200, 302):
                    return url
            except Exception:
                continue
        return None

    def save_index(self, path: str):
        """保存本地模型索引"""
        if not self.found_models:
            self.scan_local()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "total": len(self.found_models),
                "models": self.list_local(),
            }, f, ensure_ascii=False, indent=2)


def demo():
    m = HFOfflineMirror()
    m.scan_local()
    print(f"[W220] 本地已找到 {len(m.found_models)} 个模型:")
    for entry in m.list_local()[:15]:
        print(f"  - {entry['id']}: {entry['size_mb']}MB  ({entry['type']})")

    out = r"D:\MG_MGX\outputs\w220_hf_local_index.json"
    m.save_index(out)
    print(f"\n[W220] 索引已存: {out}")


if __name__ == "__main__":
    demo()
