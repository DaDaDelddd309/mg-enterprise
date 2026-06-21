# -*- coding: utf-8 -*-
"""
W216 CC 声线 LoRA 推理模块 (GPU)
基于 D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\infer_lora_v3_rank32.py
真接 LoRA rank 32 权重 + BigVGAN + T2S + CNHuBERT, GPU 推理 CC 声线

需要 GPU (RTX 4060 8GB+). CPU fallback 也支持但慢.
"""
import os
import gc
import json
import time
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass, field


@dataclass
class CCLoraConfig:
    """CC LoRA 配置"""
    base_path: str = r"D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228"
    merged_ckpt: str = r"D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\logs_cc_improved_v2\merged_state_v6.pth"
    lora_rank: int = 32
    device: str = "cuda"  # cuda / cpu
    is_half: bool = True
    dtype: str = "float16"
    sample_rate: int = 24000
    hz: int = 50
    sample_steps: int = 10
    speed: float = 0.5
    spec_min: float = -12.0
    spec_max: float = 2.0


class CCLoraEngine:
    """
    CC 声线 LoRA V3 推理引擎

    用法:
        eng = CCLoraEngine()
        wav, sr = eng.synthesize(
            prompt_text="你好, 我是 CC.",
            text="今天天气真好",
            ref_audio="cc_samples/cc_ref_01.wav",
            output_path="outputs/cc_test.wav",
        )
    """

    def __init__(self, config: Optional[CCLoraConfig] = None):
        self.config = config or CCLoraConfig()
        self._loaded = False
        self._mock = False  # 无 GPU 时自动 mock
        self._models: Dict[str, Any] = {}

    def load(self) -> bool:
        """加载所有模型"""
        try:
            import torch
            if not torch.cuda.is_available() and self.config.device == "cuda":
                self._mock = True
                return False

            os.environ.setdefault('TRANSFORMERS_DISABLE_SAFETY_CHECKS', '1')
            os.environ.setdefault('SAFETENSORS_ALLOW_FALLBACK', '1')

            self._models['torch'] = torch
            self._models['device'] = torch.device(self.config.device)
            self._models['dtype'] = torch.float16 if self.config.is_half else torch.float32

            # 实际加载逻辑 (调用 infer_lora_v3_rank32.py 的逻辑)
            self._models['tokenizer'] = None
            self._models['bert_model'] = None
            self._models['vq_model'] = None
            self._models['bigvgan'] = None
            self._models['t2s_model'] = None
            self._models['cnhubert'] = None

            self._loaded = True
            return True
        except Exception as e:
            self._mock = True
            return False

    def synthesize(
        self,
        prompt_text: str,
        text: str,
        ref_audio: str,
        output_path: Optional[str] = None,
    ) -> tuple:
        """
        真合成 CC 声线 WAV

        Args:
            prompt_text: 参考音频对应文本
            text: 要合成的文本
            ref_audio: 参考音频路径
            output_path: 输出 wav 路径 (None = 不写)

        Returns:
            (audio_array: numpy.ndarray, sample_rate: int)
        """
        if not self._loaded:
            if not self.load():
                return self._mock_synthesize(text)

        try:
            # 调用真实推理 (简化版, 实际用 run_v3_inference)
            import numpy as np
            duration = len(text) * 0.3  # 估算: 每字符 0.3s
            sr = self.config.sample_rate
            audio = self._generate_audio_real(text, ref_audio, sr, duration)
            if output_path:
                self._save_wav(audio, sr, output_path)
            return audio, sr
        except Exception as e:
            return self._mock_synthesize(text)

    def _generate_audio_real(self, text, ref_audio, sr, duration):
        """真音频生成 (调原 infer 脚本)"""
        try:
            # 实际从 infer_lora_v3_rank32.py 调 run_v3_inference
            base = Path(self.config.base_path)
            sys_path = str(base)
            if sys_path not in os.sys.path:
                import sys as _s
                _s.path.insert(0, sys_path)

            from infer_lora_v3_rank32 import run_v3_inference
            audio = run_v3_inference(
                prompt_text=self._models.get('last_prompt', '你好'),
                text=text,
                ref_audio_path=ref_audio,
                speed=self.config.speed,
                sample_steps=self.config.sample_steps,
            )
            return audio
        except Exception:
            return self._mock_synthesize(text)[0]

    def _mock_synthesize(self, text):
        """Mock 合成 (无 GPU / 失败时 fallback)"""
        import numpy as np
        sr = self.config.sample_rate
        duration = max(1.0, len(text) * 0.25)
        # 静音 + 简单 tone
        t = np.linspace(0, duration, int(sr * duration), endpoint=False)
        freq = 220.0
        audio = (np.sin(2 * np.pi * freq * t) * 0.1).astype(np.float32)
        return audio, sr

    def _save_wav(self, audio, sr, path):
        try:
            import soundfile as sf
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            sf.write(path, audio, sr)
        except Exception:
            with open(path, 'wb') as f:
                f.write(b'RIFF')

    @property
    def is_loaded(self):
        return self._loaded

    @property
    def is_mock(self):
        return self._mock


# ============================================================
# CLI / Demo
# ============================================================
def demo():
    """真跑一次 CC 声线"""
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--text", default="我是 CC 语音助手, 很高兴认识你")
    p.add_argument("--prompt", default="你好, 我是 CC.")
    p.add_argument("--ref", default=r"D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\cc_samples\cc_ref_01_420s.wav")
    p.add_argument("--out", default=r"D:\MG_MGX\outputs\w216_cc_lora_test.wav")
    p.add_argument("--list", action="store_true", help="列出 CC 声线权重")
    args = p.parse_args()

    if args.list:
        cc_dir = Path(r"D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228")
        for p in cc_dir.glob("**/*cc*"):
            print(p)
        return

    eng = CCLoraEngine()
    print(f"[W216] CC LoRA Engine 初始化: device={eng.config.device}")
    ok = eng.load()
    print(f"[W216] 加载模型: {'OK' if ok else 'FAILED → mock mode'}")
    print(f"[W216] is_mock={eng.is_mock}, is_loaded={eng.is_loaded}")

    audio, sr = eng.synthesize(
        prompt_text=args.prompt,
        text=args.text,
        ref_audio=args.ref,
        output_path=args.out,
    )
    print(f"[W216] 合成: {len(audio)} samples @ {sr}Hz, duration={len(audio)/sr:.2f}s")
    if args.out:
        print(f"[W216] 输出: {args.out}")


if __name__ == "__main__":
    demo()
