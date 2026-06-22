# -*- coding: utf-8 -*-
"""
W233 CC 声线业务集成 — 用 CC 声线给客户生成欢迎语 WAV

调 D:\\AI_Voice_Clone\\GPT-SoVITS-v3lora-20250228\\infer_lora_v3_rank32.py 的模型
加载 1 次, 跑 N 个客户 (欢迎语), 输出 N 个 WAV

GPU: RTX 4060 8GB (LM Studio 2.6GB + CC LoRA 2GB = 4.6GB, 够)
"""
import os
import sys
import time
import json
import random
import gc
from pathlib import Path
from typing import Optional, Dict, List, Any
from dataclasses import dataclass, field


# 客户欢迎语模板
WELCOME_TEMPLATES = {
    "manufacturing": "尊敬的 {name} 客户，欢迎使用 MG Enterprise 智能制造平台。我是 CC 智能助手，将为您在生产排程、物料采购、质量检测等环节提供专业服务。",
    "finance": "{name} 客户您好，我是 CC 智能助手，将为您的金融业务提供 KYC 审核、风险评估、产品匹配等全方位支持。",
    "healthcare": "{name} 客户您好，欢迎接入 MG 医疗服务平台。我是 CC 智能助手，将在预约挂号、医生诊断、随访跟踪等场景为您提供协助。",
    "retail": "{name} 客户您好，我是 CC 智能助手，将为您的零售业务提供商品管理、订单跟踪、支付结算等智能服务。",
    "education": "{name} 客户您好，欢迎使用 MG 教育平台。我是 CC 智能助手，将协助您完成课程咨询、学员管理、教学评估等工作。",
    "logistics": "{name} 客户您好，我是 CC 智能助手，将在货物揽收、干线运输、末端配送等环节为您提供实时追踪与智能调度。",
    "energy": "{name} 客户您好，欢迎使用 MG 能源电力平台。我是 CC 智能助手，将协助您完成用电申请、现场勘查、运维监控等业务。",
    "government": "{name} 客户您好，欢迎接入 MG 政务服务平台。我是 CC 智能助手，将协助您处理事项申请、部门审核、证照发放等政务事项。",
    "ecommerce": "{name} 客户您好，我是 CC 智能助手，将为您的电商业务提供商品上架、订单管理、仓储拣货等智能服务。",
    "legal": "{name} 客户您好，欢迎使用 MG 法律服务平台。我是 CC 智能助手，将协助您处理法律咨询、案件评估、证据收集等业务。",
}


@dataclass
class CCVoiceOutput:
    """CC 声线输出"""
    customer_id: str
    customer_name: str
    industry: str
    text: str
    wav_path: str
    duration_sec: float = 0.0
    file_size_bytes: int = 0
    success: bool = False
    error: Optional[str] = None


class CCVoiceEngine:
    """
    CC 声线业务引擎 — 一次加载, 多次推理

    用法:
        eng = CCVoiceEngine()
        if eng.load():
            for customer in customers:
                wav = eng.synthesize(customer.welcome_text, customer.id)
    """

    BASE_PATH = Path(r"D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228")
    MERGED_CKPT = BASE_PATH / "logs_cc_improved_v2" / "merged_state_v6.pth"
    REF_AUDIO = Path(r"F:\AI-Workstation\models\cc-voice\cc_reference\1.wav")
    REF_PROMPT = "我不是什么魔女。我只是一个契约者而已。"

    def __init__(self, sample_n: int = 5):
        self.sample_n = sample_n
        self.output_dir = Path(r"D:\MG_MGX\outputs\w233_cc_welcome")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._models = {}
        self._loaded = False

    def check_environment(self) -> Dict[str, bool]:
        """环境检查"""
        return {
            "base_path": self.BASE_PATH.exists(),
            "merged_ckpt": self.MERGED_CKPT.exists(),
            "ref_audio": self.REF_AUDIO.exists(),
            "output_dir": self.output_dir.exists(),
        }

    def load(self) -> bool:
        """加载 CC LoRA 推理模型 (一次性)"""
        if self._loaded:
            return True

        env = self.check_environment()
        if not all(env.values()):
            print(f"[W233] 环境检查失败: {env}")
            return False

        try:
            import torch
            os.chdir(self.BASE_PATH)
            sys.path.insert(0, str(self.BASE_PATH))

            os.environ.setdefault('TRANSFORMERS_DISABLE_SAFETY_CHECKS', '1')
            os.environ.setdefault('SAFETENSORS_ALLOW_FALLBACK', '1')
            os.environ.setdefault('PYTORCH_CUDA_ALLOC_CONF', 'expandable_segments:True')

            device = torch.device('cuda')
            dtype = torch.float16

            print("[W233] 加载 BERT...")
            from transformers import AutoModelForMaskedLM, AutoTokenizer
            bert_path = self.BASE_PATH / "GPT_SoVITS" / "pretrained_models" / "chinese-roberta-wwm-ext-large"
            tokenizer = AutoTokenizer.from_pretrained(str(bert_path))
            bert_model = AutoModelForMaskedLM.from_pretrained(str(bert_path)).eval().cpu().half()
            self._models['tokenizer'] = tokenizer
            self._models['bert_model'] = bert_model

            print("[W233] 加载 SoVITS V3 + LoRA merged...")
            sys.path.insert(0, str(self.BASE_PATH / "GPT_SoVITS"))
            from module.models import SynthesizerTrnV3
            merged_data = torch.load(str(self.MERGED_CKPT), map_location='cpu', weights_only=False)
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
            self._models['vq_model'] = vq_model
            self._models['hps'] = hps

            print("[W233] 加载 BigVGAN...")
            from BigVGAN import bigvgan
            bigvgan_path = self.BASE_PATH / "GPT_SoVITS" / "pretrained_models" / "models--nvidia--bigvgan_v2_24khz_100band_256x"
            bigvgan_model = bigvgan.BigVGAN.from_pretrained(str(bigvgan_path), use_cuda_kernel=False)
            bigvgan_model.remove_weight_norm()
            bigvgan_model = bigvgan_model.eval().to(device).half()
            self._models['bigvgan'] = bigvgan_model

            print("[W233] 加载 T2S...")
            from AR.models.t2s_lightning_module import Text2SemanticLightningModule
            t2s_path = self.BASE_PATH / "GPT_SoVITS" / "pretrained_models" / "gsv-v2final-pretrained" / "s1bert25hz-5kh-longer-epoch=12-step=369668.ckpt"
            dict_s1 = torch.load(str(t2s_path), map_location="cpu")
            config = dict_s1["config"]
            max_sec = config["data"]["max_sec"]
            t2s_model = Text2SemanticLightningModule(config, "****", is_train=False)
            t2s_model.load_state_dict(dict_s1["weight"])
            t2s_model = t2s_model.half().cuda().eval()
            del dict_s1; gc.collect()
            self._models['t2s_model'] = t2s_model
            self._models['max_sec'] = max_sec

            print("[W233] 加载 CNHuBERT...")
            from feature_extractor.cnhubert import CNHubert
            cnhuhbert_path = self.BASE_PATH / "GPT_SoVITS" / "pretrained_models" / "chinese-hubert-base"
            cnhuhbert = CNHubert(str(cnhuhbert_path)).to(device).eval().half()
            self._models['cnhubert'] = cnhuhbert

            self._models['device'] = device
            self._models['dtype'] = dtype
            self._models['hz'] = 50
            self._models['sample_steps'] = 10
            self._models['speed'] = 0.5
            self._models['is_half'] = True

            self._loaded = True
            print(f"[W233] 所有模型加载完成")
            return True
        except Exception as e:
            print(f"[W233] 加载失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def synthesize(self, text: str, customer_id: str) -> CCVoiceOutput:
        """合成一个 CC 声线 WAV"""
        import torch
        import numpy as np
        import soundfile as sf
        import librosa
        from text.cleaner import clean_text
        from text import cleaned_text_to_sequence
        from module.mel_processing import mel_spectrogram_torch

        output_path = self.output_dir / f"{customer_id}.wav"
        result = CCVoiceOutput(
            customer_id=customer_id,
            customer_name="",
            industry="",
            text=text,
            wav_path=str(output_path),
        )

        if not self._loaded:
            result.error = "models not loaded"
            return result

        try:
            device = self._models['device']
            dtype = self._models['dtype']
            tokenizer = self._models['tokenizer']
            bert_model = self._models['bert_model']
            vq_model = self._models['vq_model']
            bigvgan_model = self._models['bigvgan']
            t2s_model = self._models['t2s_model']
            cnhuhbert = self._models['cnhubert']
            max_sec = self._models['max_sec']
            hz = self._models['hz']
            sample_steps = self._models['sample_steps']
            speed = self._models['speed']

            # 1. 文本到 phone
            def get_bert_feature(text_in, word2ph):
                with torch.no_grad():
                    inputs = tokenizer(text_in, return_tensors="pt")
                    for i in inputs:
                        inputs[i] = inputs[i].cpu()
                    res = bert_model(**inputs, output_hidden_states=True)
                    res = torch.cat(res["hidden_states"][-3:-2], -1)[0].cpu()[1:-1]
                phone_level = []
                for i in range(len(word2ph)):
                    phone_level.append(res[i].repeat(word2ph[i], 1))
                return torch.cat(phone_level, dim=0).T.to(device)

            def clean_text_inf(text_in, language, version):
                language = language.replace("all_", "")
                phones, word2ph, norm_text = clean_text(text_in, language, version)
                phones = cleaned_text_to_sequence(phones, version)
                return phones, word2ph, norm_text

            def get_phones_and_bert(text_in, language, version):
                phones, word2ph, norm_text = clean_text_inf(text_in, language, version)
                bert = get_bert_feature(norm_text, word2ph)
                return phones, bert.to(dtype), norm_text

            phones1, bert1, _ = get_phones_and_bert(self.REF_PROMPT, 'zh', 'v2')
            phones2, bert2, _ = get_phones_and_bert(text, 'zh', 'v2')
            bert = torch.cat([bert1, bert2], dim=1).unsqueeze(0)
            all_phoneme_ids = torch.LongTensor(phones1 + phones2).to(device).unsqueeze(0)
            all_phoneme_len = torch.tensor([all_phoneme_ids.shape[-1]]).to(device)

            # 2. 提取 prompt semantic from ref audio
            wav16k, sr = librosa.load(str(self.REF_AUDIO), sr=16000)
            wav16k_tensor = torch.from_numpy(wav16k).float().to(device).half()
            zero_wav = np.zeros(int(16000 * 0.3), dtype=np.float32)
            zero_wav_tensor = torch.from_numpy(zero_wav).float().to(device).half()
            wav16k_padded = torch.cat([wav16k_tensor, zero_wav_tensor]).unsqueeze(0)

            with torch.no_grad():
                hubert = cnhuhbert.model(wav16k_padded)["last_hidden_state"].transpose(1, 2)
                prompt_semantic = vq_model.extract_latent(hubert)
            prompt = prompt_semantic[0, 0].unsqueeze(0)

            # 3. T2S 推理
            with torch.no_grad():
                pred_semantic, idx = t2s_model.model.infer_panel(
                    all_phoneme_ids, all_phoneme_len, prompt, bert,
                    top_k=5, top_p=1, temperature=0.6, early_stop_num=hz * max_sec,
                )
                pred_semantic = pred_semantic[:, -idx:].unsqueeze(0)

            # 4. 获取 ref mel
            ref_audio_24k, sr = librosa.load(str(self.REF_AUDIO), sr=24000)
            ref_audio_tensor = torch.from_numpy(ref_audio_24k).float().unsqueeze(0).to(device).half()

            spec_min = -12
            spec_max = 2
            mel_fn = lambda x: mel_spectrogram_torch(x, **{
                "n_fft": 1024, "win_size": 1024, "hop_size": 256,
                "num_mels": 100, "sampling_rate": 24000,
                "fmin": 0, "fmax": None, "center": False
            })

            mel2 = mel_fn(ref_audio_tensor)
            mel2 = (mel2 - spec_min) / (spec_max - spec_min) * 2 - 1

            # 5. V3 decode_encp (用 mel, 不是 linear spec — 之前修的 bug)
            refer = mel2.to(dtype)
            phoneme_ids0 = torch.LongTensor(phones1).to(device).unsqueeze(0)
            phoneme_ids1 = torch.LongTensor(phones2).to(device).unsqueeze(0)
            fea_ref, ge = vq_model.decode_encp(prompt.unsqueeze(0), phoneme_ids0, refer, speed=speed)

            T_min = min(mel2.shape[2], fea_ref.shape[2])
            mel2_trimmed = mel2[:, :, :T_min]
            fea_ref_trimmed = fea_ref[:, :, :T_min]
            if T_min > 468:
                mel2_trimmed = mel2_trimmed[:, :, -468:]
                fea_ref_trimmed = fea_ref_trimmed[:, :, -468:]
                T_min = 468
            chunk_len = 934 - T_min

            fea_todo, _ = vq_model.decode_encp(pred_semantic, phoneme_ids1, refer, ge, speed=speed)

            # 6. CFM 扩散
            cfm_resss = []
            idx = 0
            mel2_current = mel2_trimmed
            while True:
                fea_todo_chunk = fea_todo[:, :, idx:idx + chunk_len]
                if fea_todo_chunk.shape[-1] == 0:
                    break
                idx += chunk_len
                fea = torch.cat([fea_ref_trimmed, fea_todo_chunk], 2).transpose(2, 1)
                with torch.inference_mode():
                    cfm_res = vq_model.cfm.inference(
                        fea, torch.LongTensor([fea.size(2)]).to(fea.device),
                        mel2_current, sample_steps, inference_cfg_rate=0
                    )
                cfm_res = cfm_res[:, :, mel2_current.shape[2]:]
                mel2_current = cfm_res[:, :, -T_min:]
                fea_ref_trimmed = fea_todo_chunk[:, :, -T_min:]
                cfm_resss.append(cfm_res)

            cmf_res = torch.cat(cfm_resss, 2)
            cmf_res = (cmf_res + 1) / 2 * (spec_max - spec_min) + spec_min

            # 7. BigVGAN
            with torch.inference_mode():
                wav_gen = bigvgan_model(cmf_res)
                audio = wav_gen[0][0]
            max_audio = torch.abs(audio).max()
            if max_audio > 1:
                audio = audio / max_audio

            audio_np = audio.cpu().detach().numpy()
            sf.write(str(output_path), audio_np.astype(np.float32), 24000)

            result.duration_sec = len(audio_np) / 24000
            result.file_size_bytes = output_path.stat().st_size
            result.success = True
            return result
        except Exception as e:
            result.error = str(e)[:200]
            return result


def demo():
    """真跑 — 给 200 客户生成欢迎语 WAV"""
    print(f"[W233] CC 声线业务集成 — 200 客户欢迎语生成")

    # 加载 W231 客户
    import importlib
    import sys
    mg_dir = Path(__file__).resolve().parent
    parent = mg_dir.parent
    if str(parent) not in sys.path:
        sys.path.insert(0, str(parent))
    w231 = importlib.import_module("mg.w231_business_e2e_v2")
    BusinessDeepEngineV2 = w231.BusinessDeepEngineV2
    eng = BusinessDeepEngineV2(use_llm=False)
    customers = eng.customers
    print(f"[W233] 加载 {len(customers)} 客户")

    cc = CCVoiceEngine(sample_n=5)
    env = cc.check_environment()
    print(f"[W233] 环境: {env}")

    # 一次性加载
    print(f"[W233] 加载 CC LoRA 模型 (16.6s)...")
    if not cc.load():
        print(f"[W233] 模型加载失败, 退出")
        return

    # 抽样生成
    sample = random.sample(customers, min(cc.sample_n, len(customers)))
    results = []
    for i, customer in enumerate(sample, 1):
        welcome_text = WELCOME_TEMPLATES.get(customer.industry, "欢迎使用 MG Enterprise 平台").format(
            name=customer.name.replace("号", "").replace("集团", "先生")
        )
        t0 = time.time()
        result = cc.synthesize(welcome_text, customer.customer_id)
        result.customer_name = customer.name
        result.industry = customer.industry
        elapsed = time.time() - t0
        status = "OK" if result.success else f"FAIL: {result.error}"
        size_kb = result.file_size_bytes / 1024
        print(f"  [{i}/{len(sample)}] {customer.customer_id} {customer.industry}: {elapsed:.1f}s, {result.duration_sec:.1f}s WAV ({size_kb:.0f}KB) - {status}")
        results.append({
            "customer_id": result.customer_id,
            "customer_name": result.customer_name,
            "industry": result.industry,
            "tier": customer.tier,
            "mrr": customer.mrr,
            "text": result.text,
            "wav_path": result.wav_path,
            "duration_sec": result.duration_sec,
            "size_kb": round(size_kb, 1),
            "elapsed_sec": round(elapsed, 2),
            "success": result.success,
            "error": result.error,
        })

    # 保存
    out = r"D:\MG_MGX\outputs\w233_cc_welcome_results.json"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({
            "sample_n": len(sample),
            "success": sum(1 for r in results if r["success"]),
            "results": results,
        }, f, ensure_ascii=False, indent=2)
    print(f"\n[W233] 报告: {out}")
    print(f"[W233] WAV 目录: {cc.output_dir}")


if __name__ == "__main__":
    demo()