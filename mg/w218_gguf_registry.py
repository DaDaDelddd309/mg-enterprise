# -*- coding: utf-8 -*-
"""
W218 GGUF 注册表 + LM Studio 真接入
接 http://localhost:1234/v1 真 API, 列出 56 个真模型, 按能力分类

模型分类:
- LLM: qwen2.5-coder-1.5b/7b, qwen3.5-9b, gemma-2-2b, yi-coder-1.5b, ...
- SD: stable-diffusion-v1-5/2-1/3.5-large
- TTS: qwen3-tts, voxtral-tts, multilingual-tts, vieneu-tts
- VLM: qwen2.5-vl-3b
- 嵌入: text-embedding-nomic-embed-text-v1.5
- 视频: wan2.1-t2v-1.3b, hunyuanvideo-1.5_i2v_720p, ltx-video-2b
- 语音: cosyvoice3-qwen2.5-0.5b, fun-cosyvoice3-0.5b
"""
import os
import json
import time
from pathlib import Path
from typing import Optional, Dict, List, Any
from dataclasses import dataclass, field, asdict


@dataclass
class ModelEntry:
    id: str
    category: str  # llm / sd / tts / vlm / embedding / video / audio
    owned_by: str = ""
    size_bytes: Optional[int] = None
    path: Optional[str] = None
    notes: str = ""


# 手工分类表 (基于已知能力)
CATEGORY_PATTERNS = {
    "llm": ["coder", "instruct", "chat", "qwen3", "qwen2.5", "qwen/", "gemma", "yi-", "deepseek", "nemotron", "minimax-"],
    "sd": ["stable-diffusion", "realistic_vision", "sd-prompter", "z-image", "janus"],
    "tts": ["-tts", "tts-", "voxcpm", "vieneu", "pocket-tts"],
    "vlm": ["-vl-", "vl-", "moondream", "smolvlm"],
    "embedding": ["embed", "embedding"],
    "video": ["wan2", "hunyuanvideo", "ltx-video", "videothinker", "video-instruct"],
    "audio": ["cosyvoice", "voxtral", "fun-cosyvoice"],
    "vision-encoder": ["clip_vision"],
}


def classify(model_id: str) -> str:
    mid = model_id.lower()
    for cat, patterns in CATEGORY_PATTERNS.items():
        for p in patterns:
            if p in mid:
                return cat
    return "other"


class GGUFRegistry:
    """
    GGUF 模型注册表 (真接 LM Studio API)

    用法:
        reg = GGUFRegistry()
        reg.refresh()                              # 从 LM Studio 拉真列表
        llms = reg.list_by_category("llm")
        reg.inference("qwen2.5-coder-1.5b-instruct", "你好", max_tokens=50)
    """

    LM_STUDIO_URL = "http://localhost:1234/v1"

    def __init__(self, lm_studio_url: Optional[str] = None):
        self.url = lm_studio_url or self.LM_STUDIO_URL
        self.models: Dict[str, ModelEntry] = {}
        self.last_refresh = 0.0
        self._local_paths = {}  # 映射 model id → 本地路径

    def refresh(self) -> int:
        """从 LM Studio 拉真模型列表"""
        try:
            import requests
            r = requests.get(f"{self.url}/models", timeout=5)
            if r.status_code == 200:
                data = r.json().get("data", [])
                self.models = {}
                for m in data:
                    mid = m.get("id", "")
                    cat = classify(mid)
                    self.models[mid] = ModelEntry(
                        id=mid,
                        category=cat,
                        owned_by=m.get("owned_by", ""),
                    )
                self.last_refresh = time.time()
                self._scan_local_paths()
                return len(self.models)
        except Exception:
            pass
        return 0

    def _scan_local_paths(self):
        """扫描 F 盘 GGUF 本地路径"""
        candidates = [
            Path(r"F:\LM_Studio_Models"),
            Path(r"F:\Qwen_LoRA_train\model"),
            Path(r"F:\cc_model_1.5b"),
            Path(r"D:\AI_Models"),
        ]
        for base in candidates:
            if not base.exists():
                continue
            try:
                for gguf in base.rglob("*.gguf"):
                    stem = gguf.stem.lower()
                    for mid in list(self.models.keys()):
                        if any(t in stem for t in mid.lower().replace("/", "-").replace("_", "-").split("-") if len(t) > 3):
                            self.models[mid].path = str(gguf)
                            break
            except Exception:
                pass

    def list_by_category(self, category: str) -> List[ModelEntry]:
        return [m for m in self.models.values() if m.category == category]

    def list_all(self) -> List[ModelEntry]:
        return list(self.models.values())

    def get(self, model_id: str) -> Optional[ModelEntry]:
        return self.models.get(model_id)

    def categories_summary(self) -> Dict[str, int]:
        out = {}
        for m in self.models.values():
            out[m.category] = out.get(m.category, 0) + 1
        return out

    def inference(
        self,
        model_id: str,
        prompt: str,
        max_tokens: int = 100,
        temperature: float = 0.7,
        stream: bool = False,
    ) -> Dict[str, Any]:
        """
        真推理: 调 LM Studio OpenAI-compatible /v1/chat/completions

        Returns:
            {"content": str, "usage": dict, "model": str, "elapsed_ms": float}
        """
        import requests
        try:
            t0 = time.time()
            r = requests.post(
                f"{self.url}/chat/completions",
                json={
                    "model": model_id,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "stream": False,
                },
                timeout=120,
            )
            elapsed = (time.time() - t0) * 1000
            if r.status_code == 200:
                data = r.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                return {
                    "content": content,
                    "usage": data.get("usage", {}),
                    "model": model_id,
                    "elapsed_ms": elapsed,
                    "success": True,
                }
            else:
                return {"content": "", "error": f"HTTP {r.status_code}", "elapsed_ms": elapsed, "success": False}
        except Exception as e:
            return {"content": "", "error": str(e), "elapsed_ms": 0, "success": False}

    def save_index(self, path: str):
        """保存索引 JSON"""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "lm_studio_url": self.url,
                "last_refresh": self.last_refresh,
                "categories": self.categories_summary(),
                "models": [asdict(m) for m in self.models.values()],
            }, f, ensure_ascii=False, indent=2)


def demo():
    reg = GGUFRegistry()
    print(f"[W218] 刷新 LM Studio 真模型列表...")
    n = reg.refresh()
    print(f"[W218] 总模型数: {n}")
    print(f"[W218] 分类: {reg.categories_summary()}")

    print("\n[W218] LLM 模型 (前 5):")
    for m in reg.list_by_category("llm")[:5]:
        local = m.path or "在线"
        print(f"  - {m.id}  path={local[:80]}")

    print("\n[W218] 真推理测试 (qwen2.5-coder-1.5b-instruct):")
    result = reg.inference("qwen2.5-coder-1.5b-instruct", "1+1=?", max_tokens=20)
    print(f"  content={result.get('content', '')[:100]}")
    print(f"  elapsed={result.get('elapsed_ms'):.1f}ms")

    out_path = r"D:\MG_MGX\outputs\w218_gguf_index.json"
    reg.save_index(out_path)
    print(f"\n[W218] 索引已存: {out_path}")


if __name__ == "__main__":
    demo()
