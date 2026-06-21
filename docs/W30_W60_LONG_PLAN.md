# MG_MGX 长计划 W30-W60 (30 周 / 7 个月)

> **承接**: W1-W29 完成 (198 模块 / 977 测试零回归 / 5 大基础设施 / 3 明星机制 / Adobe 20 角色 / 离线包 1.6MB)
> **基线日期**: 2026-06-19
> **目标日期**: 2027-01-15 (W60 收官)
> **预算**: 时间不计成本, 慢一些认真一些没关系
> **核心指标**:
> - 测试覆盖率: 18.83% → **70%+** (工业级)
> - 模块数: 198 → **300+** (持续扩张)
> - 测试用例: 977 → **3000+**
> - 零回归: 保持 100%
> - 0 critical AEGIS: 保持

---

## 总览 (30 周 = 4 个阶段)

| 阶段 | 周次 | 主题 | 核心交付 |
|---|---|---|---|
| **阶段 A** | W30-W36 (7 周) | **快加载慢展示 + 老基建补测** | 懒加载框架 + 老代码 18k 行补测 + 覆盖率 18% → 50% |
| **阶段 B** | W37-W42 (6 周) | **20 项技术债真落地** | 6 大产品化债 + 6 大平台债 + 5 大企业债 + 3 大媒体债 |
| **阶段 C** | W43-W52 (10 周) | **商业化 + 案例 + 部署 + 培训** | 4 大行业方案 + 部署工厂 + 培训视频 + 客户案例 |
| **阶段 D** | W53-W60 (8 周) | **长期生态 (插件市场 + 模板商店 + 合作)** | 插件市场 + 模板商店 + 4 合作 + 路线图 2.0 |

---

## 阶段 A: W30-W36 7 周 — 慢展示 + 老基建补测

### 原则
- **快加载**: 启动 < 100ms (W29 已 17ms, W30 进一步到 < 50ms)
- **慢展示**: splash + 转场 + 进度条 + 真动画
- **老基建补测**: workflows/operators/utils/secretary 18k 行 → 50% 覆盖

### W30 (1 周) — 懒加载框架升级
- **核心**: 把 `mg/boot.py` 66 lazy 模块改成 module-level `__getattr__`
- **目标**: `import mg` < 50ms, 真正 0 cost 启动
- **交付**:
  - `mg/__init__.py` 加 `__getattr__` lazy 分发
  - `mg/boot.py` LazyModule 接入 PEP 562
  - 测试: 20 个 (含 subprocess 启动时间测量)
- **风险**: 循环引用 / 异常路径, 必修

### W31 (1 周) — splash 动画 + 转场
- **核心**: ANSI color splash → 真动画 (cursor + progress + steps)
- **目标**: 启动到 ready 期间有 6 个动画阶段
- **交付**:
  - `mg/boot/splash.py` (80 行, ANSI escape + box drawing)
  - `mg/boot/animation.py` (30 行, 帧序列)
  - 6 stage 进度条 + 颜色渐变
  - 测试: 15 个 (snapshot 重放)

### W32 (1 周) — workflows/ 54 文件补测
- **核心**: 老基建 1: workflows/ 3,832 行 → 70% 覆盖
- **目标**: 覆盖率 18% → 30% (整体)
- **交付**:
  - `tests/test_workflows_base.py` (50 测试) - workflow 调度核心
  - `tests/test_workflows_resource.py` (40 测试) - 12 资源模块
  - `tests/test_workflows_skill.py` (30 测试) - skill 注册
  - `tests/test_workflows_template.py` (25 测试) - 模板渲染
  - 总 +145 测试, 整体覆盖率 +11 个百分点

### W33 (1 周) — operators/ 17 文件补测
- **核心**: 老基建 2: operators/ 2,685 行 → 70% 覆盖
- **目标**: 覆盖率 30% → 40% (整体)
- **交付**:
  - `tests/test_operators_all.py` (80 测试) - 17 算子单测
  - undo/cron/git_op/websearch/window/clipboard 8 算子深度
  - 9 算子基础 mock
  - 总 +80 测试, 整体覆盖率 +10 个百分点

### W34 (1 周) — utils + secretary + detective 补测
- **核心**: 老基建 3: utils 657 + secretary 436 + detective 658 = 1,751 行
- **目标**: 覆盖率 40% → 46% (整体)
- **交付**:
  - `tests/test_utils_all.py` (30 测试) - 5 utils 模块
  - `tests/test_secretary.py` (25 测试) - 7 secretary 模块
  - `tests/test_detective.py` (30 测试) - 8 detective 模块
  - 总 +85 测试, 整体覆盖率 +6 个百分点

### W35 (1 周) — skeletons + persona + renderers 补测
- **核心**: 老基建 4: skeletons 789 + persona 209 + renderers 283 = 1,281 行
- **目标**: 覆盖率 46% → 50% (整体)
- **交付**:
  - `tests/test_skeletons.py` (40 测试) - 11 skeleton
  - `tests/test_persona.py` (15 测试) - 5 persona
  - `tests/test_renderers.py` (20 测试) - 9 renderer
  - 总 +75 测试, 整体覆盖率 +4 个百分点

### W36 (1 周) — 阶段 A 收官
- **核心**: 全量回归 + 性能基线 + 文档 + F 盘备份
- **目标**: 覆盖率 ≥ 50% (工业级过渡), 0 回归
- **交付**:
  - `docs/W30_W36_QA_AUDIT.md` (阶段 A 报告)
  - `outputs/qa_r3/w36_coverage.json` (基线快照)
  - 性能: 启动 < 50ms, 回归 < 35s
  - F 盘备份 (1456 → 1700+ 文件)

### 阶段 A 收官指标
| 指标 | W29 基线 | W36 目标 |
|---|---|---|
| 覆盖率 | 18.83% | **50%** |
| 测试用例 | 977 | **1362** (+385) |
| 启动 | 17ms | **< 50ms** |
| Splash | 6 stage | 6 + 动画 |
| 零回归 | 100% | 100% |
| 文档 | 20 篇 | **22 篇** |

---

## 阶段 B: W37-W42 6 周 — 20 项技术债真落地

> **前置**: W30-W36 已达 50% 覆盖, 老基建质量过关
> **目标**: 把 20 项技术债从"能跑"变成"工业级"

### W37 (1 周) — Tech Debt #1 R2 拆 god + #2 Taint 跨函数
- **核心**: 重构 god module + 真跨函数污点
- **交付**:
  - R2 拆 3 个 god module (architect / aegis / orchestrator)
  - Taint v2: 跨函数追踪 (CFG 简化版, 3-5 个 sink chain)
  - 测试: 60 个
- **里程碑**: god module 数 14 → 11, Taint 跨函数真实命中

### W38 (1 周) — Tech Debt #3 LLM Provider 实战 + #4 i18n v2 真调用
- **核心**: LiteLLM 真模型接入 + i18n 真在 CLI 输出中文
- **交付**:
  - LLM Provider 真测 5 provider (LiteLLM 真调, OpenAI/Anthropic 离线 mock)
  - i18n v2 接入 cli.py / errors.py / daemon.py
  - 至少 50 处中文错误信息
  - 测试: 40 个

### W39 (1 周) — Tech Debt #5 autofix 真 PR + #6 WebRTC 真链路
- **核心**: autofix 走 GitHub/GitLab API 真发 PR + WebRTC 端到端
- **交付**:
  - `mg/autofix/pr.py` (PR 模板 + diff patch + auto-create)
  - WebRTC 信令 + 真实连接 (本地 loopback)
  - 测试: 50 个 (含 e2e loopback)

### W40 (1 周) — Tech Debt #7 Whisper 真模型 + #8 12 Operator 真 SDK
- **核心**: Whisper 真实模型推理 + 12 Operator 至少 6 个真调
- **交付**:
  - Whisper small 模型 (244MB) 真实推理, ASR 准确率 ≥ 85%
  - clipboard / notification / zip / tar / http / dns 6 算子真测
  - 测试: 60 个

### W41 (1 周) — Tech Debt #9 CI 170s 优化 + #11 Mobile RN apk/ipa
- **核心**: CI 网关 170s → 60s + RN 真打包
- **交付**:
  - 7 stage 并行 (asyncio.gather) 节省 60s
  - RN 真 Android APK + iOS IPA (debug build)
  - 测试: 40 个

### W42 (1 周) — Tech Debt #12-#15 算子联调 + Skeleton 接 LLM + 视频工厂真生成 + AEGIS apps/
- **核心**: 4 项集成债
- **交付**:
  - 9 算子联调 (skill+workflow+operator+plugin+tianji+judge+audit+report+adapter)
  - Skeleton v3 接 LLM judge 自动补全
  - 视频工厂真生成 (ComfyUI / AnimateDiff / SadTalker 至少 1)
  - AEGIS 集成 CI 网关 stage 8
  - 测试: 80 个

### 阶段 B 收官指标
| 指标 | W36 | W42 目标 |
|---|---|---|
| 模块数 | 198 | **220** |
| 测试用例 | 1362 | **1700** |
| Tech Debt 落地 | 5/20 (明星+Adobe+W29) | **20/20** |
| 0 critical AEGIS | 0 | 0 (保持) |
| 文档 | 22 篇 | **26 篇** |

---

## 阶段 C: W43-W52 10 周 — 商业化 + 案例 + 部署 + 培训

### W43-W44 (2 周) — 4 大行业方案
- **目标**: 旅游 / 餐饮 / 客服 / 媒体 4 套完整行业方案
- **交付**:
  - 行业 1 - **旅游 MG**: 行程规划 + 景点 + 票务 + 提醒 + 拍照 + 分享
  - 行业 2 - **餐饮 MG**: 排队 + 点单 + 后厨 + 配送 + 评价 + 复购
  - 行业 3 - **客服 MG**: 多渠道接入 + 工单 + 知识库 + SLA + 升级
  - 行业 4 - **媒体 MG**: 选题 + 写稿 + 配图 + 视频 + 多平台分发
- **每套**: 30+ skeleton + 5 persona + 部署 + 培训
- **测试**: 200 个 (4 行业 × 50)
- **文档**: 4 篇行业白皮书

### W45-W46 (2 周) — 部署工厂
- **核心**: 1 命令部署 MG 到客户环境
- **交付**:
  - `scripts/deploy_factory.py` (5 平台: Docker / K8s / Windows MSI / Linux deb / Mac dmg)
  - `mg/deploy/factory.py` (部署编排)
  - 4 行业方案各 5 平台 = 20 个部署包
  - 部署文档 + 视频
- **测试**: 80 个 (部署验证)

### W47-W48 (2 周) — 培训视频 + 文档中心
- **核心**: 让非技术人员 30 分钟会用 MG
- **交付**:
  - 30 个培训视频 (5 分钟 × 30 主题)
  - 文档中心 (md + html + 搜索)
  - 客户案例库 (10 个真实场景)
  - FAQ 100 条
- **工具**: whisper_local 生成字幕 + video_factory 生成片段
- **测试**: 40 个 (内容质量)

### W49-W50 (2 周) — 客户成功 + 案例
- **核心**: 5 个付费客户, 5 个案例
- **交付**:
  - 5 客户 onboarding 流程
  - 5 案例 PDF + 视频
  - ROI 报告 (5 客户节时 / 节钱)
  - 客户反馈 + NRR > 100%
- **内部**: 客户成功 Playbook

### W51-W52 (2 周) — 阶段 C 收官
- **核心**: 商业化 v1 + 年度报告
- **交付**:
  - `docs/W43_W52_COMMERCIAL_REPORT.md` (商业化 v1 报告)
  - 4 行业方案 + 5 客户案例 + 部署工厂 + 培训
  - 收入预测 + 增长曲线
  - **W52 收官**: 商业化 v1 发布

### 阶段 C 收官指标
| 指标 | W42 | W52 目标 |
|---|---|---|
| 行业方案 | 0 | **4 套** |
| 客户案例 | 0 | **5 真实** |
| 培训视频 | 0 | **30** |
| 部署平台 | 1 (Docker) | **5** |
| 文档中心 | docs/ | **独立 web** |
| 收入 | 0 | **5 付费客户** |

---

## 阶段 D: W53-W60 8 周 — 长期生态

### W53-W54 (2 周) — 插件市场
- **核心**: 让第三方开发者卖插件
- **交付**:
  - `mg/marketplace/` (插件市场后端)
  - `web/marketplace/` (插件市场前端, web 端)
  - 100 插件上架 (MG 自研 50 + 第三方 50)
  - 插件评分 + 评论 + 下载
- **测试**: 60 个 (市场 + 上架 + 下载)

### W55-W56 (2 周) — 模板商店
- **核心**: 让第三方设计师卖 skeleton + persona
- **交付**:
  - `mg/template_store/` (模板商店后端)
  - 50 skeleton + 20 persona 上架
  - 模板预览 + 试运行 + 购买
  - 设计师分成
- **测试**: 50 个

### W57-W58 (2 周) — 4 合作 + 路线图 2.0
- **核心**: 4 战略合作 + 公开路线图
- **交付**:
  - 合作 1: LiteLLM (LLM 接入)
  - 合作 2: Ollama (本地模型)
  - 合作 3: ComfyUI (视频生成)
  - 合作 4: Whisper.cpp (语音转写)
  - `docs/MG_ROADMAP_2.0.md` (公开路线图 2027)

### W59-W60 (2 周) — 阶段 D + 年度收官
- **核心**: 全年收官 + 2027 路线图
- **交付**:
  - `docs/MG_ANNUAL_REPORT_2026.md` (年报)
  - 2027 路线图 (W61-W90 30 周长计划)
  - 全年数据: 300 模块 / 3000 测试 / 4 行业 / 5 客户 / 100 插件 / 50 模板
  - 2027 目标: 50 付费客户 + 1000 万 ARR

### 阶段 D 收官指标
| 指标 | W52 | W60 目标 |
|---|---|---|
| 插件数 | 5 (示例) | **100** |
| 模板数 | 50+10 (内置) | **150** |
| 战略合作 | 0 | **4** |
| 付费客户 | 5 | **20** |
| 文档 | 30 篇 | **50 篇** |

---

## 全程风险与对策

| 风险 | 概率 | 影响 | 对策 |
|---|---|---|---|
| 外部依赖阻塞 (LiteLLM / Whisper 模型) | 高 | 中 | 全部 mock 兜底, 真接通时再切换 |
| 老基建 18k 行补测时间翻倍 | 中 | 高 | 分批推进, 每周 5% 不贪多 |
| 客户案例拿不到 | 高 | 中 | 先做 5 内部案例 (MG 自己做 MG), 真实场景可演示 |
| 收入不及预期 | 中 | 中 | 不强求 5 客户, 1 客户深度合作 + 4 试用 |
| Mavis 主进程 NULL 指针崩溃 | 中 | 中 | 隔离子进程 + 切 Mavis session |
| Adobe 20 角色审计发现新债 | 中 | 低 | 持续跑, 0 critical 是硬指标 |
| 视频工厂真生成效果差 | 中 | 中 | 接受 mock 视频 + 提示词工程兜底 |

---

## 关键里程碑

| 周 | 里程碑 |
|---|---|
| W30 | `import mg` < 50ms, 66 lazy 模块接入 PEP 562 |
| W36 | 覆盖率 50% / 1362 测试 / 0 回归 |
| W42 | 20 项技术债全落地 / 1700 测试 |
| W52 | 4 行业方案 / 5 客户 / 部署工厂 / 商业化 v1 |
| W60 | 插件市场 100 / 模板商店 150 / 4 合作 / 路线图 2.0 |

---

## 资源预算

| 项 | W30-W36 | W37-W42 | W43-W52 | W53-W60 | 合计 |
|---|---|---|---|---|---|
| 新增模块 | 20 | 22 | 30 | 25 | **97** |
| 新增测试 | 385 | 338 | 520 | 200 | **1443** |
| 新增文档 | 2 | 4 | 10 | 12 | **28** |
| 新增文件 | 800 | 600 | 1500 | 800 | **3700** |
| F 盘备份次数 | 7 | 6 | 10 | 8 | **31** |

---

## 不做什么 (Out of Scope)

明确 W30-W60 **不做**的事:
- ❌ 不做浏览器扩展 (Chrome Extension)
- ❌ 不做 VS Code 插件
- ❌ 不做桌面 GUI (PyQt/Tauri/Electron)
- ❌ 不做分布式调度 (Celery/RQ) - 单机够用
- ❌ 不做自定义 IDE - 用 VSCode 即可
- ❌ 不做自定义浏览器 - 用 Playwright + Edge
- ❌ 不做 SaaS - 4 层架构私有化
- ❌ 不做区块链 / NFT / Web3 - 跟企业办公无关
- ❌ 不做 AR/VR/MR - 企业用不上
- ❌ 不做游戏引擎 - 不是 MG 方向

---

## 签字版

- **总目标**: 30 周 / 7 个月 / 4 阶段 / 1443 新测试 / 97 新模块 / 商业化 v1
- **关键路径**: W30 懒加载 → W36 50% 覆盖 → W42 20 债落地 → W52 商业化 → W60 生态
- **退出条件**: 任意周连续 2 周 0 测试增长 = 停下来重新评估
- **回滚条件**: 任意周发现 god module 拆完导致回归 > 5% = 接受 god 标 noqa

---

*本计划由 MG 联合 Mavis 生成, 2026-06-19 拍板.*
