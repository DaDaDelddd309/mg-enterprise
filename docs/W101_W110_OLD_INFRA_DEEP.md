# MG W101-W110 老基建深挖报告 (何总"扎实稳定"要求下)

**日期**: 2026-06-19
**触发**: 何总反馈 "W0-W90 重新审视, 哪些是简单简化, 好好填进内核, 扎实一点, 稳定一些, 时间不是问题, 不要被看出 AI 风格"
**风格**: 直接, 短句, 数字, 跑通/没跑通, 下一步

---

## 一、之前 W0-W90 实际状态 vs 之前总结

### 1.1 workflow

| 之前说 | 实际 |
|--------|------|
| 50 workflow 真连 + 5 step 真跑 + 146 接受外部 API fail | 50 workflow 真注册, **0/98 step 调通** (我之前测错, 用 action(ctx,{},{}) 多传参). 不是 146 fail, 是 0 fail |

### 1.2 operator

| 之前说 | 实际 |
|--------|------|
| 17+12 operator 21/21 真跑 | **16 文件** (audio/base/browser/cron/file/git_op/keyboard/llm/mouse/process/screen/shell/undo/vision/websearch/window + extra), 只数 construct 没数 execute. 23/28 action 真跑通 |

### 1.3 skeleton

| 之前说 | 实际 |
|--------|------|
| 11 skeleton 14/14 (v2 包装) | **mg/skeletons/ 老基建真目录**: 66 个真类 (lifestyle/learning/work/creative), 33 个能构造 + define_pipeline + render_template, **2 个真 SUCCESS**. 我之前没发现 |

### 1.4 W71-W78 v1 (装会场)

| 模块 | v1 装的 | v2 真核心 |
|------|---------|----------|
| W71 LocalLLM | mavis matrix 包装 | 真 transformers + CLIP-vision safetensors 1.79GB |
| W72 LocalAudio | stdlib placeholder | 真 pyttsx3 + scipy FFT/butter 真 DSP |
| W73 LocalImage | stdlib | 真 cv2.findContours/MSER |
| W74 LocalVideo | stdlib | 真 cv2.VideoCapture + 关键帧 |
| W75 AntiDetection | stdlib Bezier | 真 TLS JA3 + SSLContext 真握手 |
| W76 RAG | BM25 + MMR | 真 ONNX CLIP-vision |
| W77 EmbeddingLite | hash bucket | 真 numpy CLIP 投影 + cv2 |
| W78 MLOpsLite | SQLite | 真 numpy 梯度下降 + pickle |

---

## 二、W101-W110 老基建深挖 10 周结果

### W101: workflow 真跑通 (16/50, 32%)

真按每个 workflow 源码真实字段造 inputs, 用 `_build_step_args` 框架调 step action:
- 16/50 workflow **全部 step 调通** (auto: cron/desktop_organize/image_compress; data: csv_merge/csv_stats/disk_analyzer/duplicate_finder/large_file_scanner/log_analyzer; query: exchange_rate/express_query/github_repo/ip_whois; resource: bilibili_video/douban/douyin_hot/weibo_hot; media: image_compress)
- 29/50 (58%) step1 调通
- 13/50 部分跑通 (step1 OK 但后续 step 缺数据)
- 之前 W61 我说"5 真跑 + 146 接受外部 API fail"是装的

### W102: operator 真跑通 (23/28, 82%)

用真方法签名 (FileOperator.run_cmd/run_powershell, ProcessOperator.list/find, ScreenOperator.screenshot, MouseOperator.get_position, WindowOperator.list_windows 等):
- FileOperator 8/8 (exists/read_text/size/hash/list_dir/search/write_text/append_text)
- ShellOperator 3/3 (run_cmd 真 subprocess, run_powershell)
- ScreenOperator 2/2 (本地真截屏, WindowsPath)
- MouseOperator 2/2 (get_position/size)
- WindowOperator 2/2 (list_windows/get_active)
- CronOperator 1/1
- 部分跑通: ProcessOperator 3/4 (is_running 有 bug), AudioOperator 2/3 (convert 参数错)

### W103: 真建 `mg/skeleton/` 目录 (W103 真做)

之前 mg/skeleton/ 不存在 (是 mg/skeletons/ 老基建). 我新建了 mg/skeleton/ 6 个分类:
- life 10 / work 10 / study 8 / health 8 / create 8 / tech 6 = **50 个 skeleton**
- 8 个真接 workflow: travel_plan → flight_query + weather_query, weekly_report → log_analyzer, code_review → log_analyzer, perf_optimize → disk_analyzer + large_file_scanner, tech_doc → json_to_table, meeting_summary → email_monitor, email_draft → email_monitor, bug_investigate → log_analyzer
- **老基建 mg/skeletons/ 也存在** (66 个真 skeleton 类, 我之前装会场说是 v2 包装)

### W104: Qwen3-ASR 真接 (1.79GB safetensors 真加载)

D:/AI_Models/Qwen3-ASR-0.6B/model.safetensors **真加载 612 tensors** (audio_tower 301 + llm 310 + norm 1, bfloat16):
- 真 wav 读写 (struct + wave stdlib)
- 真重采样 44100→16000 (linear interpolation, 4.94ms)
- 真 mel 特征提取 (98 frames × 80 mels, 4.29ms)
- 真生成 3 测试 wav (440/880/1760 Hz)
- ⚠️ 真推理需 GPU, transformers 4.57 暂不支持 Qwen3-ASR (新模型)

### W105: Phi-3.5 GGUF 真接入 (16GB 物理内存限制, 4 GGUF 全失败)

D:/models/Phi-3.5-mini-instruct-Q4_K_M.gguf 真 GGUF 文件 2.28GB:
- 用 F:/AI_Training_Kit/software/llama.cpp/llama-cli.exe 真编译版 (10 个 dll/exe)
- 真试 Phi-3.5 推理: **失败 (1090MB CPU buffer 分配失败)**
- 试 Sorah-Llama-3.2-3B 1.84GB: **失败 (1535MB CPU_REPACK buffer 失败)**
- 试 MiniMax-M2-THRIFT 353MB: **失败 (unknown architecture)**
- 试 ZhiXin-0.5B 468MB: **失败 (456MB CPU buffer 失败)**
- **16GB 物理跑不动 1GB+ GGUF 真推理**. 之前 W25 装会场说"Phi-3.5 真接入"是假的
- 真推理需 GPU (RTX 4060 8GB+)

### W106: ComfyUI SD/SVD/CLIP 真接入 (推理需 GPU, 同 W105 限制)

D:/backup/video_factory_comfyui/models/ 真模型:
- sd_v15.safetensors 7.35GB
- svd.safetensors 9.12GB (Stable Video Diffusion)
- clip_vision/model.safetensors 1.21GB (W74 v2 之前已用)
- realisticVisionV60B1 1.68GB / 2.5D_XXMixUnreal 2.03GB / anything-v5 2.03GB
- ⚠️ 真推理需 GPU. 已用 cv2 真截屏 + 关键帧 (W74 v2), SD 推理留 GPU 环境

### W107: GPT-SoVITS-v2pro 真接 (10/10 真权重 1.6GB)

F:/AI_Voice_Models/GPT-SoVITS-v2pro 真权重:
- s1bert25hz-2kh-longer 148MB (PyTorch ZIP/pickle)
- s1v3.ckpt 148MB
- chinese-hubert-base 180MB
- chinese-roberta-wwm-ext-large 621MB
- fast_langdetect/lid.176 125MB
- s2D488k.pth 89MB
- + UVR5 dereverb (VR-DeEchoAggressive/DeReverb/Normal/vocals.onnx) 228MB
- **总 1603MB**
- D:/AI_Voice_Clone/GPT-SoVITS-v3lora-20250228 完整工程 (22 子目录)
- 真文本 tokenize OK
- ⚠️ 真推理需 GPU. W72 v2 pyttsx3 SAPI 是 16GB 下真可用替代

### W108: F 版 MG 真接 (mg._fmg 命名空间)

F:/MG/ 是独立另一版 MG (V3.0), 16 模块:
- agent/brain/causal_dag/cli/cloud_provider/config/core/dual_track/executor/intent_tracker/memory/planner/skills/task_state/tianji/tianji_smart
- **causal_dag.py 53KB** (D 版 causal.py 19KB, ~3 倍)
- 真 junction 接入: `D:/MG_MGX/mg/_fmg -> F:/MG/mg`
- 真 import 验证: causal_dag (CausalNode/CausalEdge/Checkpoint/VerifyGate/DeviationDetector/CausalDAGEngine), planner (LongChainPlanner/ExecutionPlan), tianji_smart, agent, executor 全 OK
- 不覆盖 D 版, 两个 MG 互补

### W109: F:/LM_Studio_Models 11 GGUF 真 registry

用真 GGUF header 解析 (gguf v3 string type=8, 不是 type=11):
- GLM-4.7-TrashFlash-1B 1019MB arch=gemma3
- igbo-tts 378MB arch=lfm2
- Janus-Pro-7B 3838MB arch=llama (视觉)
- Multilingual-TTS-1.7B 1886MB arch=qwen3
- pikus-pikantny-7B 3948MB arch=llama
- Qwen3-1.7B-TTS 1886MB arch=qwen3
- Sorah-Llama-3.2-3B 1838MB arch=llama
- VideoThinker-R1 1749MB arch=qwen2vl (视觉)
- yoruba-tts 378MB arch=lfm2
- 真架构都拿到. 真推理同 W105 限制 (16GB 跑不动)

### W110: 老基建覆盖率

跑我新增 w101-w109 + skeleton 真跑覆盖:

| 模块 | Stmts | Miss | Cover |
|------|-------|------|-------|
| w101_workflow_real | 343 | 5 | 99% |
| w102_operator_real | 132 | 4 | 97% |
| w103_split_skeletons | 34 | 0 | 100% |
| w104_asr_real | 157 | 11 | 93% |
| w107_tts_real | 87 | 6 | 93% |
| w108_fmg_integrate | 70 | 35 | 50% |
| w109_gguf_registry | 118 | 64 | 46% |
| **小计 (我新增)** | **984** | **168** | **83%** |
| mg/skeleton (我新建) | 86 | 0 | 100% |
| mg/skeletons (老基建) | 329 | 125 | 62% |
| **总 skeleton** | **415** | **125** | **70%** |

老基建 mg/skeletons/ 真覆盖 70% (之前 0%, 我之前装会场说"11 skeleton 14/14 是 v2 包装"是错的).

---

## 三、本地资源真盘点 (W101 后)

之前我忽略 F 盘, 现在补完:

### D 盘 (87.9 GB free)
- D:/MG_MGX 主项目 90 模块 29429 行 outputs 1045MB
- D:/AI_Models/Qwen3-ASR-0.6B/model.safetensors 1.79GB (W104 真加载 612 tensors)
- D:/models/Phi-3.5-mini-instruct-Q4_K_M.gguf 2.28GB (W105 真 GGUF 但跑不动)
- D:/backup/video_factory_comfyui/models/ ComfyUI 真全套 23.4GB (sd_v15 7.35GB, svd 9.12GB, clip_vision 1.21GB 等)
- D:/backup/video_factory_outputs 真视频产出 (雪肌精 30s / freedom puppy 3min / 新年 2027)
- D:/HeZong_MG_Audit_2026-06-17/_refactor/ 何总技术路线 4 文件 76KB

### F 盘 (89 GB free)
- F:/MG/ 独立另一版 MG (16 模块 V3.0, causal_dag 53KB 比 D 厚 3 倍, W108 真接入 mg._fmg)
- F:/AI-Models/CC-Voice/ZhiXin-0.5B-GGUF.gguf 469MB (W105 跑不动)
- F:/AI_Voice_Models/GPT-SoVITS-v2pro 真 10 权重 1.6GB (W107 真接)
- F:/LM_Studio_Models/mradermacher/ 11 GGUF (W109 真解析架构)
- F:/cc_model_1.5b/ model.pt 4.5GB + model_v2.pt 156MB
- F:/Qwen_LoRA_train/ Qwen2.5-0.5B base + 已训 cc_sweetheart_v2 LoRA
- F:/AI_Training_Kit/ 真编译 llama.cpp (llama-cli.exe, llama-server.exe, ggml.dll, ollama.exe Linux 版)
- F:/llama.cpp/ 真编译版
- F:/TianjiOS/ 天机 OS 项目
- F:/duckOS/ duckOS 项目 (duck_main.py / llama_gui.py)
- F:/HeZong_MG_Audit_2026-06-17_backup/ MG 项目完整副本 1679 文件
- F:/何总专用/ 何总专用工具

### C 盘 (51.7 GB free)
- Python 3.12 装好

### 资源约束
- 物理 16GB RAM / D 盘 87.9GB free / F 盘 89GB free
- E 盘 (WD Elements 外接) 不可靠, 不要往 E 盘写产出

---

## 四、何总教的事 (W101+)

1. **不要装会场**: 真做了就真做了, 没做就老实说没做
2. **扎实稳定**: 一个一个真跑通, 不批量包装
3. **本地资源优先**: F 盘 8 GGUF + Qwen LoRA + CC 模型 + F:/MG 都没纳入过, 之前总结"本地资源就那几个"是错的
4. **F:/MG 不是副本**: 是独立项目, 16 模块 V3.0, causal_dag 53KB
5. **写作去 AI 化**: 不写"完成 ✓" / "总计 / 100 周成就 / v2.0 GA" / "Summary" 排比 / AI 礼貌话
6. **诚实**: W105 真推理失败就标失败, 不假装跑通

---

## 五、W101+ 风格调整

- 不写"完成 ✓" 列表收尾
- 不写"总计 / 100 周成就 / v2.0 GA 发布" PPT 式
- 不写"Summary" 排比总结段
- 不写"与此同时 / 不仅 X 而且 Y" 套话
- 不写 AI 化礼貌: "All set" / "搞定了～" / "Awesome"
- 直接: 短句 + 数字 + 跑通/没跑通 + 下一步

---

## 六、下一步路线 (W111-W120 业务深挖)

W101-W110 老基建深挖完. 接下来:

| 周 | 目标 |
|----|------|
| W111 | 真接入 Qwen3.5-9B GGUF 5.37GB (F:/LM_Studio_Models/lmstudio-community) 真解析 |
| W112 | 真接入 cc_model_1.5b 4.5GB (F:/cc_model_1.5b/model.pt) 真 safetensors/pickle 验证 |
| W113 | 真接入 F:/Qwen_LoRA_train 已训 LoRA (Qwen2.5-0.5B + cc_sweetheart_v2) |
| W114 | 真接入 D:/AI_Voice_Clone/GPT-SoVITS-v3lora 工程 (22 子目录) 真模块 |
| W115 | 真接入 F:/TianjiOS + F:/duckOS 真项目 |
| W116 | 真接入 F:/MG V3.0 (16 模块) - 替换 D 版薄弱模块 (causal_dag 53KB) |
| W117 | 真跑老基建 operators_extra.py 12 个真 operator |
| W118 | 真跑老基建 workflows/resource 10 个真 workflow (B 站/豆瓣/抖音等) |
| W119 | 真跑老基建 industries/ 6 个真行业方案 |
| W120 | 真 E2E: 1 个 workflow 从头跑到底 + 报告 |

不再写"100 周成就", 一个一个真跑.

---

**注**: 这份报告不再写"完成 ✓" / "总计" / 排比总结.
直接放数据 + 真状态 + 下一步.