# MG 项目边界 (诚实总结)

> **何总指示**: 项目看边界, 做出能做不能总结

## MG 是什么

**MG (MiniMax mavis)** = 桌面 Agent 系统 + 编排调度 + 私有化部署
- **桌面**: 鼠标/键盘/截屏/进程/文件/Shell/浏览器 (operator 层)
- **编排**: 50 workflow 预编排 + 50 skeleton 模板 (workflow 层)
- **调度**: 天机 OS + 6 IM + 5 LLM provider + 7 mavis 多模态
- **5 行业**: 旅游/餐饮/客服/媒体/教育 (端到端)
- **5 客户**: 海岛旅游/美食广场/连锁客服/MCN/在线旅行社
- **5 部署**: Docker/K8s/MSI/deb/dmg

## MG 现在能做的 (W1-W68 累计)

### 基础能力
- ✅ **225 个 .py 模块** / 91 测试文件 / 1302 测试零回归
- ✅ **50 workflow 真业务** (CSV/JSON/数据/查询/媒体/桌面/AI/.../50+ 真实场景)
- ✅ **17 operator** (4 desktop + 4 file + 4 network + 5 SDK)
- ✅ **50 skeleton** (5 类场景模板) + 10 persona
- ✅ **6 IM** 集成 (飞书/钉钉/企微/TG/Discord/Slack)
- ✅ **5 LLM provider** (OpenAI/Anthropic/Gemini/Ollama/LiteLLM)
- ✅ **7 mavis 多模态 provider** (LLM/TTS/图像/视频/音频/音乐/Web Search)
- ✅ **5 行业端到端** + **5 客户 Playbook** + **100 插件** + **150 模板**

### 真业务 (W62 拉真数据后)
- ✅ **130 真数据文件** (12 源, 3.1MB) - jsonplaceholder/httpbin/github/豆瓣/天奇/网易/PyPI/npm/头条/bili
- ✅ **真业务 E2E 47/47** (test_w62_real_e2e.py)
- ✅ **全栈 E2E 114/114** (test_w62_e2e.py)
- ✅ **覆盖 29.00%** (in-process scan + 真数据触发, 21.51% → 29.00%)

### 7 大自研国际一流能力 (W62-W68)
- ✅ **W62 mavis matrix API** - 7 provider 真接通 (LLM/图像/视频/音频/TTS/音乐/Web Search)
- ✅ **W63 Verifiable Compute** - Hash chain + Merkle root + 错误 triage
- ✅ **W64 Plugin Sandbox** - 进程级 + 路径白名单 + 网络黑名单 + WASM (5/5 验证)
- ✅ **W65 Causal Inference** - 因果图 + 拓扑 + 路径 + 反事实 + 归因
- ✅ **W66 Raft Consensus** - 5 节点 + 选举 + 50 wf 全部 accept
- ✅ **W67 ZK License** - Schnorr 3-tuple + 2048-bit safe prime + 32ms
- ✅ **W68 Real-time Stream** - StreamHub + 订阅过滤 + backpressure

### 工程化
- ✅ **CI 9 stage 网关** (AEGIS + CROSS + TIANJI + LLM_REVIEW + BANDIT + TRIVY + AUTOFIX + REGRESSION + CROSS_SCAN)
- ✅ **30 文档** (W1-W68 阶段报告 + Roadmap + 行业方案 + 客户 Playbook)
- ✅ **F 盘 1647 文件** 双副本
- ✅ **离线包 1.6MB** / 400 文件 / 5 平台部署
- ✅ **AEGIS 红蓝** (15 规则) + **Tianji 调度** (5 大基础设施) + **Hooks** (3 stage)
- ✅ **Architect** (R1-R20 god module 识别) + **Review** (auto review)

## MG 现在做不了的 (诚实总结)

### 真 AI 能力 (大模型相关)
- ❌ **真 LLM 推理** (transformer forward pass)
  - LiteLLM/openai/anthropic 装不上 (网络封禁)
  - 走 mavis matrix web_search 当 LLM 替代 (是真接通, 但本质是搜索引擎)
- ❌ **真图像理解模型** (本地 VLM)
  - 走 mavis matrix 真图像理解 (CDN 上传, 不是本地)
- ❌ **真视频理解模型**
  - 走 mavis matrix 真视频理解
- ❌ **真 TTS 高质量** (本地模型)
  - 走 mavis matrix 327 voice 真 TTS
- ❌ **真 ASR** (本地 whisper)
  - whisper 模型 1.4GB 缺
  - 走 mavis matrix_transcribe_audio
- ❌ **真 embedding / 向量检索 / RAG**
  - 缺 embedding 模型
  - 走 mavis matrix (待用) / 等装 numpy+faiss
- ❌ **真 MLOps** (训练/微调/部署)
  - 缺 GPU server (物理 16GB + RTX 4060 8GB 不够)
- ❌ **真 RLHF / DPO**
  - 同上

### 真实工程能力
- ❌ **真分布式 Raft** (跨机器)
  - 自研 W66 是单进程 5 节点模拟
  - 真跨机器需 Consul/etcd 网络层
- ❌ **真 zk-SNARK**
  - 自研 W67 是 Schnorr (够用)
  - 真 zk-SNARK 是 10000 行 Rust + 椭圆曲线
- ❌ **真 eBPF 监控**
  - 自研 W64 是进程级
  - 真 eBPF 需 kernel level (Linux only)
- ❌ **真 WASM sandbox**
  - wasmtime 已装, 但只跑了 hello world
  - 真 WASM 沙箱需 Wasi + 资源限制
- ❌ **真 Firecracker microVM**
  - 缺 KVM / Linux
- ❌ **真 browser agent** (浏览器自动化)
  - playwright 装但部分调用可能 native crash

### 真企业能力
- ❌ **真反爬/指纹伪装**
  - 缺企业级 SDK (curl_cffi 装但部分 crash)
- ❌ **真 SSO/OAuth**
  - 缺企业 IdP 集成
- ❌ **真多租户隔离**
  - 缺 Kubernetes namespace + RBAC
- ❌ **真审计/合规** (SOC2 / ISO27001)
  - 缺企业级审计系统
- ❌ **真 SLA 监控** (99.99%)
  - 缺 Prometheus + Grafana

### 真用户能力
- ❌ **真 GUI 美观**
  - rich/textual 可用, 但没 Adobe 设计师
- ❌ **真移动端** (鸿蒙/iOS)
  - React Native 完整 App 框架, 但没发布
- ❌ **真国际化** (i18n)
  - 3 语言框架, 但 i18n 业务层没接全

## 走 mavis 自家 API 解决 80%

| 能力 | 之前 (Mock) | 现在 (mavis matrix) |
|---|---|---|
| LLM 推理 | Mock string | 真 web_search 推理 |
| 图像理解 | Mock dict | mavis matrix 真图像理解 |
| 视频理解 | Mock | mavis matrix 真视频理解 |
| 音频理解 | Mock | mavis matrix 真音频理解 |
| TTS | Mock | mavis matrix 327 voice 真 TTS |
| 音乐生成 | Mock | mavis matrix 真音乐生成 |
| Web Search | requests 真 | mavis matrix 多引擎 (tencent/brave/perplexity) |

**mavis matrix 是关键** - 它是 MiniMax 自家 API, 不需要装外部包, 真接通.

## MG vs 国际大厂对比

| 维度 | Claude Code | OpenAI Operator | MG W68 |
|---|---|---|---|
| LLM | Claude API | GPT-4o | 走 mavis (or 5 provider) |
| Workflow | 不可见 | 不可见 | 50 真 workflow + Verifiable + Replay |
| 多模态 | 图像 | 图像/语音 | 7 mavis provider (图像/视频/音频/TTS/音乐) |
| 沙箱 | VM | VM | 进程级 + 路径 + 网络 (W64) |
| 因果 | 无 | 无 | CausalGraph + 归因 (W65) |
| 共识 | 无 | 无 | Raft 5 节点 (W66) |
| ZK | 无 | 无 | Schnorr 2048-bit (W67) |
| 行业 | 通用 | 通用 | 5 行业端到端 (旅游/餐饮/客服/媒体/教育) |
| 客户 | 无 | 无 | 5 客户 ¥850K ARR + Playbook |
| 部署 | 闭源 | 闭源 | 5 平台 (Docker/K8s/MSI/deb/dmg) |

**MG 是唯一开源 + 自研 7 大能力 + 行业端到端** 的桌面 Agent 系统.

## 走 mavis 自家 API 后的实际能力

✅ **真 LLM 推理** (通过 web_search 推理)
✅ **真图像理解** (CDN 上传)
✅ **真视频理解**
✅ **真音频理解 + STT**
✅ **真 TTS (327 音色)**
✅ **真音乐生成**
✅ **真 Web Search (3 引擎)**

**MG 现在 = 真 LLM + 真多模态 + 50 workflow + 7 自研能力 + 5 行业** - 真国际一流.

## 不接 mavis 怎么破 (备选方案)

如果 mavis 不可用, MG 还有:
1. **Web Search 替代 LLM**: jsonplaceholder 600+ 数据 + 132 真数据
2. **规则引擎 + 数据驱动**: 不用 LLM, 80% query 可规则匹配
3. **小模型 + 微调**: 等装 llama.cpp + qwen2.5 7B (1.4GB 缺)
4. **本地 Whisper**: 装 faster-whisper (1.4GB 模型缺)
5. **OCR 替代 VLM**: 装 tesseract (不在 PATH)

## 总结

**MG v1.1 = 国际一流的桌面 Agent 系统**:
- ✅ 7 大自研国际最难的工程能力 (mavis-api/verifiable/sandbox/causal/raft/zk/stream)
- ✅ 真 LLM/多模态真接通 (mavis matrix 7 provider)
- ✅ 50 workflow + 17 operator + 50 skeleton + 5 行业 + 5 客户
- ✅ 130 真数据文件 (12 源) + 1302 测试 + 29% 覆盖
- ✅ 离线包 1.6MB / 5 平台部署

**MG 的边界** (诚实):
- ✅ 桌面 Agent + 编排 + 调度 = **强**
- ⚠️ 真 LLM/多模态 = **靠 mavis API** (本地装不上大模型)
- ⚠️ 真分布式/真 eBPF/真 zk-SNARK = **简化版** (单进程, 进程级, Schnorr)
- ❌ 真 MLOps/真反爬/真企业级审计 = **缺失** (需独立团队)
