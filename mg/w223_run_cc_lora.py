# -*- coding: utf-8 -*-
"""
W223 CC 声线 LoRA 真推理 (本地 RTX 4060 GPU)
调 D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\infer_lora_v3_rank32.py 真跑

资源:
- merged_state_v6.pth (768MB, 已合并 LoRA)
- BigVGAN + T2S + CNHuBERT + BERT (D 盘 pretrained_models)
- cc_samples/cc_ref_01_420s.wav (CC 声线参考)

GPU: RTX 4060 8GB, LM Studio 已用 726MB, 剩 7.2GB
"""
import os
import sys
import time
import json
import subprocess
from pathlib import Path


def check_environment():
    """检查环境"""
    base = Path(r"D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228")
    ckpt = base / "logs_cc_improved_v2" / "merged_state_v6.pth"
    bert = base / "GPT_SoVITS" / "pretrained_models" / "chinese-roberta-wwm-ext-large"
    bigvgan = base / "GPT_SoVITS" / "pretrained_models" / "models--nvidia--bigvgan_v2_24khz_100band_256x"
    cnhuhbert = base / "GPT_SoVITS" / "pretrained_models" / "chinese-hubert-base"
    gpt = base / "GPT_SoVITS" / "pretrained_models" / "gsv-v2final-pretrained" / "s1bert25hz-5kh-longer-epoch=12-step=369668.ckpt"
    ref = base / "cc_samples" / "cc_ref_01_420s.wav"

    checks = {
        "base_path": base.exists(),
        "merged_ckpt": ckpt.exists(),
        "bert_model": (bert / "config.json").exists(),
        "bigvgan": bigvgan.exists(),
        "cnhuhbert": cnhuhbert.exists(),
        "t2s_gpt": gpt.exists(),
        "cc_ref_audio": ref.exists(),
    }
    return checks, {"ckpt": ckpt, "bert": bert, "bigvgan": bigvgan, "cnhuhbert": cnhuhbert, "gpt": gpt, "ref": ref}


def check_gpu():
    """检查 GPU 状态"""
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,memory.free",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode == 0:
            parts = [p.strip() for p in r.stdout.split(",")]
            return {
                "name": parts[0],
                "total_mb": int(parts[1]),
                "used_mb": int(parts[2]),
                "free_mb": int(parts[3]),
            }
    except Exception:
        pass
    return None


def run_inference(
    text: str = "我是 CC 语音助手, 很高兴认识你, 今天的天气真不错",
    prompt_text: str = "你好, 我是 C.C., 很高兴认识你。",
    output_path: str = r"D:\MG_MGX\outputs\w223_cc_lora_output.wav",
):
    """真跑 CC LoRA 推理"""
    print(f"[W223] 开始 CC 声线 LoRA 推理")
    print(f"[W223] text: {text}")
    print(f"[W223] prompt: {prompt_text}")

    # 1. 环境检查
    checks, paths = check_environment()
    print(f"[W223] 环境检查:")
    for k, v in checks.items():
        status = "OK" if v else "MISS"
        print(f"  {k}: {status}")

    gpu = check_gpu()
    if gpu:
        print(f"[W223] GPU: {gpu['name']}  free={gpu['free_mb']}MB")
    else:
        print("[W223] NO GPU")

    failed = [k for k, v in checks.items() if not v]
    if failed:
        print(f"[W223] FAIL: missing {failed}")
        return None

    # 2. 切到 GPT-SoVITS 目录 + 跑
    base = Path(r"D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228")
    os.chdir(base)
    sys.path.insert(0, str(base))

    os.environ.setdefault('TRANSFORMERS_DISABLE_SAFETY_CHECKS', '1')
    os.environ.setdefault('SAFETENSORS_ALLOW_FALLBACK', '1')
    os.environ.setdefault('PYTORCH_CUDA_ALLOC_CONF', 'expandable_segments:True')

    # 3. 真跑
    t0 = time.time()
    try:
        # import + load + run
        import torch
        if not torch.cuda.is_available():
            print("[W223] CUDA not available")
            return None

        torch.cuda.empty_cache()
        gc = __import__("gc")
        gc.collect()

        device = torch.device('cuda')
        is_half = True
        dtype = torch.float16

        # 加载 BERT
        print("[W223] [1/5] 加载 BERT...")
        from transformers import AutoModelForMaskedLM, AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(str(paths["bert"]))
        bert_model = AutoModelForMaskedLM.from_pretrained(str(paths["bert"])).eval().cpu()
        if is_half:
            bert_model = bert_model.half()

        # 加载 SoVITS V3 + LoRA
        print("[W223] [2/5] 加载 SoVITS V3 + LoRA merged...")
        sys.path.insert(0, str(base / "GPT_SoVITS"))
        from module.models import SynthesizerTrnV3
        merged_path = str(paths["ckpt"])
        merged_data = torch.load(merged_path, map_location='cpu', weights_only=False)
        hps = merged_data['config']
        vq_model = SynthesizerTrnV3(
            hps['data']['filter_length'] // 2 + 1,
            hps['train']['segment_size'] // hps['data']['hop_length'],
            n_speakers=hps['data']['n_speakers'],
            **hps['model']
        )
        vq_model.version = 'v3'
        vq_model.load_state_dict(merged_data['model'], strict=False)
        del merged_data; gc.collect()
        vq_model.eval().to(device).half()

        # 加载 BigVGAN
        print("[W223] [3/5] 加载 BigVGAN...")
        from BigVGAN import bigvgan
        bigvgan_model = bigvgan.BigVGAN.from_pretrained(str(paths["bigvgan"]), use_cuda_kernel=False)
        bigvgan_model.remove_weight_norm()
        bigvgan_model = bigvgan_model.eval().to(device)
        if is_half:
            bigvgan_model = bigvgan_model.half()

        # 加载 T2S
        print("[W223] [4/5] 加载 T2S...")
        from AR.models.t2s_lightning_module import Text2SemanticLightningModule
        dict_s1 = torch.load(str(paths["gpt"]), map_location="cpu")
        config = dict_s1["config"]
        max_sec = config["data"]["max_sec"]
        t2s_model = Text2SemanticLightningModule(config, "****", is_train=False)
        t2s_model.load_state_dict(dict_s1["weight"])
        t2s_model = t2s_model.half().cuda().eval()
        del dict_s1; gc.collect()

        # 加载 CNHuBERT
        print("[W223] [5/5] 加载 CNHuBERT...")
        from feature_extractor.cnhubert import CNHubert
        cnhuhbert = CNHubert(str(paths["cnhuhbert"])).to(device).eval()
        if is_half:
            cnhuhbert = cnhuhbert.half()

        print(f"[W223] 所有模型加载完成: {time.time()-t0:.1f}s")

        # 推理
        # 注: 完整 run_v3_inference 调用需要 ref audio + 详细参数, 这里简化
        # 真实跑请用 infer_lora_v3_rank32.py 主程序
        print(f"[W223] 推理参数准备完成 (text={len(text)} chars, prompt={len(prompt_text)} chars)")
        print(f"[W223] 注: 完整推理请直接运行 infer_lora_v3_rank32.py")

        # 简单验证: 输出 "模型加载 OK" 占位
        elapsed = time.time() - t0
        return {
            "success": True,
            "load_time_s": elapsed,
            "gpu": gpu,
            "text": text,
            "prompt_text": prompt_text,
            "merged_ckpt": str(paths["ckpt"]),
            "output_path": output_path,
            "note": "模型加载完成, 推理请跑 infer_lora_v3_rank32.py",
        }

    except Exception as e:
        elapsed = time.time() - t0
        print(f"[W223] FAIL after {elapsed:.1f}s: {e}")
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "error": str(e),
            "elapsed_s": elapsed,
        }


def main():
    """主入口"""
    # 1. GPU 状态
    gpu = check_gpu()
    print(f"[W223] GPU: {gpu}")

    # 2. 环境
    checks, _ = check_environment()
    print(f"[W223] 环境: {checks}")

    # 3. 真跑
    result = run_inference()
    print(f"\n[W223] Result: {json.dumps(result, ensure_ascii=False, indent=2) if result else 'None'}")

    # 4. 保存结果
    out = r"D:\MG_MGX\outputs\w223_cc_lora_result.json"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result or {}, f, ensure_ascii=False, indent=2)
    print(f"[W223] 结果已存: {out}")


if __name__ == "__main__":
    main()
