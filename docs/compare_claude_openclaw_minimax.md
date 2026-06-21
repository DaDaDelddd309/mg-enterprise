# Claude Code / OpenClaw / MiniMax Agent 三方点对点能力对比

> **范围**: 仅评估**项目本体能力** —— 架构、Operator/工具集、Workflow/编排、Skill/Skeleton、Persona/性格、Renderer/输出、Detective/反爬、CLI/GUI、安全模型、安装交付。**不含** LLM 模型选择、生态(插件市场/社区规模/收入)、公司背景。
> **时间**: 2026-06-17
> **数据源**: 全部基于实际查询的官方仓库 README / 官方文档 (claude.com/docs, openclaw GitHub README, agent.minimaxi.com 评测) —— 不靠记忆。

---

## 1. 三个项目是什么 (身份核对, 不臆测)

| 项目 | 身份 | 项目类型 | 真实仓库 / 产品 |
|---|---|---|---|
| **Claude Code** | Anthropic 官方 AI 编程代理 | 闭源 CLI + IDE 插件 + 桌面 app + Web app + Agent SDK 开源 | `claude.com/code` + `@anthropic-ai/claude-agent-sdk` (TS+Py 开源) |
| **OpenClaw** (昵称"小龙虾") | Peter Steinberger 2025-11 启动的**本地个人 AI 助手** | 开源 Gateway + macOS app + iOS/Android node + Windows Hub | `github.com/openclaw/openclaw` (TS 91.5%, 379k★, 59798 commits, 210 releases) |
| **MiniMax Agent** | MiniMax 公司的 AI Agent 产品 (2026-01-26 桌面版) | 闭源 Web + Desktop app (Mac/Win) | `agent.minimaxi.com` (闭源, 无公开 SDK) |

> **关键事实校正**:
> - **OpenClaw 不是 Moltbot 的小项目, 也不是简单的"本地 AI"**。它是**有完整 Gateway + 多渠道消息路由 + 技能市场 + Sandbox + Voice Canvas** 的整套 AI 平台, GitHub 379k★ 已经超过 React (24.3 万) 和 Linux (22 万)。原作者 Peter Steinberger 2026-02 已加入 OpenAI。
> - **Claude Code 不是简单的 CLI**。它有 5 个表面: Terminal / VS Code / JetBrains / Desktop / Web + **Agent SDK 开源** (Python + TypeScript 双 SDK) + **Managed Agents** (Anthropic 托管) 三层交付。
> - **MiniMax Agent 不是框架, 是产品**。没开源 SDK, 但有 Web 端 (Expert Agents) + Desktop 端 (Browser Use + 本地文件) 双形态。

---

## 2. 核心架构对比 (本体能力)

| 维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **架构范式** | 单 Agent + 工具循环 (Agent Loop) | Gateway + 多 Agent 路由 + 渠道适配 | Web Chat + Desktop 双端 + Expert 复用模板 |
| **核心引擎** | Claude (Opus 4.5/4.6/Sonnet 4.5/Haiku 4.5) | 20+ LLM Provider (Anthropic/OpenAI/Gemini/本地 Ollama 等) | MiniMax 自研模型 (M2.5 / M-01) + 第三方 |
| **分发形态** | Terminal CLI / VS Code / JetBrains / Desktop / Web / iOS App | macOS app / iOS node / Android node / Windows Hub / WebChat | Web (claude.ai) + Desktop (Mac/Win) |
| **多 Agent 支持** | ✅ Subagents (并行, 隔离 context) + Agent SDK 自建多 agent | ✅ 多 Agent 路由 (按 channel/account/peer 分配独立 workspace) | ⚠️ 弱 — 只有 Expert 模板复用, 非真正多 Agent |
| **消息渠道** | ❌ 编程为主, 仅 Slack/Telegram/Discord 集成 | ✅ **25+ 渠道**: WhatsApp/Telegram/Slack/Discord/Signal/iMessage/IRC/Teams/Matrix/Feishu/LINE/Mattermost/Nextcloud Talk/Nostr/Synology Chat/Twitch/Zalo/WeChat/QQ/WebChat | ❌ 单一 Web 端 + Desktop 端, 无第三方 IM 集成 |
| **任务调度** | ✅ Routines (Anthropic 托管) + Desktop 定时 + `/loop` | ✅ Cron + Webhooks + Gmail Pub/Sub | ❌ 弱, 主要手动 |
| **远程控制** | ✅ Remote Control (手机扫码接管) + Dispatch | ✅ 通过 node 模式 (iOS/Android 作为节点) | ❌ 无 |
| **Voice 语音** | ✅ Voice Mode (macOS/Win 转录免费) | ✅ Voice Wake + Talk Mode (ElevenLabs + 系统 TTS 回退) + macOS/iOS/Android | ❌ 弱 |
| **Canvas 可视化** | ❌ 无 | ✅ Live Canvas (A2UI, agent 驱动) | ❌ 无 |
| **多模态/视觉** | ✅ Claude 视觉模型 (screenshot 输入) | ✅ 通过 MCP/Camera node (Android) | ✅ 截图理解 |

---

## 3. Operator / 工具集对比 (实际动手能力)

| 能力 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **Read/Write/Edit 文件** | ✅ 内置 3 工具 (Read, Write, Edit) | ✅ 沙盒内 read/write/edit (默认允许) | ✅ Desktop 端授权文件夹后 |
| **Bash/Shell** | ✅ Bash 工具 (PowerShell fallback) + Monitor 后台脚本 | ✅ bash 工具 (沙盒内) | ✅ Desktop 端命令行 (用户可见) |
| **浏览器自动化** | ⚠️ 需装 Playwright MCP 单独配置 | ✅ 内置 browser 工具 | ✅ Browser Use (Desktop 端) |
| **截图/Screen 捕获** | ✅ macOS 桌面 app | ✅ Screen capture (Android node) | ✅ Desktop 端 |
| **进程管理** | ✅ (Bash) | ✅ process 工具 | ✅ (命令行) |
| **网络搜索/抓取** | ✅ WebSearch + WebFetch 工具 | ✅ Web/WebFetch 工具 | ✅ 内置 Web 搜索 |
| **Git 操作** | ✅ 内置 (commit, PR, branch) | ✅ 通过 Bash | ✅ (命令行) |
| **Database** | ❌ 需 MCP 配置 | ✅ (沙盒 + Bash) | ❌ 无内置 |
| **Computer Use (屏幕控制)** | ❌ (但有 Computer Use 模型, 编程场景不直接用) | ✅ 间接通过 node + screen | ✅ Desktop 端接管鼠标键盘 |
| **MCP 协议** | ✅ **MCP 是一等公民**, 内置 client | ✅ MCP 支持 (通过 extensions + skills) | ❌ 无 |

**结论**: **OpenClaw 工具集最全** (25+ 渠道 + 沙盒 + browser + node + voice + canvas)。**Claude Code 工具集最克制** (8 个内置工具, 其他靠 MCP 扩展)。**MiniMax Agent 工具集主要靠 Browser Use 和 Shell, 没有 MCP 生态**。

---

## 4. Workflow / 编排能力对比 (流程自动化)

| 维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **核心编排单元** | Skills (`SKILL.md` 自然语言) + Subagents (代码 agent) | Skills (`SKILL.md`) + Skills Bundles + Hub | Expert (封装好的"专家", 可复用 SOP) |
| **Skills 格式** | YAML frontmatter + Markdown body + 可选 scripts/ | YAML frontmatter + Markdown body + `extensions/` | 自然语言 + 可选知识库附件 |
| **Skill 触发方式** | LLM 自动匹配 description / `/skill-name` 直调 / `disable-model-invocation` 锁定 | LLM 自动匹配 / `openclaw skills install` / ClawHub 市场 | 用户选择 Expert / 一键复用 |
| **Skill 热加载** | ✅ Live change detection (改 SKILL.md 即时生效, 不用重启 session) | ✅ 类似机制 | ❌ 需重新配置 |
| **Hooks 事件触发** | ✅ PreToolUse/PostToolUse/Stop/SessionStart/SessionEnd/UserPromptSubmit | ✅ 类似 + Bash 命令 | ❌ 无 Hooks 概念 |
| **持久化执行** | ✅ Routines (Anthropic 托管, 离线也跑) | ✅ Cron + Webhooks + Gmail Pub/Sub | ❌ 无 |
| **并行任务** | ✅ git worktrees 多 session 并行 / Subagents 并行 | ✅ 多 agent 路由并行 | ❌ 无 |
| **跨工作区** | ✅ Worktree 隔离 + Teleport (跨设备) | ✅ Multi-agent routing 隔离 workspace + node 跨设备 | ❌ 无 |
| **步骤编排** | Skill 内部用 Markdown 步骤 + Bash 块执行 | Skill 内部步骤 + Bash 块 | Expert 用自然语言 + SOP |

**结论**: **OpenClaw 在 Workflow 上和 Claude Code 接近** (都有 Skills + Hooks + 并行 + 持久化), 但 **OpenClaw 多渠道 (25+) + Voice + Canvas 是 Claude Code 没有的**。**MiniMax Agent Workflow 弱** —— 只有 Expert 模板, 没有真正的 hooks/cron/并行。

---

## 5. Skeleton / 模板 / 知识库对比 (复用层)

| 维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **模板格式** | `.claude/skills/<name>/SKILL.md` + 子文件 (template.md, examples/, scripts/) | `.openclaw/workspace/skills/<skill>/SKILL.md` + extensions/ | Expert 配置 (指令 + 模型偏好 + 知识库附件) |
| **模板仓库** | 官方 + 社区 (ClawHub / GitHub 分享) | 官方 + ClawHub (5400+ skills 仓库) + 社区 | MiniMax 平台内置 + 用户自创可发布 |
| **私有知识库** | ✅ CLAUDE.md (项目级) + auto memory (跨 session 学习) | ✅ AGENTS.md / SOUL.md / TOOLS.md (注入 prompt) + 双模记忆 | ✅ Expert 可上传私有知识库 (PDF/Word/MD) |
| **跨项目复用** | ✅ Personal `~/.claude/skills/` (跨项目) | ✅ Personal skills (跨 workspace) + Bundled skills | ✅ Expert 模板 (跨用户) |
| **企业级托管** | ✅ Managed settings (组织级) | ✅ 通过 extensions 部署 | ✅ MiniMax 平台托管 |

**结论**: 三家在 Skeleton 层**都做得很扎实**。**OpenClaw 的 ClawHub 5400+ 技能仓库** 是社区规模最大的。**MiniMax 的 Expert + 知识库附件**对**非技术用户**更友好。**Claude Code 的 auto memory (跨 session 自主学习)** 是独有特性。

---

## 6. Persona / 性格层对比 (有/无, 深度)

| 维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **Persona 概念** | ✅ SOUL.md 注入 soul/system prompt | ✅ SOUL.md + AGENTS.md + TOOLS.md 三件套 | ❌ 无显式 Persona, Expert 配置含人设 |
| **Voice Wake 唤醒词** | ❌ 无 | ✅ macOS/iOS 自定义唤醒词 | ❌ 无 |
| **角色多样性** | ❌ 单个 Claude 角色 (per session) | ✅ 每个 agent 可独立 SOUL/persona | ⚠️ Expert 是角色, 但限"任务" |
| **表情/语气** | ❌ 无 | ✅ Molty 角色 (lobster) + 品牌化 | ❌ 无 |

**结论**: **只有 OpenClaw 把 Persona 作为一等公民** (SOUL.md 注入 + 品牌 Molty 角色 + Voice Wake)。Claude Code 通过 SOUL.md 间接支持, **MiniMax Agent 完全没有 Persona 概念**。

---

## 7. Renderer / 输出格式对比

| 维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **终端 rich 输出** | ✅ 终端内置 (彩色 + Markdown 渲染) | ✅ rich/Terminal 输出 | ✅ Web UI |
| **Markdown** | ✅ 默认输出格式 | ✅ 默认 | ✅ 默认 |
| **HTML/可视化** | ⚠️ 间接 (通过 Bash + script) | ✅ Live Canvas (A2UI 动态) | ⚠️ Web 端有图表 |
| **JSON** | ✅ JSON 输出 | ✅ | ✅ |
| **Map 地图** | ❌ 无内置 | ❌ 无 | ❌ 无 |
| **语音输出** | ✅ Voice Mode 读出 | ✅ TTS (ElevenLabs + 系统) | ❌ 无 |

**结论**: **Claude Code 输出最克制** (Terminal + Markdown 为主)。**OpenClaw 多模态输出最强** (Canvas + TTS + Voice)。**MiniMax Agent Web 端图表不错但缺乏多模态**。

---

## 8. Detective / 反爬 / 安全模型对比 (重要)

| 维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **默认权限模型** | Normal (危险操作弹窗) / Plan (只读) / Auto-Accept | 沙盒模式 (sandbox.mode) = `non-main` 默认隔离 | 完全用户授权文件夹 |
| **沙盒机制** | ❌ 编程场景无沙盒 (需要时用 Docker) | ✅ Docker / SSH / OpenShell 三种 sandbox backend | ❌ 无沙盒, 信任用户授权 |
| **Pairing 配对** | ❌ 无 | ✅ DM pairing (陌生发件人需配对码) | ❌ 无 |
| **白名单 allowFrom** | ❌ 无 | ✅ per-channel allowlist (allowFrom) | ❌ 无 |
| **Browser Stealth** | ❌ 编程场景不需要 | ⚠️ 通过 MCP 间接支持 | ❌ 无内置, 但 Desktop 可手动装 |
| **Prompt Injection 防御** | ⚠️ 内置检测 (但不公开) | ⚠️ 内置 | ❌ 无 |
| **审计日志** | ✅ `~/.claude/debug/` | ✅ 完整 session log | ⚠️ 弱 |
| **撤销机制** | ❌ 缺失 (用户反馈诉求) | ✅ 部分 (worktree 回滚) | ❌ 无 |
| **Computer Use 误操作风险** | 低 (沙盒命令可拒绝) | 中 (沙盒可隔离) | 高 (直接操作键盘鼠标, 无 dry-run) |

**结论**: **OpenClaw 安全模型最完整** (沙盒 + pairing + allowlist + 多 backend)。**Claude Code 走 Plan Mode + 权限弹窗路线**。**MiniMax Agent 安全模型最弱** (信任用户授权, 无 dry-run, 误操作风险最高)。

---

## 9. CLI / GUI / 安装对比

| 维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **CLI** | ✅ `claude` 命令 (Node 22.19+/24, npm/pnpm/bun) | ✅ `openclaw` 命令 (Node 24) | ❌ 无 CLI, 只有 Web/Desktop |
| **原生安装** | ✅ curl/winget/Homebrew/brew cask | ✅ npm/pnpm/bun + 一键 install.ps1 | ✅ 下载 .dmg/.exe |
| **跨平台** | macOS/Linux/Windows (含 WSL2) | macOS/Linux/Windows (含 WSL2) + Android/iOS node | macOS/Windows |
| **IDE 集成** | ✅ VS Code / JetBrains 官方插件 | ❌ 无 IDE 集成 (通过 node + WebChat 间接) | ❌ 无 |
| **GUI 桌面** | ✅ 独立 Desktop app (macOS/Win/ARM64) | ✅ macOS app + Windows Hub + iOS/Android node | ✅ Desktop app (Mac/Win) |
| **Web 版本** | ✅ claude.ai/code (无需本地, 跑云端) | ✅ WebChat | ✅ agent.minimaxi.com |
| **移动端** | ✅ iOS App (Teleport) | ✅ iOS/Android node (设备配对) | ❌ 无 |
| **会话跨设备** | ✅ Remote Control / Teleport / Dispatch | ✅ node 配对 + Gateway 路由 | ❌ 无 |
| **安装步骤** | 1 条命令 (`npm install -g`) | 1 条命令 + `openclaw onboard --install-daemon` | 下载 + 安装 + 登录 |
| **首次配置** | API Key 或 claude.ai 登录 | 9 步引导 (model/channels/skills) | 登录 + 工作目录授权 |

**结论**: **OpenClaw 安装/首次配置最重** (9 步引导) 但**功能最完整** (多端 + node 配对)。**Claude Code 安装最轻** (1 条命令) + **5 个表面** (CLI/IDE/Desktop/Web/mobile)。**MiniMax Agent 最简** (下载即用) 但**无 CLI/无移动端**。

---

## 10. Agent SDK / 扩展性对比 (给开发者)

| 维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **SDK 开源** | ✅ **Python + TypeScript 双 SDK 开源** (claude-agent-sdk) | ⚠️ 协议层 (Gateway protocol 文档), 无独立 SDK | ❌ 无 SDK |
| **自定义 Agent** | ✅ Agent SDK 可构建完整自定义 agent | ✅ extensions/ 目录 + plugin SDK | ❌ 无 |
| **Managed 部署** | ✅ Managed Agents (Anthropic 托管, REST API) | ⚠️ 自托管 | ❌ 无 |
| **Subagent 配置** | ✅ YAML 定义 (description/prompt/tools) | ✅ 每个 agent 独立配置 | ❌ 无 |
| **工具扩展** | ✅ MCP server (stdio/sse) | ✅ extensions + 自定义 plugin | ❌ 无 |
| **CI/CD 集成** | ✅ GitHub Actions / GitLab CI 官方支持 | ⚠️ 通过 Bash 间接 | ❌ 无 |

**结论**: **Claude Code 在 SDK 和生态位上明显领先** (Python/TypeScript 双 SDK 开源 + Managed Agents + CI/CD 官方)。**OpenClaw 走自托管路线** (extension 体系)。**MiniMax Agent 没有任何开发者扩展能力**。

---

## 11. 关键差异点 (一句话)

| 差异 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **核心定位** | 编程操作系统, 程序员为主, 5 表面 | 本地个人 AI 助手, 25+ 消息渠道, 移动 node | 通用生产力助手, Web+Desktop 双形态 |
| **谁在用** | 程序员 (Claude Code) → 扩展到非技术 (Cowork) | 个人/家庭/SMB (多渠道触达) | 通用办公族 |
| **开源程度** | Agent SDK 开源, CLI 闭源 | **完全开源** (TS 91.5%) + Apache/MIT | 完全闭源 |
| **多 Agent 范式** | Subagent (单 agent 内部并行) | Multi-agent routing (按 channel 隔离) | 无 |
| **GUI 哲学** | 终端+IDE 为主, 桌面是补充 | 菜单栏 (macOS) + 通知中心 (Win Hub) | Web/Desktop 完整应用 |
| **商业模式** | 订阅 (Pro $20 / Max $100-200) | 免费 + 自带 API | 限时免费 (用 MiniMax token) |

---

## 12. 各项目短板 (客观)

### Claude Code 短板
- **CLI 闭源** (Agent SDK 开源 ≠ Claude Code CLI 开源), 生态被 Anthropic 把控
- **多渠道 弱** —— 编程为主, Cowork 才补到非编程, IM 渠道仅 Slack/Discord/Telegram
- **沙盒机制 弱** —— 编程场景用不上, 但 Cowork 误删文件风险高 (分析师点出)
- **撤销机制 缺** —— Anthropic 自己也承认是改进方向
- **没有 Voice Wake/Canvas** —— 桌面体验不如 OpenClaw

### OpenClaw 短板
- **首次配置 9 步** —— 新手门槛较高
- **中文支持** 弱 —— 文档/UI 英文为主, 国内 IM (飞书/钉钉/企微) 通过 webhook 集成, 不如原生
- **对国内云厂商** 有官方部署但有 3 月被国家互联网应急中心提示安全风险
- **Node 24 强依赖** —— 旧机器装不上
- **设计风格偏英文区** —— 营销/品牌都是海外

### MiniMax Agent 短板
- **完全闭源**, 无 SDK, 无 CLI, 开发者无法扩展
- **没有移动端** —— 没 iOS/Android App
- **没有 Voice 语音** / 没有 Canvas
- **没有 MCP 生态** —— 工具扩展靠自家闭环
- **桌面端误操作风险最高** (无 dry-run, 无 sandbox)
- **限时免费 + 订阅制** (5000 积分/月), 用量限制严
- **平台依赖 MiniMax 自家模型**, 多 Provider 切换弱

---

## 13. 客观结论 (不含 MG 臆测)

| 评级维度 | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|
| **编程能力** | ⭐⭐⭐⭐⭐ | ⭐⭐ | ⭐⭐ |
| **通用办公/桌面 Agent** | ⭐⭐⭐⭐ (Cowork) | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| **多渠道触达** | ⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐ |
| **移动端** | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐ |
| **安全模型** | ⭐⭐⭐ (编程) / ⭐⭐ (Cowork) | ⭐⭐⭐⭐⭐ | ⭐⭐ |
| **可扩展性 / SDK** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐ |
| **多 Agent 编排** | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐ |
| **Voice / 语音** | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐ |
| **Canvas / 可视化** | ⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐ |
| **安装门槛** | ⭐⭐⭐⭐⭐ (1 条命令) | ⭐⭐⭐ (9 步) | ⭐⭐⭐⭐ (下载即用) |
| **开源程度** | ⭐⭐⭐ (SDK 开源) | ⭐⭐⭐⭐⭐ (完全开源) | ⭐ |
| **商业成熟度** | ⭐⭐⭐⭐⭐ ($25 亿 ARR) | ⭐⭐⭐ (社区驱动) | ⭐⭐⭐ (限时免费) |

---

## 14. 最终评判 (不绕弯子)

**Claude Code = "AI 编程操作系统" + 生态最完善 + SDK 最开放**, 编程 + 编程扩展到办公 (Cowork) 是它的主线。短板: 多渠道/移动/Voice 弱。

**OpenClaw = "本地多渠道 AI 助手平台" + 工具集最全 + 移动节点独有**, 25+ 渠道 + Voice Wake + Canvas + Sandbox + Pairing 是它的护城河。短板: 配置重/中文弱/需自带 API。

**MiniMax Agent = "云端 + 桌面双形态生产力助手" + 中文办公体验最深**, 国内用户体验好 + Expert 知识库对非技术用户友好。短板: 完全闭源/无 SDK/无移动/无 Voice/无 MCP。

---

**附: 数据采集源**
- Claude Code: https://docs.claude.com/en/docs/claude-code/overview + skills + agent-sdk/overview
- OpenClaw: https://github.com/openclaw/openclaw README (commit 59798, 210 releases, 379k★)
- MiniMax Agent: https://agent.minimaxi.com + 极客公园 2026-01-26 评测 + 网易/腾讯新闻评测
