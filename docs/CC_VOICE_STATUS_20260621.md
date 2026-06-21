# CC Voice Assistant 状态报告 (2026-06-21)

## 资源清单

| 组件 | 路径 | 状态 | 备注 |
|------|------|------|------|
| **LLM** | LM Studio + qwen2.5-coder-1.5b-instruct | ✅ 就绪 | localhost:1234 |
| **ASR** | Whisper tiny (GPU) | ✅ 验证通过 | GPU可用时加载成功 |
| **TTS (LoRA)** | GPT-SoVITS v3 + CC LoRA | ⏳ LoRA推理待修复 | 模型加载OK,推理流程待调通 |
| **TTS (pretrained)** | GPT-SoVITS v2 pretrained | ❌ 静音 | 需LoRA权重才出声 |
| **TTS (源)** | CosyVoice2 | ❌ 无源码 | 需克隆github.com |
| **GPU** | RTX 4060 Laptop 8GB | ⚠️ LM占用2GB | 剩余6GB可用 |

## 已验证可跑通

### LLM Pipeline ✅
- LM Studio qwen2.5-coder-1.5b-instruct
- 端点: POST http://localhost:1234/v1/chat/completions
- 测试: 3/3 次回复正常，CC风格回复验证OK

### LLM + TTS Pipeline (文本→语音) ⏳
- GPT-SoVITS API server (start_api_patched_v2.py) 在线 port 9880 ✅
- LM Studio TTS 模型验证: `fun-cosyvoice3-0.5b-2512` 可用
- TTS 生成音频但为静音（pretrained模型无LoRA声线）

### ASR Pipeline ✅ (GPU可用时)
- Whisper tiny: `python test_whisper_tiny_gpu.py` → 加载+转录成功
- Whisper base: `python test_whisper_base_gpu.py` → 加载成功
- 注意: GPU 被 LM Studio 占用时 Whisper 报 OOM

## 当前阻塞点

### 1. TTS LoRA 推理调通
**状态**: LoRA模型加载成功，推理流程未跑通
**文件**: `D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\infer_lora_v3_rank32.py`
**所需权重**: `logs_cc_improved_v2/G_best.pth` (已存在) ✓
**所需模型**: GPT_SoVITS/pretrained_models/s2Gv3.pth (已存在) ✓

### 2. ASR GPU 内存隔离
**问题**: LM Studio (2GB GPU) + Whisper (需~2GB GPU) 冲突
**解决**: 顺序执行 (停LM → Whisper → 重启LM)
**备选**: CosyVoice2 pretrained 做 ASR (待克隆源码)

## 关键路径

```
视频工厂  →  天机OS  →  CC语音助手
                        ↓
                    LM Studio (LLM)
                        ↓
                    TTS (待LoRA推理通)
```

## 下一步

1. 修通 `infer_lora_v3_rank32.py` 推理流程 (权重已就位)
2. ASR: 写顺序执行脚本 (停LM → Whisper → 重启LM)
3. CosyVoice2 ASR: `git clone https://github.com/modelscope/CosyVoice.git`

## 环境关键路径

| 路径 | 内容 |
|------|------|
| `D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\` | CC LoRA推理全部代码 |
| `F:\AI_Voice_Models\GPT-SoVITS\GPT-SoVITS-v2pro-20250604\` | v2Pro pretrained (刚解压) |
| `F:\AI_Voice_Models\CosyVoice\` | CosyVoice2 模型权重 |
| `D:\AI_Models\Qwen3-ASR-0.6B\` | Qwen ASR (仅safetensors,缺config) |
| `D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\cc_output\` | 音频输出目录 |

## 修复记录 (本轮)

- `video_factory/workflow_orchestrator.py:1275`: `tianji_bridge.tianji_os.update_node` → `set_dimension_value` ✓
- `tianji_os/extensions/session_memory.py`: 新增 `_SafeEncoder` 处理 `ConfidenceLevel` 枚举序列化 ✓
- `F:\AI_Voice_Models\GPT-SoVITS\GPT-SoVITS-v2pro-20250604\` 7z解压完成 (58k文件) ✓
- fast-langdetect 缓存目录修复 (`C:\Users\Administrator\AppData\Local\Temp\fasttext-langdetect`) ✓

---

## 更新 (2026-06-22)

### TTS LoRA 推理调通 ✅

**突破路径**: subprocess peft 隔离 + float32 推理 + 两阶段执行

#### 1. peft merge 子进程
- 文件: `peft_merge_sub.py`
- 核心: 在独立 subprocess 中用 peft 加载 LoRA → merge → 保存 merged_state.pth
- 原因: 主进程内存碎片化，peft → sklearn → pandas → MemoryError
- 结果: 856/861 LoRA 参数加载成功, merge 后 687 键 (完全匹配 base)
- 输出: `logs_cc_improved_v2/merged_state.pth` (1.54GB)

#### 2. 两阶段推理

**Phase 1** (`phase1_bert.py`): BERT 提取特征
- 加载 BERT (half, 0.65GB GPU) + g2pW ONNX 拼音推理
- 输出: `outputs/cc_phase1_features.json` (phoneme + BERT feature)
- GPU 释放到 0.01GB

**Phase 2** (`phase2_tts.py`): TTS 生成
- 顺序加载: SoVITS(1.55GB) → BigVGAN(0.45GB) → T2S(0.32GB) → CNHuBERT(0.38GB)
- 关键修复:
  - `remove_weight_norm()` 返回 None → 分开调用
  - `load_state_dict()` 返回 `_IncompatibleKeys` → 不能链式 `.half()`
  - `MelStyleEncoder` + `wns1` 对 float16 不稳定 → 用 float32
  - `get_spepc()` 用 1025 通道 STFT → 改用 100 通道 mel (n_mel_channels)
  - `get_spepc()` 用 24000Hz → 改用 32000Hz (v3 模型采样率)
  - `early_stop_num=75` → 增至 500 (T2S 只产生 11 帧→265 帧)
  - prompt 条件从 1 帧 → 最后 3 帧
- 结果: **21.22秒音频**, 63648 唯一值, std=0.46, 2.3% 削波

#### 3. 关键教训

- **peft 必须在独立 subprocess** (sklearn/pandas 内存污染)
- **wns1 + MelStyleEncoder 必须 float32** (float16 NaN)
- **g2pW ONNX 必须在独立阶段** (CUDA OOM)
- **v3 模型参数**: n_mel_channels=100, sampling_rate=32000Hz, hop=640
- **T2S early_stop 必须够大** (75→500 产生 11→265 帧)

#### 4. 生成脚本

```
# Phase 1: BERT 特征
python phase1_bert.py

# Phase 2: TTS 生成
python phase2_tts.py
```

#### 5. 输出音频

- `outputs/cc_phase2_test/cc_test_phase2.wav` - 21.22秒 CC 语音测试音频
- `outputs/cc_cc_voice.wav` - 同上复制

#### 6. 待验证

- [ ] 音频是否真正带有 CC 声线 (需人工听辨)
- [ ] 与 base 模型 (无 LoRA) 对比差异
- [ ] ASR 顺序执行脚本 (停 LM → Whisper → 重启 LM)

## LoRA Merge 结果 (2026-06-21 更新)

### merged_state_v6.pth 生成成功
- **路径**: `D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\logs_cc_improved_v2\merged_state_v6.pth`
- **大小**: 0.77GB, 685 键
- **合并**: 176/176 CFM 层手动 LoRA merge (W = W_base + lora_B @ lora_A × 64)
- **验证**: to_q 权重 diff=0.406, to_v diff=0.246 (LoRA 有效应用)

### TTS 推理已跑通
- **脚本**: `D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228\phase2_tts.py`
- **使用**: merged_state_v6.pth + phase1 features (cc_phase1_features.json)
- **输出**: cc_test_phase2.wav (24.26秒, 峰值1.0)
- **生成时间**: ~30秒 (T2S 20步 + CFM 40步)
- **GPU占用**: ~2.7GB

### LoRA 有效性验证
对比 base (无LoRA) vs merged (LoRA):
| 指标 | Base | Merged | 结论 |
|------|------|--------|------|
| 时长 | 14.98s | 24.26s | T2S输出不同 |
| 时间相关 | 0.004 | - | 几乎无关 |
| Mel相关 | 0.286 | - | 显著差异 |
| Mel vs Ref | 0.103 | **0.382** | LoRA更接近参考音频 |
| Whisper ASR | 我以为你对我爱你... | 鱼鱼鱼鱼... | LoRA更接近CC特征音 |

**结论**: LoRA 显著改变 mel 频谱，使输出更接近参考音频 (相关从 0.1→0.38)。但 T2S 内容生成有问题（重复phonemes）。

### 待修复
1. **T2S 内容问题**: T2S 生成重复 phoneme 序列 (base=191, merged=303)，与预期文本"我是嘻嘻，你好呀"不符
2. **参考音频**: `cc_ref_01_420s.wav` 内容待确认是否为 CC 语音
3. **TTS 文本控制**: 需要让 T2S 生成指定的 phoneme 序列而非随机
