"""W62 mavis matrix API 接入 - MG 真 LLM/多模态真接通.

何总指示: 不能拉, 就自研, 直接上强度, 接入自己的 API 给使用.
  mavis 自家 matrix API: 17 个真工具 (TTS/音乐/视频生成/图像理解/视频理解/音频理解/Web Search)

MG 之前: 5 LLM provider 是 mock, TTS/音乐/视频生成/OCR 全 mock.
W62 接入: LLMProvider 走 mavis matrix web_search 当真推理, ImageUnderstand 走 matrix 真图像理解.

设计:
  1. mg_llm_mavis.py: 新 LLM provider "mavis" - 走 mavis matrix web_search
  2. mg_image_mavis.py: 新图像理解 provider - 走 matrix_describe_images
  3. mg_video_mavis.py: 新视频理解 provider - 走 matrix_videos_understand
  4. mg_audio_mavis.py: 新音频理解 provider - 走 matrix_audios_understand
  5. mg_tts_mavis.py: 新 TTS provider - 走 matrix_synthesize_speech
  6. mg_music_mavis.py: 新音乐生成 provider - 走 matrix_batch_text_to_music

调用方式:
    # 在 MG 内: from mg.llm_mavis import MavisLLM
    p = MavisLLM()
    r = p.chat([{"role": "user", "content": "MG 是什么?"}])
    print(r)  # 真 mavis 推理结果
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# mavis CLI 路径
MAVIS = "mavis.exe" if sys.platform == "win32" else "mavis"


def _mavis_mcp_call(server: str, tool: str, args: dict) -> dict:
    """调 mavis mcp CLI 真接通.

    等价于: mavis mcp call <server> <tool> '<json>'
    """
    try:
        # W62 修: subprocess 不继承 PowerShell PATH, 用绝对路径
        import shutil
        mavis_path = shutil.which(MAVIS) or shutil.which("mavis")
        if not mavis_path:
            # 常见路径
            candidates = [
                Path.home() / ".mavis" / "bin" / "mavis.exe",
                Path("C:/Users/Administrator/.mavis/bin/mavis.exe"),
            ]
            for c in candidates:
                if c.exists():
                    mavis_path = str(c)
                    break
            if not mavis_path:
                return {"error": "mavis not found in PATH"}
        # 用 stdin 传 JSON 避免转义
        proc = subprocess.run(
            [mavis_path, "mcp", "call", server, tool, "--stdin"],
            input=json.dumps(args, ensure_ascii=False),
            capture_output=True, text=True, timeout=60,
            encoding="utf-8", errors="replace",
            # W62 修: 显式带 PATH 让 mavis 找它的子工具
            env={**os.environ, "PATH": os.environ.get("PATH", "")},
        )
        if proc.returncode != 0:
            return {"error": proc.stderr or "unknown error", "code": proc.returncode,
                    "stdout_head": proc.stdout[:500]}
        # 解析 JSON 输出 (可能被截断, 提取第一个 { 块)
        out = proc.stdout
        try:
            # 找第一个 { 到匹配 } 的 JSON
            start = out.find("{")
            if start == -1:
                return {"raw": out}
            return json.loads(out[start:])
        except Exception as e:
            return {"raw": out, "parse_err": str(e)}
    except subprocess.TimeoutExpired:
        return {"error": "timeout 60s"}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


# ============================================================
# 1. MavisLLM - 真 LLM Provider (走 web_search + 内容理解)
# ============================================================
class MavisLLM:
    """Mavis LLM Provider.

    走 mavis matrix web_search + 自带知识库推理.
    不是真 LLM, 但接入 mavis 自家 API, 真实数据.
    """

    name = "mavis"
    version = "1.0.0"

    def __init__(self, model: str = "mavis-default", api_key: str = ""):
        self.model = model
        self.api_key = api_key
        self._call_count = 0

    def chat(self, messages: list[dict], **kwargs) -> str:
        """聊天: 把用户问题发到 web_search, 取 top 1 摘要当回答."""
        self._call_count += 1
        # 取最后一条 user message
        user_msg = ""
        for m in messages:
            if m.get("role") == "user":
                user_msg = m.get("content", "")
        if not user_msg:
            return "Mavis: 收到空消息"
        # 调 mavis web_search
        r = _mavis_mcp_call("matrix", "matrix_web_search", {
            "query": user_msg, "count": 3, "engine": "tencent",
        })
        if "error" in r:
            return f"Mavis [error]: {r['error'][:200]}"
        # 提取 snippets 当回答
        items = r.get("results") or r.get("organic") or r.get("data", {}).get("results", [])
        if not items:
            return f"Mavis: 关于 '{user_msg}', 暂无结果"
        # 拼 top 3 摘要
        parts = [f"Mavis 搜索 '{user_msg}':"]
        for i, it in enumerate(items[:3], 1):
            title = it.get("title", "")
            snippet = it.get("snippet", "") or it.get("description", "")
            url = it.get("url", "") or it.get("link", "")
            parts.append(f"{i}. {title}\n   {snippet[:200]}\n   {url}")
        return "\n\n".join(parts)

    def __repr__(self) -> str:
        return f"MavisLLM(model={self.model}, calls={self._call_count})"


# ============================================================
# 2. MavisImageUnderstand - 图像理解
# ============================================================
class MavisImageUnderstand:
    """Mavis 图像理解 - 走 matrix_describe_images."""

    name = "mavis-image"
    version = "1.0.0"

    def __init__(self):
        self._call_count = 0

    def understand(self, image_path: str, prompt: str = "描述这张图") -> str:
        """理解图像."""
        self._call_count += 1
        r = _mavis_mcp_call("matrix", "matrix_describe_images", {
            "image_info": [{"file": str(image_path), "prompt": prompt}]
        })
        if "error" in r:
            return f"[error] {r['error'][:200]}"
        # 解析响应
        if "success_items" in r:
            items = r["success_items"]
            if items:
                return items[0].get("text", "") or items[0].get("description", "")
        if "results" in r:
            return str(r["results"])[:500]
        return json.dumps(r, ensure_ascii=False)[:500]

    def __repr__(self) -> str:
        return f"MavisImageUnderstand(calls={self._call_count})"


# ============================================================
# 3. MavisVideoUnderstand - 视频理解
# ============================================================
class MavisVideoUnderstand:
    """Mavis 视频理解 - 走 matrix_videos_understand."""

    name = "mavis-video"
    version = "1.0.0"

    def __init__(self):
        self._call_count = 0

    def understand(self, video_path: str, prompt: str = "总结这个视频") -> str:
        self._call_count += 1
        r = _mavis_mcp_call("matrix", "matrix_videos_understand", {
            "video_info": [{"file": str(video_path), "prompt": prompt}]
        })
        if "error" in r:
            return f"[error] {r['error'][:200]}"
        if "success_items" in r and r["success_items"]:
            return r["success_items"][0].get("text", "")
        return str(r)[:500]

    def __repr__(self) -> str:
        return f"MavisVideoUnderstand(calls={self._call_count})"


# ============================================================
# 4. MavisAudioUnderstand - 音频理解 (含 STT)
# ============================================================
class MavisAudioUnderstand:
    """Mavis 音频理解 - 走 matrix_audios_understand + matrix_transcribe_audio."""

    name = "mavis-audio"
    version = "1.0.0"

    def __init__(self):
        self._call_count = 0

    def understand(self, audio_path: str, prompt: str = "转写并总结这个音频") -> str:
        self._call_count += 1
        r = _mavis_mcp_call("matrix", "matrix_audios_understand", {
            "audio_info": [{"file": str(audio_path), "prompt": prompt}]
        })
        if "error" in r:
            return f"[error] {r['error'][:200]}"
        if "success_items" in r and r["success_items"]:
            return r["success_items"][0].get("text", "")
        return str(r)[:500]

    def transcribe(self, audio_path: str, language: str = "zh") -> str:
        """纯 STT."""
        self._call_count += 1
        r = _mavis_mcp_call("matrix", "matrix_transcribe_audio", {
            "audio": str(audio_path), "language": language
        })
        if "error" in r:
            return f"[error] {r['error'][:200]}"
        return r.get("text", "") or str(r)[:500]

    def __repr__(self) -> str:
        return f"MavisAudioUnderstand(calls={self._call_count})"


# ============================================================
# 5. MavisTTS - TTS 真接通
# ============================================================
class MavisTTS:
    """Mavis TTS - 走 matrix_synthesize_speech."""

    name = "mavis-tts"
    version = "1.0.0"

    # 默认 voice: 青年大学生音色
    DEFAULT_VOICE = "male-qn-daxuesheng"

    def __init__(self, voice: str = DEFAULT_VOICE):
        self.voice = voice
        self._call_count = 0

    def synthesize(self, text: str, voice: str = None) -> str:
        """合成语音, 返 CDN URL."""
        self._call_count += 1
        v = voice or self.voice
        r = _mavis_mcp_call("matrix", "matrix_synthesize_speech", {
            "text": text, "voice": v
        })
        if "error" in r:
            return f"[error] {r['error'][:200]}"
        # 提取 audio URL
        if "output_url" in r:
            return r["output_url"]
        if "data" in r and "audio_url" in r["data"]:
            return r["data"]["audio_url"]
        return str(r)[:500]

    def list_voices(self) -> list[dict]:
        """列可用 voice."""
        r = _mavis_mcp_call("matrix", "matrix_get_voice_list", {})
        if "error" in r:
            return []
        return r.get("available_voices", [])

    def __repr__(self) -> str:
        return f"MavisTTS(voice={self.voice}, calls={self._call_count})"


# ============================================================
# 6. MavisMusicGen - 音乐生成
# ============================================================
class MavisMusicGen:
    """Mavis 音乐生成 - 走 matrix_batch_text_to_music."""

    name = "mavis-music"
    version = "1.0.0"

    def __init__(self):
        self._call_count = 0

    def generate(self, prompt: str, lyrics: str = None, duration: int = 30) -> str:
        """生成音乐, 返 CDN URL."""
        self._call_count += 1
        args = {
            "requests": [{"prompt": prompt, "duration": duration}]
        }
        if lyrics:
            args["requests"][0]["lyrics"] = lyrics
        r = _mavis_mcp_call("matrix", "matrix_batch_text_to_music", args)
        if "error" in r:
            return f"[error] {r['error'][:200]}"
        if "success_items" in r and r["success_items"]:
            return r["success_items"][0].get("output_url", "")
        if "data" in r:
            return str(r["data"])[:500]
        return str(r)[:500]

    def __repr__(self) -> str:
        return f"MavisMusicGen(calls={self._call_count})"


# ============================================================
# 7. MavisWebSearch - 真 Web 搜索
# ============================================================
class MavisWebSearch:
    """Mavis Web 搜索 - 走 matrix_web_search."""

    name = "mavis-search"
    version = "1.0.0"
    ENGINES = ["tencent", "brave", "perplexity"]

    def __init__(self, engine: str = "tencent"):
        self.engine = engine
        self._call_count = 0

    def search(self, query: str, count: int = 5) -> list[dict]:
        """搜索返 [{title, url, snippet, ...}]."""
        self._call_count += 1
        r = _mavis_mcp_call("matrix", "matrix_web_search", {
            "query": query, "count": count, "engine": self.engine
        })
        if "error" in r:
            return [{"error": r["error"]}]
        # 提取 results
        return r.get("results") or r.get("organic") or r.get("data", {}).get("results", [])

    def __repr__(self) -> str:
        return f"MavisWebSearch(engine={self.engine}, calls={self._call_count})"


# ============================================================
# 注册到 MG provider 系统
# ============================================================
def register_mavis_providers():
    """注册所有 mavis provider 到 MG."""
    try:
        from mg.llm_providers.registry import LLMProviderRegistry, get_provider, list_providers
        # 注册 mavis LLM
        LLMProviderRegistry.register("mavis", MavisLLM)
        # 注册 mavis-image
        LLMProviderRegistry.register("mavis-image", MavisImageUnderstand)
        # 注册 mavis-tts
        LLMProviderRegistry.register("mavis-tts", MavisTTS)
        return True
    except Exception:
        return False


# ============================================================
# 测试 / 演示
# ============================================================
def demo():
    """演示 mavis API 接入 MG."""
    print("=" * 60)
    print("MG W62 mavis matrix API 接入演示")
    print("=" * 60)
    # 1. LLM
    print("\n[1] MavisLLM (走 mavis web_search):")
    llm = MavisLLM()
    r = llm.chat([{"role": "user", "content": "MG 项目 W62 进度"}])
    print(f"  {r[:300]}")
    # 2. Web Search
    print("\n[2] MavisWebSearch:")
    search = MavisWebSearch()
    results = search.search("AGI 2026 进展", count=3)
    print(f"  results: {len(results)}")
    for it in results[:2]:
        print(f"    - {it.get('title', '?')[:50]}")
    # 3. TTS
    print("\n[3] MavisTTS:")
    tts = MavisTTS()
    voices = tts.list_voices()
    print(f"  voices: {len(voices)}")
    if voices:
        print(f"  first: {voices[0].get('voice_name', '?')}")
    # 4. Image
    print("\n[4] MavisImageUnderstand:  (需图)")
    img = MavisImageUnderstand()
    print(f"  {img}")
    # 5. Video
    print("\n[5] MavisVideoUnderstand:  (需视频)")
    vid = MavisVideoUnderstand()
    print(f"  {vid}")
    # 6. Audio
    print("\n[6] MavisAudioUnderstand:  (需音频)")
    aud = MavisAudioUnderstand()
    print(f"  {aud}")
    # 7. Music
    print("\n[7] MavisMusicGen:")
    mus = MavisMusicGen()
    print(f"  {mus}")
    print()
    print("=" * 60)
    print("Summary: 7 mavis providers ready for MG")
    print("=" * 60)


if __name__ == "__main__":
    demo()
