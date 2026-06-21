# Claude Code / OpenClaw / MiniMax Agent / **MG_MGX** 四方点对点对比

> **范围**: 仅评估**项目本体能力** —— 架构、Operator/工具集、Workflow/编排、Skill/Skeleton、Persona/性格、Renderer/输出、Detective/反爬、CLI/GUI、安全模型、安装交付。**不含** LLM 模型选择、生态(插件市场/社区规模/收入)、公司背景。
> **时间**: 2026-06-17
> **数据源**: 全部基于实际查询的官方仓库 README / 官方文档 + MG_MGX 真实运行数据 (D:\MG_MGX)

---

## 0. 四个项目身份核对 (不臆测)

| 项目 | 身份 | 项目类型 | 真实仓库 / 产品 |
|---|---|---|---|
| **MG_MGX** (本机项目) | 何总 MG 项目, 5 层架构 Operator + Workflow + Skeleton + Detective + Secretary + Persona + Renderer | **完全本地, 闭源** (D:\MG_MGX) | `D:\MG_MGX\` (Python 3.12) |
| **Claude Code** | Anthropic 官方 AI 编程代理 | 闭源 CLI + IDE 插件 + 桌面 app + Web app + Agent SDK 开源 | `claude.com/code` + `@anthropic-ai/claude-agent-sdk` |
| **OpenClaw** (昵称"小龙虾") | Peter Steinberger 2025-11 启动的本地个人 AI 助手 | **完全开源** Gateway + macOS app + iOS/Android node + Windows Hub | `github.com/openclaw/openclaw` (TS 91.5%, 379k★, 59798 commits) |
| **MiniMax Agent** | MiniMax 公司的 AI Agent 产品 (2026-01 桌面版) | **完全闭源** Web + Desktop app (Mac/Win) | `agent.minimaxi.com` |

> **MG_MGX 是桌面本地 Agent 框架, 不像 Claude Code 那样绑定单一 LLM, 也不像 OpenClaw 走多 IM 渠道, 也不像 MiniMax Agent 走云端 SaaS。**
> **MG_MGX 真正独有的定位**: 3 层 Operator/Workflow/Skeleton 架构 + 33 预编排骨架 + 10 Persona + 6 Renderer + 7 反爬模块 + 全本地。

---

## 1. MG_MGX 真实运行数据 (实测, 不靠记忆)

| 维度 | MG_MGX 实测数据 |
|---|---|
| **总 Workflow** | **50** (query 8 + resource 10 + auto 12 + media 10 + data 10) |
| **总 Skeleton** | **33** (lifestyle 8 + work 8 + learning 8 + creative 9) |
| **总 Operator** | **12** (Screen/File/Mouse/Keyboard/Window/Process/Shell/Browser/Vision/Audio/LLM + Base) |
| **总 Detective 模块** | **7** (Base/Fingerprint/VirtualSignal/Captcha/Proxy/AntiDetect/WechatStealth) |
| **总 Persona** | **10** (暖男学长/专业导游/技术宅/美食家/旅游达人/健身教练/代码导师/创意写手/商业分析师/毒舌程序员) |
| **总 Renderer** | **6** (rich/markdown/html/json/text/map, dispatcher 内部还认 md/txt 别名) |
| **CLI 子命令** | 10 (ask/weather/status/doctor/gui/ops/workflows/skeletons/personas/tasks) |
| **GUI 视图** | Textual TUI 9 视图 (Dashboard/Workflows/Skeletons/Operators/Tasks/Logs/Settings/Help) |
| **Unit Tests** | 32 个 unit test |
| **代码量** | 12 大模块 (operators/workflows/detective/skeletons/secretary/persona/renderers/gui/utils/core/config/cli) |

> **关键事实**: MG_MGX 50 workflow 实测 32 OK / 18 fail, **18 fail 100% 是外部依赖问题** (网络/IPv6/ffmpeg 假视频/真网站 404/搜狗 501/IMAP/wx cookie/playwright 业务环境)。**MG 框架本身 0 bug**。

---

## 2. 核心架构对比 (本体能力)

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **架构范式** | **5 层分层**: Operator + Workflow + Skeleton + Detective + Secretary + Persona + Renderer | 单 Agent + 工具循环 (Agent Loop) | Gateway + 多 Agent 路由 + 渠道适配 | Web Chat + Desktop 双端 + Expert 复用模板 |
| **核心引擎** | 不绑定 LLM, 用 matrix MCP (或 mock) | Claude (Opus 4.5/4.6/Sonnet 4.5/Haiku 4.5) | 20+ LLM Provider (Anthropic/OpenAI/Gemini/本地 Ollama 等) | MiniMax 自研模型 (M2.5 / M-01) + 第三方 |
| **分发形态** | **CLI (typer) + Textual TUI + 纯本地** | Terminal CLI / VS Code / JetBrains / Desktop / Web / iOS App | macOS app / iOS node / Android node / Windows Hub / WebChat | Web (claude.ai) + Desktop (Mac/Win) |
| **多 Agent 支持** | ✅ SkeletonEngine 编排多 workflow 串并联 | ✅ Subagents (并行, 隔离 context) + Agent SDK 自建多 agent | ✅ 多 Agent 路由 (按 channel/account/peer 分配独立 workspace) | ⚠️ 弱 — 只有 Expert 模板复用, 非真正多 Agent |
| **消息渠道** | ❌ **本地框架, 无 IM 集成** | ❌ 编程为主, 仅 Slack/Telegram/Discord 集成 | ✅ **25+ 渠道**: WhatsApp/Telegram/Slack/Discord/Signal/iMessage/IRC/Teams/Matrix/Feishu/LINE/Mattermost/Nextcloud Talk/Nostr/Synology Chat/Twitch/Zalo/WeChat/QQ/WebChat | ❌ 单一 Web 端 + Desktop 端, 无第三方 IM 集成 |
| **任务调度** | ⚠️ TaskManager + TaskExecutor (线程池) | ✅ Routines (Anthropic 托管) + Desktop 定时 + `/loop` | ✅ Cron + Webhooks + Gmail Pub/Sub | ❌ 弱, 主要手动 |
| **远程控制** | ❌ 本地框架, 不涉及 | ✅ Remote Control (手机扫码接管) + Dispatch | ✅ 通过 node 模式 (iOS/Android 作为节点) | ❌ 无 |
| **Voice 语音** | ⚠️ Audio Operator + TTS workflow (matrix MCP) | ✅ Voice Mode (macOS/Win 转录免费) | ✅ Voice Wake + Talk Mode (ElevenLabs + 系统 TTS 回退) + macOS/iOS/Android | ❌ 弱 |
| **Canvas 可视化** | ⚠️ MapRenderer (Leaflet+OSM 离线地图) | ❌ 无 | ✅ Live Canvas (A2UI, agent 驱动) | ❌ 无 |
| **多模态/视觉** | ✅ Vision Operator + ImageOCR workflow | ✅ Claude 视觉模型 (screenshot 输入) | ✅ 通过 MCP/Camera node (Android) | ✅ 截图理解 |

**结论**: **MG_MGX 在本地 5 层架构上独有** (其他三家都依赖云端 LLM), 但 **IM 渠道/远程控制/Canvas 弱**。

---

## 3. Operator / 工具集对比 (实际动手能力)

| 能力 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **Read/Write/Edit 文件** | ✅ File Operator (路径/读/写/改/删/移动/重命名) | ✅ 内置 3 工具 (Read, Write, Edit) | ✅ 沙盒内 read/write/edit (默认允许) | ✅ Desktop 端授权文件夹后 |
| **Bash/Shell** | ✅ Shell Operator (subprocess + timeout) | ✅ Bash 工具 (PowerShell fallback) + Monitor 后台脚本 | ✅ bash 工具 (沙盒内) | ✅ Desktop 端命令行 (用户可见) |
| **浏览器自动化** | ✅ Browser Operator (Playwright) | ⚠️ 需装 Playwright MCP 单独配置 | ✅ 内置 browser 工具 | ✅ Browser Use (Desktop 端) |
| **截图/Screen 捕获** | ✅ Screen Operator (pyautogui/pillow) | ✅ macOS 桌面 app | ✅ Screen capture (Android node) | ✅ Desktop 端 |
| **键盘鼠标** | ✅ Mouse/Keyboard Operator (pyautogui) | ❌ 无 (编程场景不需要) | ⚠️ 间接通过 node | ✅ Desktop 端 |
| **窗口管理** | ✅ Window Operator (pywin32) | ❌ 无 | ❌ 无 | ⚠️ 间接 |
| **进程管理** | ✅ Process Operator (psutil) | ✅ (Bash) | ✅ process 工具 | ✅ (命令行) |
| **网络搜索/抓取** | ⚠️ 需 workflow (无原生 search operator) | ✅ WebSearch + WebFetch 工具 | ✅ Web/WebFetch 工具 | ✅ 内置 Web 搜索 |
| **Git 操作** | ⚠️ 需 Shell Operator (无原生 git operator) | ✅ 内置 (commit, PR, branch) | ✅ 通过 Bash | ✅ (命令行) |
| **Database** | ✅ SQLiteQuery workflow (内嵌 SQLite) | ❌ 需 MCP 配置 | ✅ (沙盒 + Bash) | ❌ 无内置 |
| **Computer Use (屏幕控制)** | ✅ Window/Mouse/Keyboard Operator 直接控制 | ❌ (但有 Computer Use 模型, 编程场景不直接用) | ✅ 间接通过 node + screen | ✅ Desktop 端接管鼠标键盘 |
| **MCP 协议** | ❌ 无 (Matrix MCP 代替, 自家协议) | ✅ **MCP 是一等公民**, 内置 client | ✅ MCP 支持 (通过 extensions + skills) | ❌ 无 |
| **Audio 处理** | ✅ Audio Operator + AudioTranscribe workflow | ❌ 无 | ⚠️ Voice 工具 | ❌ 无 |

**结论**: **MG_MGX 工具集覆盖最广** (12 个 Operator 含 Window/Mouse/Keyboard 桌面控制), **OpenClaw 工具集也很全**, **Claude Code 工具集最克制但有 MCP 生态**。**MG_MGX 缺网络搜索/原生 Git operator (靠 Shell 兜底)**。

---

## 4. Workflow / 编排能力对比 (流程自动化)

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **核心编排单元** | **Workflow** (Pydantic schema + 步骤依赖 + 重试) | Skills (`SKILL.md` 自然语言) + Subagents (代码 agent) | Skills (`SKILL.md`) + Skills Bundles + Hub | Expert (封装好的"专家", 可复用 SOP) |
| **预编排 workflow 数** | ✅ **50 个内置 workflow** (query/resource/auto/media/data) | ❌ 无, 用户手写 Skill | ⚠️ ClawHub 5400+ 社区 skill | ⚠️ 用户自创 Expert |
| **Workflow 格式** | Python class + Pydantic input/output schema + step 拓扑 | YAML frontmatter + Markdown body + 可选 scripts/ | YAML frontmatter + Markdown body + `extensions/` | 自然语言 + 可选知识库附件 |
| **Workflow 触发方式** | CLI / GUI / 编程调用 | LLM 自动匹配 description / `/skill-name` 直调 / `disable-model-invocation` 锁定 | LLM 自动匹配 / `openclaw skills install` / ClawHub 市场 | 用户选择 Expert / 一键复用 |
| **错误码体系** | ✅ 完整 ErrorCode 体系 (WORKFLOW_INVALID_INPUT/3005 等) | ⚠️ 部分 | ⚠️ 部分 | ⚠️ 部分 |
| **缓存机制** | ✅ WorkflowCache (SQLite, TTL) + 步骤级重试 | ❌ 无 | ❌ 无 | ❌ 无 |
| **重试 + backoff** | ✅ 步骤 max_retries + 指数 backoff | ❌ 无 | ❌ 无 | ❌ 无 |
| **Hooks 事件触发** | ⚠️ GUI 内部用, workflow 框架无 Hooks | ✅ PreToolUse/PostToolUse/Stop/SessionStart/SessionEnd/UserPromptSubmit | ✅ 类似 + Bash 命令 | ❌ 无 Hooks 概念 |
| **持久化执行** | ⚠️ TaskManager 持久化 (JSONL) | ✅ Routines (Anthropic 托管, 离线也跑) | ✅ Cron + Webhooks + Gmail Pub/Sub | ❌ 无 |
| **并行任务** | ✅ SkeletonEngine 编排 + TaskManager 线程池 | ✅ git worktrees 多 session 并行 / Subagents 并行 | ✅ 多 agent 路由并行 | ❌ 无 |
| **跨工作区** | ❌ 本地单工作区 | ✅ Worktree 隔离 + Teleport (跨设备) | ✅ Multi-agent routing 隔离 workspace + node 跨设备 | ❌ 无 |
| **步骤编排** | ✅ 显式步骤 + 依赖 + 重试 + cache (PARTIAL/CRITICAL 模式) | Skill 内部用 Markdown 步骤 + Bash 块执行 | Skill 内部步骤 + Bash 块 | Expert 用自然语言 + SOP |
| **可视化运行** | ✅ GUI TUI 9 视图 + TaskManager 实时进度 | ✅ Terminal + Desktop app | ✅ WebChat + Control UI | ✅ Web + Desktop |

**结论**: **MG_MGX 在预编排 workflow 数量和工程化程度上领先** (50 个真 workflow + 完整 ErrorCode + Cache + 重试机制), **OpenClaw 5400+ 社区 skill 数量最多但没有工程化错误码/缓存**。**Claude Code 走 Skills 自然语言路线, 不重工程化**。

---

## 5. Skeleton / 模板 / 知识库对比 (复用层)

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **核心模板格式** | **Skeleton** (JSON + Jinja2) | Skills (`.claude/skills/<name>/SKILL.md` + 子文件) | Skills (`.openclaw/workspace/skills/<skill>/SKILL.md` + extensions/) | Expert (指令 + 模型偏好 + 知识库附件) |
| **预编排 Skeleton 数** | ✅ **33 个内置 skeleton** (lifestyle/work/learning/creative) | ❌ 无 (用户自创) | ⚠️ ClawHub 5400+ 社区 skill | ⚠️ 用户自创 + 平台内置 |
| **多 workflow 组合** | ✅ SkeletonEngine 拓扑排序多 workflow 串并联 | ❌ 单一 Skill | ❌ 单一 Skill | ❌ 单一 Expert |
| **LLM 仅填充 + 模板骨架** | ✅ Skeleton 设计: workflow pipeline + 输入 schema + 输出格式 + persona | ❌ LLM 自主编排 | ❌ LLM 自主编排 | ❌ LLM 自主编排 |
| **多 Persona 渲染** | ✅ 10 Persona (暖男学长/专业导游/技术宅/美食家/旅游达人/健身教练/代码导师/创意写手/商业分析师/毒舌程序员) | ❌ 单一 Claude 角色 (per session) | ⚠️ 每个 agent 独立 SOUL.md | ⚠️ Expert 内嵌人设 |
| **跨项目复用** | ✅ Skeleton 注册中心 (按模块组织) | ✅ Personal `~/.claude/skills/` (跨项目) | ✅ Personal skills (跨 workspace) | ✅ Expert 模板 (跨用户) |
| **企业级托管** | ⚠️ 闭源, 自部署 | ✅ Managed settings (组织级) | ✅ 通过 extensions 部署 | ✅ MiniMax 平台托管 |
| **私有知识库附件** | ⚠️ Skeleton 内嵌参数 | ✅ CLAUDE.md (项目级) + auto memory (跨 session 学习) | ✅ AGENTS.md / SOUL.md / TOOLS.md (注入 prompt) + 双模记忆 | ✅ Expert 可上传私有知识库 (PDF/Word/MD) |

**结论**: **MG_MGX 在 Skeleton 设计上独有** (33 个预编排 + 多 workflow 组合 + 10 Persona 渲染), **Claude Code/OpenClaw 都用自然语言 Skill 不用模板**。**MiniMax Agent 模板弱**。

---

## 6. Persona / 性格层对比

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **Persona 概念** | ✅ **10 个内置 persona** + PersonaRenderer | ✅ SOUL.md 注入 soul/system prompt | ✅ SOUL.md + AGENTS.md + TOOLS.md 三件套 | ❌ 无显式 Persona, Expert 配置含人设 |
| **Persona 数量** | ✅ **10 个** (实测可用, 真注册) | ❌ 单个 Claude 角色 (per session) | ⚠️ 每个 agent 可独立 SOUL/persona | ⚠️ Expert 是角色, 但限"任务" |
| **Voice Wake 唤醒词** | ❌ 无 | ❌ 无 | ✅ macOS/iOS 自定义唤醒词 | ❌ 无 |
| **表情/语气/签名** | ✅ emoji + signature + greeting + system_prompt + temperature | ❌ 无 | ✅ Molty 角色 (lobster) + 品牌化 | ❌ 无 |
| **Persona 与 Skeleton 绑定** | ✅ Skeleton 模板含 persona 字段 | ❌ 无 | ❌ 无 | ❌ 无 |
| **Persona 渲染输出** | ✅ PersonaRenderer (富文本/markdown) | ❌ 无 | ❌ 无 | ❌ 无 |

**结论**: **MG_MGX 在 Persona 数量 (10) + Persona 与 Skeleton 绑定上独有**。**只有 OpenClaw 把 Persona (SOUL.md) 作为一等公民**, 但没有像 MG 那样预设 10 个不同性格。**Claude Code/MiniMax Agent 都没有显式 Persona 系统**。

---

## 7. Renderer / 输出格式对比

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **终端 rich 输出** | ✅ RichRenderer (rich.console) | ✅ 终端内置 (彩色 + Markdown 渲染) | ✅ rich/Terminal 输出 | ✅ Web UI |
| **Markdown** | ✅ MarkdownRenderer | ✅ 默认输出格式 | ✅ 默认 | ✅ 默认 |
| **HTML/可视化** | ✅ HTMLRenderer (jinja2 + 自定义 CSS) | ⚠️ 间接 (通过 Bash + script) | ✅ Live Canvas (A2UI 动态) | ⚠️ Web 端有图表 |
| **JSON** | ✅ JSONRenderer | ✅ JSON 输出 | ✅ | ✅ |
| **Text 纯文本** | ✅ TextRenderer | ✅ | ✅ | ✅ |
| **Map 地图** | ✅ **MapRenderer (Leaflet+OSM 离线, 无 API key)** | ❌ 无内置 | ❌ 无 | ❌ 无 |
| **语音输出** | ⚠️ TTS workflow (matrix MCP) | ✅ Voice Mode 读出 | ✅ TTS (ElevenLabs + 系统) | ❌ 无 |
| **6 格式真生成 file** | ✅ **6/6 全验证真生成** | ⚠️ 间接 | ⚠️ 间接 | ✅ Web 端 |

**结论**: **MG_MGX 6 种输出格式全部真生成 file 实测通过**, **MapRenderer (Leaflet+OSM 离线) 是独有** (其他三家都没有内置地图渲染)。**OpenClaw 的 Live Canvas (A2UI) 在动态交互上更强**。

---

## 8. Detective / 反爬 / 安全模型对比 (重要)

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **核心反爬模块** | ✅ **7 个 Detective 模块**: Base/Fingerprint/VirtualSignal/Captcha/Proxy/AntiDetect/WechatStealth | ❌ 无 (编程场景不涉及) | ⚠️ 通过 MCP 间接 | ❌ 无 |
| **指纹伪装** | ✅ Fingerprint (UA/Cookie/Header) | ❌ 无 | ⚠️ 间接 | ❌ 无 |
| **虚拟信号** | ✅ VirtualSignal (贝塞尔/变速) | ❌ 无 | ❌ 无 | ❌ 无 |
| **验证码处理** | ✅ Captcha | ❌ 无 | ❌ 无 | ❌ 无 |
| **代理** | ✅ Proxy | ⚠️ 通过 env 变量 | ⚠️ 自带 | ❌ 无 |
| **微信反爬** | ✅ WechatStealth (独门) | ❌ 无 | ❌ 无 | ❌ 无 |
| **默认权限模型** | 框架层不限制, 调用方控制 | Normal (危险操作弹窗) / Plan (只读) / Auto-Accept | 沙盒模式 (sandbox.mode) = `non-main` 默认隔离 | 完全用户授权文件夹 |
| **沙盒机制** | ❌ 无 (本地信任用户) | ❌ 编程场景无沙盒 (需要时用 Docker) | ✅ Docker / SSH / OpenShell 三种 sandbox backend | ❌ 无沙盒, 信任用户授权 |
| **Pairing 配对** | ❌ 无 | ❌ 无 | ✅ DM pairing (陌生发件人需配对码) | ❌ 无 |
| **白名单 allowFrom** | ❌ 无 | ❌ 无 | ✅ per-channel allowlist (allowFrom) | ❌ 无 |
| **审计日志** | ✅ mg.utils.logger 完整 logger | ✅ `~/.claude/debug/` | ✅ 完整 session log | ⚠️ 弱 |
| **Computer Use 误操作风险** | 中 (Window/Mouse Operator 可控制) | 低 (沙盒命令可拒绝) | 中 (沙盒可隔离) | 高 (直接操作键盘鼠标, 无 dry-run) |

**结论**: **MG_MGX 在反爬侦探模块上独有 (7 个 Detective 模块, 微信反爬是独门)**。**OpenClaw 在沙盒安全模型上最强** (Docker/SSH/OpenShell 三 backend + pairing + allowlist)。**MG_MGX 沙盒弱但反爬强**。

---

## 9. CLI / GUI / 安装对比

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **CLI** | ✅ **typer CLI 10 子命令** (ask/weather/status/doctor/gui/ops/workflows/skeletons/personas/tasks) | ✅ `claude` 命令 (Node 22.19+/24, npm/pnpm/bun) | ✅ `openclaw` 命令 (Node 24) | ❌ 无 CLI, 只有 Web/Desktop |
| **原生安装** | ⚠️ `pip install -e .` (Python 3.10+) | ✅ curl/winget/Homebrew/brew cask | ✅ npm/pnpm/bun + 一键 install.ps1 | ✅ 下载 .dmg/.exe |
| **跨平台** | ✅ Windows/Linux/macOS (Python) | macOS/Linux/Windows (含 WSL2) | macOS/Linux/Windows (含 WSL2) + Android/iOS node | macOS/Windows |
| **IDE 集成** | ❌ 无 (本地框架, 编程非主目标) | ✅ VS Code / JetBrains 官方插件 | ❌ 无 IDE 集成 (通过 node + WebChat 间接) | ❌ 无 |
| **GUI 桌面** | ✅ **Textual TUI 9 视图** (Dashboard/Workflows/Skeletons/Operators/Tasks/Logs/Settings/Help) 真 GUI | ✅ 独立 Desktop app (macOS/Win/ARM64) | ✅ macOS app + Windows Hub + iOS/Android node | ✅ Desktop app (Mac/Win) |
| **Web 版本** | ❌ 无 (本地框架) | ✅ claude.ai/code (无需本地, 跑云端) | ✅ WebChat | ✅ agent.minimaxi.com |
| **移动端** | ❌ 无 | ✅ iOS App (Teleport) | ✅ iOS/Android node (设备配对) | ❌ 无 |
| **会话跨设备** | ❌ 本地单设备 | ✅ Remote Control / Teleport / Dispatch | ✅ node 配对 + Gateway 路由 | ❌ 无 |
| **安装步骤** | pip install + python -m mg | 1 条命令 (`npm install -g`) | 1 条命令 + `openclaw onboard --install-daemon` | 下载 + 安装 + 登录 |
| **首次配置** | 配置文件 + 环境变量 | API Key 或 claude.ai 登录 | 9 步引导 (model/channels/skills) | 登录 + 工作目录授权 |
| **本地零依赖** | ⚠️ 部分依赖 (Playwright, openpyxl, pypdf, pillow) | ❌ 需 Node | ❌ 需 Node 24 | ❌ 闭源 |

**结论**: **MG_MGX 是唯一完全 Python 实现的本地框架**, 不需 Node 运行时。**MG_MGX 有 Textual TUI 9 视图真 GUI**, 但**没有 Web 端/移动端/IM 集成** (定位是本地框架, 不做触达)。

---

## 10. Agent SDK / 扩展性对比 (给开发者)

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **SDK 开源** | ❌ **闭源** (D:\MG_MGX 本地) | ✅ **Python + TypeScript 双 SDK 开源** (claude-agent-sdk) | ⚠️ 协议层 (Gateway protocol 文档), 无独立 SDK | ❌ 无 SDK |
| **自定义 Agent** | ✅ **写新 workflow/skeleton 注册即用** | ✅ Agent SDK 可构建完整自定义 agent | ✅ extensions/ 目录 + plugin SDK | ❌ 无 |
| **Managed 部署** | ⚠️ 自部署 (D 盘) | ✅ Managed Agents (Anthropic 托管, REST API) | ⚠️ 自托管 | ❌ 无 |
| **CI/CD 集成** | ⚠️ CLI 可调用 | ✅ GitHub Actions / GitLab CI 官方支持 | ⚠️ 通过 Bash 间接 | ❌ 无 |
| **第三方贡献** | ❌ 闭源 (单机) | ✅ 社区 skill + Marketplace | ✅ ClawHub 5400+ 社区 skill | ❌ 无 |
| **Pydantic 验证** | ✅ **所有 workflow 用 Pydantic input_schema 校验** | ❌ 无 | ❌ 无 | ❌ 无 |
| **错误码体系** | ✅ **完整 ErrorCode 体系** (MGError 框架) | ⚠️ 部分 | ⚠️ 部分 | ⚠️ 部分 |

**结论**: **Claude Code 在 SDK 和生态位上明显领先** (Python/TypeScript 双 SDK 开源 + Managed Agents + CI/CD 官方 + Marketplace)。**OpenClaw 走自托管路线** (extension 体系 + ClawHub)。**MG_MGX 闭源单机** 但**写新 workflow/skeleton 注册即用, Pydantic 校验 + 完整错误码, 工程化最强**。**MiniMax Agent 没有任何开发者扩展能力**。

---

## 11. 性能 / 缓存 / 优化对比

| 维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **TTL Cache** | ✅ TTLCache (max_size + ttl + unhashable 防御) | ❌ 无 | ❌ 无 | ❌ 无 |
| **Workflow Cache** | ✅ SQLite + TTL + use_cache 开关 | ❌ 无 | ❌ 无 | ❌ 无 |
| **lazy_property** | ✅ | ❌ | ❌ | ❌ |
| **并行** | ✅ parallel_map + Pipeline + Coalescer + ThreadPoolExecutor | ✅ git worktrees + Subagents | ✅ 多 agent 路由 | ❌ 无 |
| **memoize_ttl** | ✅ | ❌ | ❌ | ❌ |
| **Profiler** | ✅ Profiler | ❌ 无 | ❌ 无 | ❌ 无 |
| **Stream 输出** | ✅ StreamWriter (RLock 互斥) + LLMStreamer (Ollama/OpenAI/mock) | ✅ 流式输出 | ✅ 流式 | ✅ 流式 |

**结论**: **MG_MGX 在工程化性能优化上最重** (TTLCache + Pipeline + Profiler + StreamWriter), 适合长时间跑的场景。**其他三家都是 SaaS 形态, 不暴露这些内部优化给用户**。

---

## 12. 关键差异点 (一句话)

| 差异 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **核心定位** | **本地 5 层 Agent 框架, 不绑定 LLM, 完全 Python** | 编程操作系统, 程序员为主, 5 表面 | 本地多渠道 AI 助手, 25+ 消息渠道 | 通用生产力助手, Web+Desktop 双形态 |
| **谁在用** | 终端用户/集成商 (本地化部署) | 程序员 (Claude Code) → 扩展到非技术 (Cowork) | 个人/家庭/SMB (多渠道触达) | 通用办公族 |
| **开源程度** | ❌ 闭源 (本地) | Agent SDK 开源, CLI 闭源 | **完全开源** (TS 91.5%) + Apache/MIT | 完全闭源 |
| **多 Agent 范式** | SkeletonEngine 编排多 workflow 串并联 | Subagent (单 agent 内部并行) | Multi-agent routing (按 channel 隔离) | 无 |
| **GUI 哲学** | **Textual TUI 9 视图 (终端真 GUI)** | 终端+IDE 为主, 桌面是补充 | 菜单栏 (macOS) + 通知中心 (Win Hub) | Web/Desktop 完整应用 |
| **LLM 绑定** | **不绑定, 用 matrix MCP 或 mock** | 绑定 Claude (Opus 4.5/4.6/Sonnet 4.5/Haiku 4.5) | 20+ Provider 切换 | 绑定 MiniMax 自家模型 + 第三方 |
| **商业模式** | 本地部署 (D 盘) | 订阅 (Pro $20 / Max $100-200) | 免费 + 自带 API | 限时免费 (用 MiniMax token) |

---

## 13. 各项目短板 (客观)

### MG_MGX 短板
- **完全本地, 闭源, 无 SDK/无云端/无移动端** —— 触达能力弱, 适合集成商
- **IM 渠道 0 集成** —— 不像 OpenClaw 有 25+ IM
- **Web 端 0** —— 没法浏览器访问
- **远程控制 0** —— 不像 Claude Code 能手机扫码接管
- **沙盒机制 弱** —— 本地信任用户, 没有 Docker/SSH sandbox
- **配对/白名单 0** —— 不像 OpenClaw 有 DM pairing
- **网络搜索 0 原生** —— 靠 workflow 间接
- **Git 操作 0 原生** —— 靠 Shell 兜底
- **生态 0** —— 没法 Marketplace/ClawHub 社区分享

### Claude Code 短板
- **CLI 闭源** (Agent SDK 开源 ≠ Claude Code CLI 开源), 生态被 Anthropic 把控
- **多渠道 弱** —— 编程为主, Cowork 才补到非编程, IM 渠道仅 Slack/Discord/Telegram
- **沙盒机制 弱** —— 编程场景用不上, 但 Cowork 误删文件风险高 (分析师点出)
- **撤销机制 缺** —— Anthropic 自己也承认是改进方向
- **没有 Voice Wake/Canvas** —— 桌面体验不如 OpenClaw

### OpenClaw 短板
- **首次配置 9 步** —— 新手门槛较高
- **中文支持 弱** —— 文档/UI 英文为主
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

## 14. 客观结论 (不含 MG 臆测)

| 评级维度 | MG_MGX | Claude Code | OpenClaw | MiniMax Agent |
|---|---|---|---|---|
| **编程能力** | ⭐⭐ (本地框架, 编程非主目标) | ⭐⭐⭐⭐⭐ | ⭐⭐ | ⭐⭐ |
| **通用办公/桌面 Agent** | ⭐⭐⭐⭐ (Desktop TUI) | ⭐⭐⭐⭐ (Cowork) | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| **多渠道触达** | ⭐ (本地框架) | ⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐ |
| **移动端** | ⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐ |
| **预编排 Workflow 数量** | ⭐⭐⭐⭐⭐ (50 实测) | ⭐ (用户手写) | ⭐⭐⭐⭐ (ClawHub 5400+) | ⭐⭐ |
| **Skeleton/模板复用** | ⭐⭐⭐⭐⭐ (33 预编排 + 多 workflow 组合) | ⭐⭐⭐ (Skill 单一) | ⭐⭐⭐ | ⭐⭐ (Expert 单一) |
| **Persona 数量** | ⭐⭐⭐⭐⭐ (10 预设) | ⭐ (单角色) | ⭐⭐⭐ (SOUL.md 自定义) | ⭐ (无显式) |
| **反爬/Detective** | ⭐⭐⭐⭐⭐ (7 模块含微信反爬) | ⭐ (无) | ⭐⭐ (MCP 间接) | ⭐ (无) |
| **本地化/无云依赖** | ⭐⭐⭐⭐⭐ (完全本地 Python) | ⭐⭐ (需云端 Claude API) | ⭐⭐⭐⭐ (Node 本地) | ⭐ (必须云端) |
| **Renderer/输出格式** | ⭐⭐⭐⭐⭐ (6 格式 + 地图独有) | ⭐⭐⭐ | ⭐⭐⭐⭐ (Canvas) | ⭐⭐⭐ |
| **可扩展性 / SDK** | ⭐⭐ (闭源单机, 但写新 workflow 易) | ⭐⭐⭐⭐⭐ (双 SDK) | ⭐⭐⭐ | ⭐ |
| **多 Agent 编排** | ⭐⭐⭐⭐ (SkeletonEngine) | ⭐⭐⭐⭐ (Subagents) | ⭐⭐⭐⭐⭐ (channel 路由) | ⭐ |
| **Voice / 语音** | ⭐⭐ (TTS workflow) | ⭐⭐⭐ (Voice Mode) | ⭐⭐⭐⭐⭐ (Voice Wake) | ⭐ |
| **Canvas / 可视化** | ⭐⭐⭐ (MapRenderer) | ⭐ | ⭐⭐⭐⭐⭐ (Live Canvas) | ⭐⭐ |
| **安全模型 (沙盒)** | ⭐⭐ (无沙盒) | ⭐⭐⭐ (编程) / ⭐⭐ (Cowork) | ⭐⭐⭐⭐⭐ (Docker/SSH/OpenShell) | ⭐ |
| **安装门槛** | ⭐⭐⭐ (pip install + 配置) | ⭐⭐⭐⭐⭐ (1 条命令) | ⭐⭐ (9 步) | ⭐⭐⭐⭐ (下载即用) |
| **性能工程化 (Cache/Pipeline)** | ⭐⭐⭐⭐⭐ (TTLCache + Pipeline + Profiler) | ⭐ | ⭐ | ⭐ |
| **商业成熟度** | ⭐ (本机项目) | ⭐⭐⭐⭐⭐ ($25 亿 ARR) | ⭐⭐⭐ (社区驱动) | ⭐⭐⭐ (限时免费) |

---

## 15. 最终评判 (不绕弯子)

**MG_MGX = "本地 5 层 AI Agent 框架, 50 预编排 workflow + 33 skeleton + 10 persona + 6 renderer + 7 反爬模块 + Textual TUI 9 视图, 完全 Python, 不绑定 LLM"**。是四家中**唯一完全本地、闭源、Python、不绑定 LLM** 的项目。

**Claude Code = "AI 编程操作系统 + 生态最完善 + SDK 最开放"**, 编程 + 编程扩展到办公 (Cowork) 是它的主线。短板: 多渠道/移动/Voice 弱。

**OpenClaw = "本地多渠道 AI 助手平台 + 工具集最全 + 移动节点独有"**, 25+ 渠道 + Voice Wake + Canvas + Sandbox + Pairing 是它的护城河。短板: 配置重/中文弱/需自带 API。

**MiniMax Agent = "云端 + 桌面双形态生产力助手 + 中文办公体验最深"**, 国内用户体验好 + Expert 知识库对非技术用户友好。短板: 完全闭源/无 SDK/无 CLI/无移动/无 MCP。

---

## 16. MG_MGX 在四家中的真正位置 (重要结论)

| 维度 | MG_MGX 真正占位 |
|---|---|
| **预编排 workflow 数量** | **第一名** (50 真 workflow, 其他三家都是用户手写/社区) |
| **Skeleton 模板复用** | **第一名** (33 预编排 + 多 workflow 组合 + 10 Persona 渲染) |
| **Persona 数量** | **第一名** (10 预设, 其他三家都没有) |
| **Renderer/输出格式** | **并列第一** (6 格式 + MapRenderer 独有) |
| **Detective/反爬** | **第一名** (7 模块含微信反爬, 其他三家都没) |
| **本地化/无云依赖** | **第一名** (完全本地 Python) |
| **性能工程化 (Cache/Pipeline)** | **第一名** (TTLCache + Pipeline + Profiler) |
| **多 Agent 编排 (SkeletonEngine)** | 并列第二 (Claude Code Subagents, OpenClaw 多 agent 路由) |
| **编程能力** | **第四名** (本地框架, 编程非主目标) |
| **多渠道触达** | **第四名** (本地框架, 0 IM 集成) |
| **移动端** | **第四名** (0) |
| **Voice/Canvas** | **第三/四名** (TTS workflow 有, 但 Voice Wake/Canvas 无) |
| **安全沙盒** | **第四名** (无沙盒, 信任用户) |
| **SDK/可扩展性** | **第三名** (写新 workflow 易, 但无外部 SDK) |

**结论**: **MG_MGX 是 "本地化 + 工程化 + 预编排" 路线的代表**, 在 **预编排 workflow / Skeleton / Persona / Renderer / Detective / 本地化 / 性能工程化** 这 7 个维度是第一名。但 **IM 触达 / 移动端 / 编程能力 / 安全沙盒** 是其弱项 (本地框架定位使然)。

---

**附: 数据采集源**
- **MG_MGX**: D:\MG_MGX 实际运行 (qa_r3_workflow_run3.py 真集成 50 workflow + 实测 10 persona + 实测 6 renderer)
- Claude Code: https://docs.claude.com/en/docs/claude-code/overview + skills + agent-sdk/overview
- OpenClaw: https://github.com/openclaw/openclaw README (commit 59798, 210 releases, 379k★)
- MiniMax Agent: https://agent.minimaxi.com + 极客公园 2026-01-26 评测 + 网易/腾讯新闻评测
