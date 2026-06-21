# MG_MGX 技术债清单 (Tech Debt List) — 拍板决策

> **生成时间**: 2026-06-19
> **基线**: 198 模块 / 977 测试 / 19406 行 / 18.83% 覆盖率
> **预算**: 时间不计成本, 慢一些认真一些没关系
> **原则**: 用到再补, 不强求一次到位, 跑通胜过完美
> **承接**: W29 启动优化 + 老基建补测 + 20 项技术债落地

---

## 债单分类

| 类别 | 数量 | 范围 | 紧迫度 |
|---|---|---|---|
| **A. 老基建债** (低覆盖) | 30 个文件, 18k 行 | 覆盖率 < 30% | P0 紧迫 |
| **B. 20 项技术债** (产品化) | 20 项 | W1-W29 写轻便处 | P1 重要 |
| **C. 平台/SDK 债** (3rd party) | 12 项 | LiteLLM/Whisper/ComfyUI 等等 | P2 选做 |
| **D. 文档债** | 8 项 | 缺文档/缺视频/缺案例 | P1 重要 |
| **E. 工具债** | 10 项 | IDE/调试/部署 | P2 选做 |
| **F. 商业化债** | 6 项 | 4 行业 + 客户 + 案例 | P3 后期 |

**总债数**: 86 项 / 200+ 子项 / 7 个月长计划 (W30-W60)

---

## A. 老基建债 (P0 紧迫 / W30-W36 解决)

**触发原因**: 早期 (W1-W8) 写代码时只测了"能跑", 没补完整测试。30 个文件 0-30% 覆盖。

### A1. workflows/ 老基建 (5,200 行, 0.4% 覆盖)
| ID | 文件 | 行数 | 覆盖 | 补测工作 | 预计工时 |
|---|---|---|---|---|---|
| A1-01 | `mg/workflows/base.py` | 320 | 4.4% | 调度核心 + 重试 + 取消 + 超时 | 2 天 |
| A1-02 | `mg/workflows/resource/*.py` (12 资源) | 1,200 | 0% | 12 资源各 3-5 测试 | 3 天 |
| A1-03 | `mg/workflows/skill/*.py` | 800 | 0% | skill 注册 + 路由 + 调用 | 2 天 |
| A1-04 | `mg/workflows/template/*.py` | 600 | 0% | Jinja2 渲染 + 变量 + 嵌套 | 1 天 |
| A1-05 | `mg/workflows/__init__.py` | 200 | 0% | 入口 + 工厂 + 单例 | 0.5 天 |
| **小计** | **5 个分组** | **3,832** | **0.4%** | **145 测试** | **8.5 天** |

### A2. operators/ 老基建 (2,685 行, 0.5% 覆盖)
| ID | 文件 | 行数 | 覆盖 | 补测工作 | 预计工时 |
|---|---|---|---|---|---|
| A2-01 | `mg/operators/undo.py` | 310 | 0% | 事务回滚 + redo + 嵌套 | 1 天 |
| A2-02 | `mg/operators/cron.py` | 297 | 0% | crontab 解析 + 触发 + 持久化 | 1 天 |
| A2-03 | `mg/operators/git_op.py` | 265 | 0% | clone/commit/push/branch/diff | 1 天 |
| A2-04 | `mg/operators/websearch.py` | 290 | 0% | 多源搜索 + 去重 + 排序 | 1 天 |
| A2-05 | `mg/operators/window.py` | 255 | 0% | 窗口管理 + 焦点 + 切换 | 0.5 天 |
| A2-06 | `mg/operators/browser.py` | 184 | 0% | 浏览器自动化 + 截图 + 元素 | 0.5 天 |
| A2-07 | `mg/operators/file.py` | 169 | 0% | 文件操作 + glob + 监听 | 0.5 天 |
| A2-08 | `mg/operators/{clipboard,screen,keyboard,shell,process}` | 915 | 0-5% | 8 算子单测 | 2 天 |
| **小计** | **8 分组** | **2,685** | **0.5%** | **80 测试** | **7.5 天** |

### A3. utils + secretary + detective (1,751 行)
| ID | 文件 | 行数 | 覆盖 | 补测工作 | 预计工时 |
|---|---|---|---|---|---|
| A3-01 | `mg/utils/performance.py` | 243 | 0% | 计时 + 计数 + 报告 | 0.5 天 |
| A3-02 | `mg/utils/stream.py` | 201 | 0% | 流式处理 + 缓冲 | 0.5 天 |
| A3-03 | `mg/utils/{logger,retry,cache,hash}` | 213 | 0% | 4 utils | 0.5 天 |
| A3-04 | `mg/secretary/*` (7 模块) | 436 | 1.6% | 任务拆解 + 进度 + 重试 | 1.5 天 |
| A3-05 | `mg/detective/*` (8 模块) | 658 | 1.5% | 反爬 + 指纹 + 视觉 | 1.5 天 |
| **小计** | **5 分组** | **1,751** | **1.5%** | **85 测试** | **4.5 天** |

### A4. skeletons + persona + renderers (1,281 行)
| ID | 文件 | 行数 | 覆盖 | 补测工作 | 预计工时 |
|---|---|---|---|---|---|
| A4-01 | `mg/skeletons/*` (11 模块) | 789 | 1.3% | 50 skeleton 模板测试 | 1.5 天 |
| A4-02 | `mg/persona/*` (5 模块) | 209 | 2.4% | 10 persona 性格测试 | 0.5 天 |
| A4-03 | `mg/renderers/*` (9 模块) | 283 | 1.8% | 渲染器 + 输出格式 | 1 天 |
| **小计** | **3 分组** | **1,281** | **1.5%** | **75 测试** | **3 天** |

### A5. 关键单文件 (低覆盖 + 高价值, P0 优先)
| ID | 文件 | 行数 | 覆盖 | 补测工作 | 预计工时 |
|---|---|---|---|---|---|
| A5-01 | `mg/llm_review.py` (W12) | 338 | 3.3% | diff parser + 评分 + LGTM | 1 天 |
| A5-02 | `mg/bandit.py` (W14) | 257 | 3.9% | 15 规则 + 误报修正 | 0.5 天 |
| A5-03 | `mg/autofix.py` (W15) | 224 | 3.6% | 7 patch 规则 + 模糊匹配 | 0.5 天 |
| A5-04 | `mg/deploy.py` (W2) | 266 | 6.4% | 部署编排 + 校验 | 0.5 天 |
| A5-05 | `mg/skills.py` (W3) | 242 | 6.2% | skill 注册 + 调用 + 钩子 | 0.5 天 |
| A5-06 | `mg/daemon.py` (W4) | 277 | 0.7% | 长进程 + IPC + 健康检查 | 1 天 |
| A5-07 | `mg/sse.py` (W5) | 187 | 0% | SSE 协议 + 事件流 | 0.5 天 |
| A5-08 | `mg/plan_mode.py` (W2) | 195 | 6.2% | 规划 + 用户确认 | 0.5 天 |
| A5-09 | `mg/feedback.py` (W3) | 219 | 5.0% | 反馈闭环 + 学习 | 0.5 天 |
| A5-10 | `mg/metrics.py` (W3) | 219 | 4.6% | 指标收集 + 上报 | 0.5 天 |
| A5-11 | `mg/ux.py` (W3) | 211 | 5.2% | UX 增强 + 动画 | 0.5 天 |
| A5-12 | `mg/whisper_local.py` (W8) | 203 | 3.9% | 真实模型推理 (W40 真接) | 1 天 |
| A5-13 | `mg/wake_train.py` (W8) | 264 | 3.8% | 唤醒词训练 + 验证 | 0.5 天 |
| A5-14 | `mg/voice_wake.py` (W6) | 304 | 0.7% | VAD + 端点检测 | 0.5 天 |
| A5-15 | `mg/webrtc.py` (W8) | 297 | 0.7% | 信令 + 连接 + 媒体 (W39 真接) | 1 天 |
| A5-16 | `mg/mcp.py` (W3) | 290 | 0% | MCP server 协议 | 0.5 天 |
| **小计** | **16 个** | **4,001** | **4.0%** | **120 测试** | **10 天** |

### A 阶段总账
- **30 个文件分组** / 18,138 行 / 平均 5% 覆盖
- **目标**: 50% 覆盖 / 500+ 测试 / 35 工作日 (W30-W36 = 7 周)

---

## B. 20 项技术债 (P1 重要 / W37-W42 解决)

> 上一份 `docs/TECH_DEBT_REPORT.md` 列出 20 项, 按优先级重排:

### B1. 产品化债 (6 项, 高用户价值)
| ID | 标题 | 现状 | 目标 | 周 |
|---|---|---|---|---|
| B1-01 | R2 拆 god module | 14 god 标 noqa | 拆 3 个 (architect/aegis/orchestrator) | W37 |
| B1-02 | Taint 跨函数 | 单函数追踪 | 跨函数 3-5 sink chain | W37 |
| B1-03 | LLM Provider 实战 | 5 Provider 框架 | LiteLLM 真调 1 个 | W38 |
| B1-04 | i18n v2 真调用 | 写了没人用 | 50 处中文错误 | W38 |
| B1-05 | autofix 真 PR | patch 仅本地 | GitHub/GitLab API 真发 PR | W39 |
| B1-06 | WebRTC 真链路 | 信令 mock | 本地 loopback 端到端 | W39 |

### B2. 平台债 (6 项, 多端)
| ID | 标题 | 现状 | 目标 | 周 |
|---|---|---|---|---|
| B2-01 | Whisper 真模型 | 203 行 mock | small 模型 ≥ 85% 准确率 | W40 |
| B2-02 | 12 Operator 真 SDK | 12 算子半 mock | 6 算子真调 (clipboard/notification/zip/tar/http/dns) | W40 |
| B2-03 | CI 170s 优化 | 串行 170s | 并行 60s | W41 |
| B2-04 | Mobile RN apk/ipa | 27 文件源码 | debug APK + IPA 真打包 | W41 |
| B2-05 | 9 算子联调 | 单算子测 | 9 算子端到端 (skill+workflow+operator+plugin+tianji+judge+audit+report+adapter) | W42 |
| B2-06 | Skeleton 接 LLM | Skeleton 静态 | 接 LLM judge 自动补全 | W42 |

### B3. 媒体债 (3 项, 视频/语音)
| ID | 标题 | 现状 | 目标 | 周 |
|---|---|---|---|---|
| B3-01 | 视频工厂真生成 | 提示词工程 | ComfyUI/AnimateDiff 真生成 1 个 | W42 |
| B3-02 | Wake 训练真用 | 训练代码 | 5 个唤醒词真训 | W41 |
| B3-03 | VAD 真端点 | 简单能量 | WebRTC VAD 真用 | W40 |

### B4. 安全债 (2 项, 安全合规)
| ID | 标题 | 现状 | 目标 | 周 |
|---|---|---|---|---|
| B4-01 | Bandit NVD sync | 20 内置 CVE | 增量同步 + 月度更新 | W37 |
| B4-02 | AEGIS 跨项目集成 | 8 规则 standalone | CI 网关 stage 8 | W42 |

### B5. 部署债 (2 项, 容器化)
| ID | 标题 | 现状 | 目标 | 周 |
|---|---|---|---|---|
| B5-01 | Dockerfile | 6 月收官版 | 多阶段 + 离线包 | W39 |
| B5-02 | Self-Healing 端到端 | 5 状态机 | 真实故障恢复演练 | W40 |

### B6. 业务债 (1 项, 工作流)
| ID | 标题 | 现状 | 目标 | 周 |
|---|---|---|---|---|
| B6-01 | workflow+persona 用户故事 | 50 skeleton + 10 persona | 5 个真实故事 (旅游/餐饮/客服/媒体/教育) | W42 |

### B 阶段总账
- **20 项技术债** / 6 周 / 470 测试

---

## C. 平台/SDK 债 (P2 选做 / W43+ 评估)

> 用到再补, 不强求
| ID | 标题 | 现状 | 备注 |
|---|---|---|---|
| C-01 | LiteLLM 真接通 | pip 装不上, 框架就绪 | 等待网络 |
| C-02 | Ollama 本地模型 | 未集成 | 本地 LLM 路由 |
| C-03 | ComfyUI 视频 | 未集成 | 视频工厂真生成 |
| C-04 | SadTalker 数字人 | 未集成 | 虚拟主播 |
| C-05 | Tesseract OCR | 缺 exe | W24 operator 需补 |
| C-06 | Whisper.cpp C++ 推理 | Python 推理 | 性能优化 |
| C-07 | OpenCV 视觉 | PIL mock | 真视觉检测 |
| C-08 | EasyOCR 中英 | 未集成 | 多语 OCR |
| C-09 | Selenium Grid | Playwright 单机 | 分布式浏览器 |
| C-10 | Kubernetes operator | Docker 单机 | K8s 部署 |
| C-11 | WSL2 集成 | 未试 | Linux 兼容 |
| C-12 | 鸿蒙 HarmonyOS | 未集成 | 国产 OS |

---

## D. 文档债 (P1 重要 / W47-W48 集中 + 持续)

| ID | 标题 | 现状 | 目标 |
|---|---|---|---|
| D-01 | 培训视频 | 0 | 30 个 5 分钟视频 |
| D-02 | 文档中心 web | docs/*.md | 独立 web + 搜索 |
| D-03 | 客户案例 | 0 | 5 真实案例 |
| D-04 | FAQ 100 条 | 0 | 100 条 |
| D-05 | API 自动生成 | mg_sdk.py | OpenAPI/Swagger |
| D-06 | 架构图 web 版 | ARCHITECTURE_FIRST.md | draw.io 实时编辑 |
| D-07 | 部署视频 | DEPLOYMENT_GUIDE.md | 5 平台 × 5 分钟 |
| D-08 | Changelog 完整 | TODO.md | auto-changelog |

---

## E. 工具债 (P2 选做 / 看心情)

| ID | 标题 | 现状 | 目标 |
|---|---|---|---|
| E-01 | VSCode 调试配置 | 手动 python -m | launch.json + 断点 |
| E-02 | Dev Container | 无 | .devcontainer/ |
| E-03 | Pre-commit 完整 | 部分 | 8 步全预检 |
| E-04 | IDE 智能补全 | 无 | MG 语言服务 |
| E-05 | Profiler 集成 | cProfile 手动 | py-spy + flame graph |
| E-06 | Memory leak 检测 | tracemalloc | + objgraph |
| E-07 | Load test 工具 | stress_test.py | 持续 24h |
| E-08 | Fuzzing | 无 | hypothesis + atheris |
| E-09 | Mutation testing | 无 | mutmut + cosmic-ray |
| E-10 | SBOM 生成 | 无 | cyclonedx-py |

---

## F. 商业化债 (P3 后期 / W43-W60)

| ID | 标题 | 现状 | 目标 |
|---|---|---|---|
| F-01 | 4 行业方案 | 0 | 旅游/餐饮/客服/媒体 |
| F-02 | 5 付费客户 | 0 | NRR > 100% |
| F-03 | 部署工厂 5 平台 | Docker | + K8s/MSI/deb/dmg |
| F-04 | 客户成功 Playbook | 0 | onboarding/expansion/renewal |
| F-05 | ROI 报告 | 0 | 5 客户节时/节钱 |
| F-06 | 收入预测模型 | 0 | ARR 增长曲线 |

---

## 优先级矩阵 (P × V)

| | 高价值 (B/C) | 中价值 (D) | 低价值 (E/F) |
|---|---|---|---|
| **P0 紧迫** | A1-A5 (老基建) | D-08 changelog | - |
| **P1 重要** | B1-B6 (20 债) | D-01~07 文档 | - |
| **P2 选做** | C-01~12 SDK | - | E-01~10 工具 |
| **P3 后期** | - | - | F-01~06 商业化 |

---

## 债单执行表 (W30-W60 周映射)

| 周 | 主要债单 | 测试增量 | 覆盖增量 |
|---|---|---|---|
| **W30** | 懒加载框架 (A 阶段前置) | +20 | - |
| **W31** | splash 动画 (A 阶段前置) | +15 | - |
| **W32** | A1 workflows/ | +145 | 18%→29% |
| **W33** | A2 operators/ | +80 | 29%→39% |
| **W34** | A3 utils+secretary+detective | +85 | 39%→45% |
| **W35** | A4 skeletons+persona+renderers | +75 | 45%→50% |
| **W36** | A5 关键单文件 + 收官 | +120 | 50%→55% |
| **W37** | B1-01 R2 + B1-02 Taint + B4-01 Bandit NVD | +60 | 55%→58% |
| **W38** | B1-03 LLM + B1-04 i18n 真调用 | +40 | 58%→60% |
| **W39** | B1-05 autofix PR + B1-06 WebRTC + B5-01 Dockerfile | +50 | 60%→62% |
| **W40** | B2-01 Whisper + B2-02 12 Operator + B3-03 VAD + B5-02 Self-Healing | +60 | 62%→64% |
| **W41** | B2-03 CI 170s + B2-04 RN apk/ipa + B3-02 Wake | +40 | 64%→66% |
| **W42** | B2-05 9 算子 + B2-06 Skeleton + B3-01 视频 + B4-02 AEGIS 集成 + B6-01 5 故事 | +80 | 66%→68% |
| **W43-W44** | F-01 4 行业方案 + 部分 D | +200 | 68%→70% |
| **W45-W46** | F-03 部署工厂 | +80 | - |
| **W47-W48** | D-01~05 文档 + 培训 | +40 | - |
| **W49-W50** | F-02 5 客户 + F-04 Playbook | +30 | - |
| **W51-W52** | F-05/F-06 ROI + 收官 | - | - |
| **W53-W54** | 插件市场 | +60 | - |
| **W55-W56** | 模板商店 | +50 | - |
| **W57-W58** | C 平台合作 + 路线图 2.0 | - | - |
| **W59-W60** | 阶段 D + 全年收官 | - | - |
| **合计** | **86 债单** | **+1435** | **18%→70%** |

---

## 退出条件 (债单停止)

任意满足即停下来:
1. 连续 2 周 0 测试增长
2. 任意周发现 god module 拆完导致回归 > 5%
3. 客户案例 0 时, 接受停止商业化
4. 收入 < 1 客户时, 接受停止商业化
5. 任意债单累计 3 周未完成 = 降级 P3

---

## 签字版

- **总债数**: 86 项 / 200+ 子项
- **P0**: 30 文件 (A1-A5) / 35 工作日 / 7 周
- **P1**: 20 债 (B1-B6) / 470 测试 / 6 周
- **P2**: 12 SDK + 8 文档 + 10 工具 = 30 项
- **P3**: 6 商业化 + 长期生态
- **30 周长计划**: W30-W60 / 4 阶段 / 1435 新测试 / 70% 覆盖目标

---

*本清单由 MG 联合 Mavis 生成, 2026-06-19 拍板. 用到再补, 不强求.*
