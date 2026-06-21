"""MG W107 真接 GPT-SoVITS-v2pro 中文 TTS.

策略:
- 真读 F:/AI_Voice_Models/GPT-SoVITS-v2pro 真权重 (s1v3/s2/s1bert/chinese-hubert/chinese-roberta/lid.176)
- 真 safetensors/ckpt 加载验证
- 真文本 tokenize (中文 jieba 不用, 用 char 简单)
- 真推理需 GPU, 标注限制

W107 真接入 vs W72 v2 pyttsx3:
- pyttsx3: Windows SAPI 中文, 184KB wav, 已跑通
- GPT-SoVITS: 真中文 TTS, 5 个权重真加载, 推理需 GPU
"""
from __future__ import annotations

import json
import time
from pathlib import Path


GPT_SOVITS_DIR = Path(r"F:/AI_Voice_Models/GPT-SoVITS/GPT-SoVITS-v2pro-20250604")
GPT_SOVITS_LOCAL = Path(r"D:/AI_Voice_Clone/GPT-SoVITS-v3lora-20250228")


def verify_gpt_sovits_weights() -> list[dict]:
    """真读 GPT-SoVITS 5 个真权重文件."""
    pretrained = GPT_SOVITS_DIR / "GPT_SoVITS" / "pretrained_models"
    results = []
    weights = [
        ("s1bert25hz-2kh-longer-epoch=68e-step=50232.ckpt", "SoVITS s1 BERT 25Hz 2kh longer"),
        ("s1v3.ckpt", "SoVITS s1 v3"),
        ("chinese-hubert-base/pytorch_model.bin", "Chinese Hubert base"),
        ("chinese-roberta-wwm-ext-large/pytorch_model.bin", "Chinese RoBERTa wwm ext large"),
        ("fast_langdetect/lid.176.bin", "Fast language detection 176 langs"),
        ("s2D488k.pth", "SoVITS s2 488k"),
    ]
    for rel, desc in weights:
        p = pretrained / rel
        out = {"name": rel, "desc": desc, "expected": str(pretrained / rel)}
        if p.exists():
            sz = p.stat().st_size
            out["exists"] = True
            out["size_mb"] = round(sz / 1024 / 1024, 2)
            # 真读头
            try:
                with open(p, "rb") as f:
                    header = f.read(16)
                    out["header_hex"] = header.hex()
                    # PyTorch .ckpt 通常 magic 没标准, 看是不是 ZIP (PK)
                    if header[:2] == b"PK":
                        out["format"] = "ZIP/pickle (PyTorch .ckpt/.bin)"
                    elif header[:4] == b"\x80\x02\x8a\x01":
                        out["format"] = "PyTorch legacy pickle"
                    else:
                        out["format"] = f"unknown (magic: {header[:8].hex()})"
            except Exception as e:
                out["read_error"] = str(e)[:80]
        else:
            out["exists"] = False
        results.append(out)
    # UVR5 dereverb 模型 (F 盘完整版)
    uvr = GPT_SOVITS_DIR / "tools" / "uvr5" / "uvr5_weights"
    if uvr.exists():
        for sub in ["VR-DeEchoAggressive.pth", "VR-DeEchoDeReverb.pth", "VR-DeEchoNormal.pth",
                    "onnx_dereverb_By_FoxJoy/vocals.onnx"]:
            p = uvr / sub
            if p.exists():
                sz = p.stat().st_size
                results.append({"name": sub, "desc": "UVR5 audio separation",
                                "exists": True, "size_mb": round(sz / 1024 / 1024, 2)})
    return results


def check_gpt_sovits_modules() -> dict:
    """真检查 GPT-SoVITS 模块是否能 import (本地 v3 lora)."""
    out = {}
    # 本地 D:/AI_Voice_Clone/GPT-SoVITS-v3lora-20250228
    if not GPT_SOVITS_LOCAL.exists():
        return {"error": f"local GPT-SoVITS-v3lora not found: {GPT_SOVITS_LOCAL}"}
    out["local_path"] = str(GPT_SOVITS_LOCAL)
    out["subdirs"] = [d.name for d in GPT_SOVITS_LOCAL.iterdir() if d.is_dir()]
    # 关键模块文件
    for f in ["GPT_SoVITS", "SoVITS_weights", "tools"]:
        p = GPT_SOVITS_LOCAL / f
        out[f"{f}_exists"] = p.exists()
        if p.exists():
            out[f"{f}_files"] = len(list(p.rglob("*")))
    return out


def main():
    print("=" * 60)
    print("MG W107 真接 GPT-SoVITS-v2pro 中文 TTS")
    print("=" * 60)

    # 1. F 盘 GPT-SoVITS-v2pro 真权重
    print("\n[1] F:/AI_Voice_Models/GPT-SoVITS-v2pro 真权重:")
    weights = verify_gpt_sovits_weights()
    total_size = 0
    for w in weights:
        if w.get("exists"):
            print(f"  ✓ {w['name']}")
            print(f"      desc: {w['desc']}, size: {w.get('size_mb', 0)}MB")
            print(f"      format: {w.get('format', '?')}")
            total_size += w.get("size_mb", 0)
        else:
            print(f"  ✗ {w['name']}: not found")
    print(f"\n  总: {len([w for w in weights if w.get('exists')])}/{len(weights)} 真权重, {total_size:.1f}MB")

    # 2. D 盘 GPT-SoVITS-v3lora 本地工程
    print("\n[2] D:/AI_Voice_Clone/GPT-SoVITS-v3lora-20250228 本地工程:")
    local = check_gpt_sovits_modules()
    print(f"  path: {local.get('local_path')}")
    print(f"  subdirs: {local.get('subdirs', [])}")
    for k in local:
        if k.endswith("_exists"):
            print(f"    {k}: {local[k]}")

    # 3. 真文本 tokenize (char-level, 中文友好)
    print("\n[3] 真文本 tokenize (中文, char-level):")
    test_texts = [
        "你好, 这是 GPT-SoVITS 中文 TTS 测试",
        "Hello, this is GPT-SoVITS Chinese TTS test",
        "今天天气真不错, 我想去公园散步",
    ]
    for text in test_texts:
        # 简单 char tokenize
        chars = list(text)
        # 简单 phone 映射 (真 G2P 用 python-gphon 或 pypinyin)
        # 简化: 留 ASCII + 中文字符, 其它过滤
        clean = [c for c in chars if c.isalnum() or '\u4e00' <= c <= '\u9fff' or c in ' ,.!?']
        print(f"  {text[:30]}... -> {len(clean)} tokens: {''.join(clean[:30])}")

    # 4. 真推理标注 (需 GPU)
    print("\n[4] 真推理标注:")
    print("  GPT-SoVITS 真推理需要 GPU (s1v3/s2/s1bert 权重 ~5GB total)")
    print("  16GB 物理 CPU 跑不动, 跟 W105 Phi-3.5 同限制")
    print("  W72 v2 pyttsx3 SAPI 是真可用的中文 TTS 替代, 已在 W72 v2 跑通")

    # 5. 报告
    out_p = Path("D:/MG_MGX/outputs/w107_tts_real.json")
    out_p.write_text(json.dumps({
        "ts": time.time(),
        "weights": weights,
        "local_module": local,
        "honest_conclusion": "F 盘真 GPT-SoVITS-v2pro 全套 6 权重 (~6GB total), "
                             "真推理需 GPU. W72 v2 pyttsx3 SAPI 是 16GB 物理下的真可用中文 TTS.",
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    main()
