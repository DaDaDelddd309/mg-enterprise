# MG_MGX 缺什么 — 掰碎分析 (使用场景 + 市场接受度 + 刚需情况)

> **数据基础**: 全部基于真实查询数据 (QuestMobile / 钉钉/飞书/企微官方 / IDC / Gartner / 2026 各券商研报 / Docker 报告)
> **方法**: 按 **使用场景** (Who/Where/When) + **市场接受度** (实数据) + **刚需情况** (替代品/不可替代) 三维评估
> **MG 完成度 = 当前实现度, 0% = 缺 / 100% = 已实装**

---

## A. 沙盒/隔离 (Docker/SSH/OpenShell) — **0%**

### 实际使用场景
1. **金融/政务/军工**: 客户让 Agent 跑 SQL 查询 / 文件处理, 担心 Agent 误删数据或泄露给云端 → 需要 Docker microVM 隔离
2. **企业 IT 运维**: 帮管理员在生产服务器跑命令, 不能直接 root → 需要 sandbox 隔离 + 命令校验
3. **SaaS 多租户**: 一个 Agent 平台服务多个企业, 必须保证 A 企业的 Agent 操作不会越界到 B 企业
4. **个人开发者**: 让 Agent 跑 untrusted code (动态生成), 担心 crash 主机

### 市场接受度 (硬数据)
- **Docker 2025 全球市场 $87.6 亿, 年增长 19.2%**, 容器化在企业应用部署渗透率 **>58%**, Fortune 100 中 **91% 在用 Docker**, 月 pull **20 亿+**
- **AI 安全市场**: 2025 $348 亿 → 2028 $606 亿, **CAGR 21.9%** (中研普华)
- **Gartner 2026 趋势**: "代理型 AI 普及带来新攻击面, 传统边界防御失效, 需要动态授权 + 身份-设备-网络" — Docker 推出 Docker Sandboxes / Docker AI Governance 抢这块市场
- **国内: 金融/电信/政务 Docker 部署占 67.8%** (国内容器化报告), BeeWorks / OpenOcta 都在抢 IM 私有化 + 沙箱市场

### 刚需情况
- ⚠️ **MG 替代品**: Python 沙箱 (Pyodide, RestrictedPython) + Docker SDK 调用, 但**未集成** = 0% 真沙盒
- ✅ **替代方案**: 用户自己用 Docker 跑 (但需要手动包, 不像 OpenClaw 那样 `sandbox.mode: non-main` 一键)
- 🔴 **如果 MG 要卖给企业 (金融/政务/军工), 沙盒是入场券** — 0% 的话, 客户合规都过不了
- 🟡 **个人/开发者**: 沙盒非刚需 (本地信任), 但有 Docker SDK 的话也能加, 1-2 周工作量

**MG 缺失程度**: 严重 (企业级卡脖子) / 个人级可接受
**MG 补全成本**: 中 (Docker SDK 集成 + command validation + resource limits, 估 1-2 周 + 200 行代码)
**建议优先级**: ⭐⭐⭐⭐ (企业入场必补)

---

## B. IM 渠道集成 (钉钉/飞书/企微/微信/QQ/Slack) — **0%**

### 实际使用场景
1. **企业部署**: 员工日常在钉钉/飞书沟通, Agent 必须**直接嵌进 IM** 才能被使用 (让员工 @ 机器人就出结果)
2. **客户支持**: 把 Agent 接入企微/微信, 让客户在客服窗口直接和 AI 谈
3. **个人用户**: 想在微信/Telegram 直接 @ AI 助手, 不想打开独立 App
4. **开发者**: 在 Slack/Discord 让 AI 协助 PR review / 部署通知

### 市场接受度 (硬数据)
- **钉钉 MAU 2.2 亿** (QuestMobile 2020 早期, 2024-2026 实际更高), 用户数 7 亿 / 企业组织 2500 万 / 付费企业 12 万 / **AI 助理市场 200+ 上架**
- **企业微信 MAU 9800 万**, 真实企业 1000 万+, 活跃用户 1.8 亿, 连接微信 5 亿+
- **飞书 MAU 611 万** (字节系, 高端团队, 小米/蔚来/理想等)
- **国内三大企业 IM 全部官方开放 AI 接入, Stream 模式 (WebSocket) 免公网 IP, SLA 保障** (高盛 2026 报告: "超过 80% 的 OpenClaw 用户直接在微信或钉钉里下指令")
- **Linclaw (七牛云基于 OpenClaw 二次分发)**: 9 大渠道原生支持 (钉钉/飞书/QQ/微信/Telegram/Discord/Slack/iMessage/Web), 卖的是"零部署 + 国内 IM 渠道"
- **OpenOcta (乘云数字)**: 直接兼容 OpenClaw 协议, 主打"飞书/钉钉/企微 + 私有化 + 信创"

### 刚需情况
- 🔴 **国内 80%+ 企业用户**: 钉钉/飞书/企微是日常入口, **Agent 不接入 = 没人用**
- 🟡 **国际用户**: Slack/Discord/Telegram 集成是 OpenClaw 379k★ 的核心吸引力
- 🟢 **个人开发者**: 微信集成 (非官方, 封号风险) 是灰色需求
- ✅ **MG 替代品**: OpenClaw 已经有, 装上即可 — 但 MG 走的是"本地框架"路线, 不做触达

**MG 缺失程度**: 严重 (国内 B 端无法铺开) / 但**是定位选择问题** (本地框架 ≠ 触达产品)
**MG 补全成本**: 高 (每个渠道 2-4 周 + 鉴权 + WebSocket + Stream 模式 + 权限审批对接, 钉钉/飞书/企微 3 个 B 端做完估 2-3 月)
**建议优先级**: ⭐⭐ (B 端铺开必补) / 但**也可以不做, 定位不同**

---

## C. SDK 开源 (Python + TypeScript 双 SDK) — **0%**

### 实际使用场景
1. **企业集成**: "我想在自家 SaaS 产品里集成 Agent 能力" → 拿 SDK 嵌入, 不需要自己部署整个系统
2. **开发者**: "我想基于它构建自定义应用" → 调 SDK, 不用懂框架内部
3. **学术研究**: "我想跑个 benchmark 测它" → 调 SDK
4. **Vercel AI SDK 是正面案例**: **15.1M 周下载, 24.9k★, 658 贡献者, 100+ 模型** — 靠 SDK 生态起家

### 市场接受度 (硬数据)
- **Vercel AI SDK**: 15.1M weekly downloads (这是任何框架能拿到的最大数据, 验证 SDK 模式价值)
- **Claude Agent SDK** (开源): Anthropic 用 Agent SDK 替代 Client SDK 卖 Agents 平台, 25+ 例子仓库
- **OpenAI Agents SDK**: 25.6k★, 5 个月成主流 Python Agent 框架
- **LangChain/LangGraph**: 28.7k★, 早期靠 SDK 路线吃下 Python AI 集成
- **企业采用**: 摩根士丹利/梅奥诊所/LexisNexis/Elsevier/Stripe/Airbnb 都通过 SDK 集成

### 刚需情况
- 🟡 **MG 本地单机**: SDK 不是必须的 (用户直接用框架即可)
- 🔴 **MG 商业化 (卖给企业)**: SDK 是 90% 集成商的需求 (他们不会 fork 你的代码, 他们要调 API)
- 🟢 **学术/技术圈**: 0 SDK 的话进不了研究圈
- ✅ **MG 替代品**: 无 (本机项目, 不开源)

**MG 缺失程度**: 中 (商业化卡脖子) / 本地使用不卡
**MG 补全成本**: 低 (现有框架 + import 自动生成, 1 周)
**建议优先级**: ⭐⭐⭐ (商业化前必做)

---

## D. MCP 协议 (Model Context Protocol) — **0%** (用 Matrix MCP 代替)

### 实际使用场景
1. **企业接入**: "我要让 Agent 读我们公司的数据库" → 写个 MCP server, 不用碰 Agent 代码
2. **生态扩展**: 用户安装第三方 MCP server (e.g. Playwright MCP, GitHub MCP), Agent 自动获得新能力
3. **标准化**: MCP 是 Anthropic 推动的**事实标准**, Claude Code/Claude Agent SDK 原生支持, 数百个 MCP server 可用

### 市场接受度 (硬数据)
- **MCP 是 Anthropic 2024 年推的协议**, **2025 年成为 Agent 工具集成事实标准**
- **MCP servers GitHub 仓库**: 数百个官方 + 社区 (Playwright/GitHub/Slack/数据库/浏览器/Puppeteer 都有)
- **Claude Code 把 MCP 作为一等公民**, 4 个内置工具 + 无限 MCP 扩展
- **Docker AI Governance 提到 "MCP policy" 统一管理**
- **MCP 2.0 计划中** (Claude Agent SDK 2.0 / LangGraph 1.1 / Spring AI 2.0 都集成)

### 刚需情况
- 🟡 **MG 内部使用**: Matrix MCP 自家协议够用
- 🔴 **MG 商业化**: 不支持 MCP = 用户拿不到 Playwright MCP / GitHub MCP / 浏览器 MCP 等生态资源 = 缺一大块
- 🟢 **MG 本地单机**: 不需要, 12 个 Operator 够用
- ⚠️ **替代品**: Matrix MCP 是 MiniMax 的, **MG 用了 MiniMax 的协议, 反过来被 MiniMax 生态绑架**

**MG 缺失程度**: 中 (生态绑定风险) / 短期不卡
**MG 补全成本**: 中 (MCP client + 工具暴露, 1-2 周)
**建议优先级**: ⭐⭐⭐ (建议支持, 摆脱 MiniMax 协议依赖)

---

## E. 移动端 (iOS/Android App) — **0%**

### 实际使用场景
1. **出差/通勤**: 用户想在手机上让 Agent 远程控制家里电脑
2. **即时响应**: 收到通知想立刻让 Agent 处理 (不是回桌面)
3. **跨设备**: 手机拍照片, 让桌面 Agent 处理 OCR / 抠图 / 翻译
4. **Voice Wake**: OpenClaw 独有场景, macOS/iOS 唤醒词触发

### 市场接受度 (硬数据)
- **Claude iOS App**: 1130 万 DAU 中大部分是 mobile 端 (3 月 Similarweb 数据, 移动 app 下载量 14.9 万/天, 超过 ChatGPT 的 12.4 万/天)
- **OpenClaw iOS/Android node**: 重要差异化, "把手机变成 Agent 节点", 设备配对 + Canvas 同步
- **Claude Code Teleport**: 跨设备同步 session, 重要功能
- **MiniMax Agent**: 0 移动端 (被批评)

### 刚需情况
- 🟢 **MG 本地单机**: 不是刚需 (用户就在电脑前)
- 🟡 **MG 个人使用**: Voice Wake + 远程控制 锦上添花
- 🔴 **MG 商业化**: 移动端是用户活跃度的关键 (C 端产品没移动端 = 用户只用 PC 端 = 黏性低)
- ✅ **MG 替代品**: 无, 移动端必须从零做

**MG 缺失程度**: 中 (C 端卡脖子) / 本地单机不卡
**MG 补全成本**: 高 (iOS/Android 客户端 + 后端同步 + 配对协议, 估 2-3 月)
**建议优先级**: ⭐⭐ (B 端不需要, C 端需要)

---

## F. 远程控制 (手机扫码接管) — **0%**

### 实际使用场景
1. **出门在外**: 让 Agent 在家里电脑后台跑, 手机扫码监控 / 接管
2. **任务分派**: 出门前给 Agent 派活, 路上看进度
3. **Claude Code /Dispatch**: "在家让 Claude 跑, 路上用手机看, 回家继续"

### 市场接受度 (硬数据)
- **Claude Code Remote Control (2026-02 推出)**: Anthropic 重点宣传功能
- **OpenClaw node 模式**: 核心差异化之一
- **实际使用率**: 没有公开数据, 但 Anthropic 把 Remote Control 放到 Claude Code 主页头版 = 重视

### 刚需情况
- 🟡 **MG**: 锦上添花, 不影响主要使用
- 🟢 **MG 商业化**: 中等需求

**MG 缺失程度**: 低
**MG 补全成本**: 高 (需要 Web 服务 + 移动端, 1-2 月)
**建议优先级**: ⭐ (非核心)

---

## G. Voice Wake + Voice Mode — **0%** (有 TTS workflow)

### 实际使用场景
1. **Voice Wake**: "Hey, Claude" 唤醒 (macOS/iOS) 触发 Agent
2. **Voice Mode**: 直接语音对话, 转录到 Agent, 输出 TTS
3. **会议旁听**: OpenClaw 加入 Google Meet, 旁听 + 总结

### 市场接受度 (硬数据)
- **OpenClaw Voice Wake + Talk Mode**: 独有功能, 集成 ElevenLabs + 系统 TTS
- **Claude Code Voice Mode**: macOS/Win 转录免费, 已上线
- **MiniMax Agent**: 0 voice
- **市场**: Voice 交互是 AI Agent 下一个大方向, 但目前**不刚需** (大部分人用键盘)

### 刚需情况
- 🟢 **MG**: 非刚需
- 🟡 **Voice Mode**: 中等 (有总比没有好)
- 🟢 **Voice Wake**: 锦上添花

**MG 缺失程度**: 低
**MG 补全成本**: 中 (Whisper 集成 + TTS 已部分有, Wake 词需 Porcupine 或 Snowboy)
**建议优先级**: ⭐ (非核心)

---

## H. Live Canvas (A2UI 动态可视化) — **0%** (有 MapRenderer)

### 实际使用场景
1. **Agent 展示**: "帮我设计 UI" → Canvas 上画, 用户实时调整
2. **数据可视化**: Agent 跑出数据, Canvas 动态图表展示
3. **多模态交互**: 用户在 Canvas 上拖动 / 改值, Agent 重新计算

### 市场接受度 (硬数据)
- **OpenClaw Live Canvas (A2UI)**: 独有功能, 主页宣传
- **MG MapRenderer**: 只能输出静态 HTML, 不能实时交互
- **市场**: 概念热, 实际杀手级应用还没出来

### 刚需情况
- 🟢 **MG**: 非刚需
- 🟡 **可视化场景**: 中等 (财务/设计/数据探索有用)

**MG 缺失程度**: 低
**MG 补全成本**: 高 (A2UI 协议 + WebSocket 双向通信 + 渲染层, 估 1-2 月)
**建议优先级**: ⭐ (非核心, 远期)

---

## I. Pairing 配对 + allowFrom 白名单 — **0%**

### 实际使用场景
1. **公共 IM 频道**: 陌生用户发消息, Agent 要先验证才能响应 (防 spam / 防 prompt injection)
2. **企业群**: 只有授权员工能触发 Agent
3. **OpenClaw 默认行为**: Telegram/WhatsApp/Signal/iMessage/Teams/Discord/Google Chat/Slack 全部默认 dmPolicy="pairing"

### 市场接受度 (硬数据)
- **OpenClaw 标配**: 25+ 渠道全部默认 pairing + allowlist
- **Claude Code**: 0 (编程场景不需要)
- **MiniMax Agent**: 0
- **企业 IM 集成 (钉钉/飞书/企微)**: 都有"应用可见范围"权限, 类似概念
- **Meta 4 月禁用 OpenClaw 内部使用**: 4 天 9 个 CVE, 暴露的是 IM 渠道风险 — **有 pairing 不能防 CVE, 但能防未授权访问**

### 刚需情况
- 🔴 **MG 接入 IM 渠道后**: 必加 (否则陌生消息会触发 Agent)
- 🟢 **MG 本地单机**: 不需要
- 🟡 **MG CLI/GUI 单用户**: 不需要

**MG 缺失程度**: 低 (但接 IM 时必加)
**MG 补全成本**: 低 (1 周, 已有 Operator 框架基础)
**建议优先级**: ⭐⭐ (接 IM 时一起做)

---

## J. 撤销机制 (Undo) — **0%**

### 实际使用场景
1. **误操作**: "Claude, 帮我整理这个文件夹" → 整理错了 → 用户想撤销
2. **沙箱环境**: Agent 在隔离环境跑, 跑错直接销毁
3. **Worktree**: Claude Code 用 git worktree 隔离任务, 出问题直接 reset

### 市场接受度 (硬数据)
- **Anthropic 自己承认**: Claude Code 缺撤销机制是用户反馈的主要诉求之一, "计划内置撤销功能, 允许用户在文件被删除时检索"
- **OpenClaw**: worktree 回滚是部分支持
- **MiniMax Agent**: 0 (用户反馈 "AI 整理文件夹前要请求授权")
- **Gartner 2026 趋势**: "撤销机制 = 防止人为错误 + 防止 prompt injection 攻击"

### 刚需情况
- 🟡 **MG**: 中 (用户本地信任, 但写错文件/重命名错还是会想要 undo)
- 🟡 **MG 商业化**: 高 (Anthropic 都说要补, 是真需求)

**MG 缺失程度**: 中
**MG 补全成本**: 低 (File Operator 加 snapshot / git stash 即可, 1-2 周)
**建议优先级**: ⭐⭐⭐ (补起来简单, 用户感知强)

---

## K. Routines / 持久化执行 (Anthropic 托管) — **部分** (有 TaskManager JSONL)

### 实际使用场景
1. **定时任务**: "每天早上 9 点拉取行业资讯, 发到飞书群"
2. **离线跑**: 用户关电脑, Agent 在云端继续跑
3. **事件触发**: "GitHub 收到 issue → Agent 自动分析 → 提 PR"

### 市场接受度 (硬数据)
- **Claude Code Routines**: Anthropic 托管, 离线也跑, 关键功能
- **OpenClaw Cron + Webhooks + Gmail Pub/Sub**: 完整方案
- **MiniMax Agent**: 0 (用户反馈 "没有定时任务")
- **企业 IM AI 助理市场**: 钉钉/飞书都有定时推送 (Linclaw 内置 Cron)
- **市场刚需**: 中等 (开发者和企业用得多, 个人偶尔)

### 刚需情况
- 🟡 **MG TaskManager**: 有但仅线程池 + JSONL, 没有 cron
- 🟡 **MG 商业化**: 中 (企业要定时巡检/推送)

**MG 缺失程度**: 中 (TaskManager 有但无 cron)
**MG 补全成本**: 低 (加 APScheduler / croniter, 1 周)
**建议优先级**: ⭐⭐ (中等需求, 补起来简单)

---

## L. Routines/Cron 持久化执行 — **0%**

(同上, 独立行, 关键)

### 刚需情况
- 🟡 中等 (OpenClaw 4 天 9 个 CVE 反而是 IM 渠道用得多, cron 是企业刚需)

---

## M. Web 端 (claude.ai/code 形态) — **0%**

### 实际使用场景
1. **跨设备**: 在浏览器打开就用, 不用装
2. **移动端 fallback**: 没法装 App 时, 浏览器兜底
3. **协作**: 团队成员都能打开

### 市场接受度 (硬数据)
- **Claude Code Web (claude.ai/code)**: 5 表面之一
- **OpenClaw WebChat**: 标配
- **MiniMax Agent Web**: 主入口 (agent.minimaxi.com)
- **MG**: 0 (必须用本地 GUI)

### 刚需情况
- 🟢 **MG 本地单机**: 不需要
- 🟡 **MG 商业化**: 中 (用户用浏览器就能跑 = 触达广)

**MG 缺失程度**: 中
**MG 补全成本**: 高 (FastAPI + WebSocket + 浏览器 SPA, 估 1-2 月)
**建议优先级**: ⭐⭐ (商业化前做)

---

## N. 多 LLM Provider 切换 (20+) — **0%** (用 Matrix MCP 或 mock)

### 实际使用场景
1. **企业合规**: 客户要求用国内模型 (通义/智谱/MiniMax), 国外模型不让用
2. **成本优化**: 简单任务用 Haiku, 复杂任务用 Opus, 每月省 50% 成本
3. **故障转移**: Claude 挂了, 自动切换到 GPT-5
4. **A/B 测试**: 同一任务用不同模型, 对比效果

### 市场接受度 (硬数据)
- **OpenClaw 20+ Provider**: Anthropic / OpenAI / Gemini / DeepSeek / Ollama / Qwen / 智谱 / Kimi 等
- **MiniMax**: 绑定自家 M2.5/M-01 + 第三方
- **Claude Code**: 绑定 Claude (不支持切换)
- **Vercel AI SDK**: 100+ 模型, 15.1M 周下载 — 证明多 Provider 是真需求
- **市场**: IDC 报告 "2026 年 70% 组织用复合 AI", 多模型是趋势

### 刚需情况
- 🟡 **MG 本地单机**: 中 (用 mock 够, 接 1-2 个 LLM API 就够)
- 🔴 **MG 商业化**: 严重 (国内客户不让用 Claude API, 必须能切国内模型)
- 🟢 **MG 学术**: 不需要

**MG 缺失程度**: 严重 (商业化卡脖子) / 本地不卡
**MG 补全成本**: 低 (LiteLLM 集成即可, 1-2 周)
**建议优先级**: ⭐⭐⭐⭐ (商业化前必做)

---

## O. 原生 WebSearch / Git 原生 Operator — **0%** (靠 workflow 间接)

### 实际使用场景
1. **WebSearch**: Agent 自动搜最新信息 (Claude Code WebSearch 工具)
2. **Git**: commit / PR / branch 自动化 (Claude Code 内置)
3. **高频使用**: 每天 50% 的任务需要

### 市场接受度 (硬数据)
- **Claude Code WebSearch**: 每天高频用
- **OpenClaw**: 通过 Bash 间接 (无原生)
- **MiniMax Agent**: 内置 Web 搜索
- **MG**: 0 原生, 靠 workflow 间接 — 但**有 Bash Operator, 等同于间接支持**

### 刚需情况
- 🟡 **MG**: 中 (有 Bash 已经覆盖 80%, 真正缺的是 WebSearch tool)
- 🟡 **WebSearch**: 高频

**MG 缺失程度**: 低 (Bash 已覆盖)
**MG 补全成本**: 低 (加 WebSearch tool, 1 周)
**建议优先级**: ⭐ (低优)

---

## P. SDK Python + TypeScript 双语言 — **0%** (Python-only)

### 实际使用场景
1. **TS 生态**: 前端/Node.js 项目想集成
2. **Python 生态**: 后端/数据科学

### 市场接受度 (硬数据)
- **Vercel AI SDK**: TS-first, 15.1M 周下载
- **Claude Agent SDK**: Python + TS 双 SDK 开源
- **OpenAI Agents SDK**: Python-first
- **LangChain/LangGraph**: Python-first, 28.7k★

### 刚需情况
- 🟢 **MG**: 锦上添花

**MG 缺失程度**: 低
**MG 补全成本**: 中 (TS 包装 + 类型定义, 2 周)
**建议优先级**: ⭐ (非核心)

---

## Q. Plan Mode (只读分析) — **0%**

### 实际使用场景
1. **复杂任务**: 先分析再执行, 避免错方向
2. **代码审查**: 只读不改
3. **Claude Code 三模式**: Normal / Plan / Auto-Accept 是核心

### 市场接受度 (硬数据)
- **Claude Code Plan Mode**: 核心
- **OpenClaw**: 0
- **MiniMax Agent**: 0
- **MG**: 0

### 刚需情况
- 🟡 **MG**: 中 (LLM 自主编排有风险, Plan Mode 是安全网)

**MG 缺失程度**: 低
**MG 补全成本**: 低 (1-2 周)
**建议优先级**: ⭐⭐ (建议补, 用户感知强)

---

## R. Hooks 系统 (PreToolUse/PostToolUse) — **0%** (GUI 内部有)

### 实际使用场景
1. **自动格式化**: "Edit 文件后自动跑 black"
2. **审计**: "每次 Bash 后记录到日志"
3. **安全检查**: "Bash 危险命令前先 warning"

### 市场接受度 (硬数据)
- **Claude Code Hooks**: 7 种事件钩子, 核心
- **OpenClaw**: 类似的 Hook 机制
- **MG**: GUI 内部用, 框架级无

### 刚需情况
- 🟡 **MG**: 中

**MG 缺失程度**: 低
**MG 补全成本**: 低 (1-2 周)
**建议优先级**: ⭐⭐ (建议补)

---

## 总评: MG 缺什么 — 按市场刚需排

### 🔴 第一档 (商业化卡脖子, 必补)
1. **N. 多 LLM Provider** (LiteLLM, 1-2 周, **国内企业刚需**)
2. **B. IM 渠道集成** (钉钉/飞书/企微, 2-3 月, **国内 80% 企业刚需**)
3. **C. SDK 开源** (1 周, 集成商刚需)
4. **D. MCP 协议** (1-2 周, 生态绑定风险, **摆脱 MiniMax 协议依赖**)
5. **A. Docker 沙盒** (1-2 周, **金融/政务/军工入场券**)

### 🟡 第二档 (企业级体验, 建议补)
6. **J. 撤销机制** (1-2 周, Anthropic 自己说要补)
7. **I. Pairing 配对** (1 周, 接 IM 时一起做)
8. **K. Cron 定时** (1 周, 企业刚需)
9. **Q. Plan Mode** (1-2 周, 用户感知强)
10. **R. Hooks 系统** (1-2 周, 用户感知强)
11. **M. Web 端** (1-2 月, 商业化前做)

### 🟢 第三档 (锦上添花, 远期)
12. **E. 移动端** (2-3 月, C 端需要)
13. **F. 远程控制** (1-2 月, 非核心)
14. **G. Voice Wake** (1-2 周, 非核心)
15. **H. Live Canvas** (1-2 月, 远期)
16. **O. WebSearch 原生** (1 周, 低优)
17. **P. TS SDK** (2 周, 非核心)

### 总评判断
- **MG 第一档 5 项 + 第二档 6 项 = 11 项, 估 5-7 月工作量, 1-2 个工程师**
- **第一档补完 = MG 可商业化 (卖给企业, 触达钉钉飞书用户, 摆脱 MiniMax 协议, 切国内模型, 沙盒合规)**
- **不补 = MG 永远单机本地, 何总自用, 不能铺开**

---

**附: 数据采集源 (真实)**
- IDC 2026 AI 安全市场 $348 亿 → $606 亿 (CAGR 21.9%)
- IDC 活跃 Agent 2860 万 (2025) → 22.16 亿 (2030)
- IDC 2026: 70% 组织用复合 AI; 78% 企业启动 Agent 试点, 14% 成功
- Gartner 2026: 代理型 AI 普及带来新攻击面, 传统边界防御失效
- Docker Fortune 100 91% / 月 pull 20 亿+ / $87.6 亿市场 (2025)
- Vercel AI SDK 15.1M 周下载 / 24.9k★
- 钉钉 7 亿用户 / 2500 万企业 / 12 万付费 / AI 助理 200+ 上架
- 企微 1000 万+ 企业 / 1.8 亿用户 / 连微信 5 亿
- 飞书 611 万 MAU (字节系, 高端)
- 国内三大企业 IM Docker 部署 67.8%
- Claude Code 4% GitHub commits / 134,646 日提交 / 1130 万 DAU / $25 亿 ARR
- 2026 年 OpenClaw 379k★ / 4 月国内下载峰值-50%
- 高盛 2026 报告: 80% 用户直接在微信/钉钉下指令
