# MG_MGX 长计划任务清单 — 全补 (本地为主, 注册类占位)

> **设计原则**:
> 1. **全补** — 5-7 月内把 18 项缺失全补完
> 2. **本地为主** — 一切能在本地跑的就本地跑
> 3. **注册/认证/公司类先预留** — 占位但不实装, 等何总有需要再激活
> 4. **复用 video_factory 提示词工程** — 视频工厂的"原子 term 词库 + focus 路由 + 自动重组" 是真正的"自然语言意图裂变扩散的希疏重组", 拿来当 Skeleton 的"自然语言 dispatcher"
> 5. **分 6 阶段** — 每一阶段都是可独立发布的最小可用单元

---

## 0. 视频工厂提示词工程 → MG Skeleton 的复用方案

**video_factory 现有 (F:\HeZong\video_factory)**:
- `enhanced_prompt_system.py` — PromptStyle/PromptResult/EnhancedPromptSystem, 方法: `enhance_prompt(base, focus)` / `generate_story_prompt(scene, emotion, style)`
- `prompt_engineering_knowledge_system.py` — PromptStandard/QualityLevel, 标准: BASIC/PROFESSIONAL/CINEMATIC/BROADCAST
- `intelligent_prompt_generator.py` — 智能生成
- `cinematography_prompt_generator.py` — 镜头语言

**核心机制 (我们要复用的)**:
```python
# video_factory 模式
enhancements = {
    'continuity': self.CONTINUITY_TERMS,
    'quality': self.PROFESSIONAL_TERMS['quality'],
    'motion': self.PROFESSIONAL_TERMS['motion'],
    'style': self.PROFESSIONAL_TERMS['cinematic'],
}
selected = random.sample(enhancements.get(focus, self.CONTINUITY_TERMS), 3)
return base_prompt + ', ' + ', '.join(selected)
```

**搬到 MG Skeleton 怎么用**:
- **base_prompt** = 用户的自然语言请求 ("帮我整理桌面")
- **focus 路由** = IntentParser 55 规则识别 (auto/organize/query/media/data)
- **CONTINUITY_TERMS** = Skeleton 模板的 persona/system_prompt 词库 (10 个 persona 的 system_prompt 片段)
- **PROFESSIONAL_TERMS** = Skill 描述 + Output 格式约束
- **重组** = Skeleton 引擎按 focus 选 3 个 term 拼成最终 dispatch prompt

**这正好是"提示词工程 = 希疏重组"的真实现**。MG_SKEL-005 (Skeleton 引擎) 已经实现框架, 但 term 词库是空的, **要做的就是把 video_factory 的 term 词库搬过来**。

---

## 阶段 1: 基础补全 (Week 1-2) — 立即可做, 无需注册

### 1.1 LLM Provider 抽象层 (LiteLLM 集成) — 2 天
- **目标**: MG 不再绑死 Matrix MCP / mock, 支持 20+ LLM 一行切换
- **任务**:
  - [ ] `mg/core/llm_provider.py` — 抽象基类 (类似 BaseOperator)
  - [ ] `mg/llm_providers/litellm_provider.py` — 统一接口 (OpenAI/Anthropic/Gemini/通义/智谱/MiniMax/Ollama)
  - [ ] `mg/llm_providers/registry.py` — ProviderRegistry 单例, 框架级 `__init_subclass__` 自动注册
  - [ ] 替换 matrix MCP 调用点 → 走 LiteLLM
- **依赖**: `pip install litellm`
- **本地验证**: `python -c "from mg.llm_providers import get_provider; p = get_provider('gpt-4o-mini'); print(p.chat('hi'))"`
- **影响**: 商业化卡脖子第一关突破, **国内企业立刻能用国内模型**

### 1.2 WebSearch 原生 Operator — 1 天
- **目标**: 加 WebSearch / WebFetch Operator, 替换靠 workflow 间接
- **任务**:
  - [ ] `mg/operators/web_search.py` — 用 duckduckgo (免费) / Brave (API key) / Tavily (API key)
  - [ ] `mg/operators/web_fetch.py` — 抓取 + 解析 HTML → Markdown
  - [ ] 注册到 OperatorRegistry
- **依赖**: `pip install duckduckgo-search httpx beautifulsoup4`
- **本地验证**: `python -m mg ops web_search "test"` 能搜出结果

### 1.3 Git 原生 Operator — 1 天
- **目标**: 加 GitOperator, 不用每次都 Shell
- **任务**:
  - [ ] `mg/operators/git.py` — status/diff/log/commit/branch/PR 全套
  - [ ] 用 dulwich (纯 Python) 或 subprocess git
  - [ ] 注册
- **依赖**: `pip install dulwich` 或用系统 git
- **本地验证**: `python -m mg ops git status`

### 1.4 Cron 定时任务 (APScheduler) — 2 天
- **目标**: TaskManager 加 Cron 触发
- **任务**:
  - [ ] `mg/secretary/cron.py` — APScheduler wrapper
  - [ ] TaskManager 启动时加载 cron 表
  - [ ] CLI 加 `mg tasks cron add "0 9 * * *" "拉行业资讯"`
- **依赖**: `pip install apscheduler`
- **本地验证**: `mg tasks cron add "*/5 * * * *" "echo test"` → 5 分钟后日志看到执行

### 1.5 撤销机制 (Snapshot + Git stash) — 2 天
- **目标**: File Operator 写操作前自动快照, 可撤销
- **任务**:
  - [ ] `mg/operators/file_undo.py` — 改文件前 snapshot 到 `.mg_snapshots/<hash>`
  - [ ] `mg ops file undo <file>` 恢复
  - [ ] `mg ops file undo --all` 全恢复
  - [ ] GUI 加 "撤销" 按钮
- **依赖**: 无 (纯 Python)
- **本地验证**: 改一个文件 → 撤销 → 恢复原样

### 1.6 Hooks 系统 (Pre/Post Tool) — 3 天
- **目标**: workflow 跑 step 前/后自动触发脚本
- **任务**:
  - [ ] `mg/hooks/registry.py` — HookRegistry
  - [ ] `mg/hooks/types.py` — PreToolUse / PostToolUse / PreStep / PostStep / OnError
  - [ ] `mg/hooks/config.py` — `~/.mg/hooks.yaml` 配置
  - [ ] BaseWorkflow._execute_step 集成 hook 触发
  - [ ] CLI: `mg hooks add post-edit "black {file}"`
- **本地验证**: 编辑文件后自动跑 `black`

### 1.7 Plan Mode (只读分析) — 1 天
- **目标**: workflow 跑前先生成执行计划, 确认后再跑
- **任务**:
  - [ ] `BaseWorkflow.plan_mode = True` 开关
  - [ ] CLI: `mg workflows run weather_query --plan` 只输出 plan
  - [ ] GUI: "执行" 按钮前先显示 plan
- **本地验证**: --plan 不执行, 只输出步骤

**阶段 1 验收标准**: 7 个本地级能力全补, 0 注册, 1-2 周内完成, **MG 框架能力 ≈ Claude Code (编程) 90% + 反爬 100% + Persona 100%**

---

## 阶段 2: MCP 协议接入 (Week 3-4) — 摆脱 MiniMax 协议绑定

### 2.1 MCP Client 实现 — 5 天
- **目标**: MG 支持 MCP 协议, 装上 Playwright MCP / GitHub MCP 立刻能用
- **任务**:
  - [ ] `mg/mcp/client.py` — MCP stdio client (JSON-RPC over stdin/stdout)
  - [ ] `mg/mcp/server.py` — MG 自身作为 MCP server 暴露 12 Operator + 50 workflow
  - [ ] `mg/mcp/registry.py` — MCP server 注册中心
  - [ ] `~/.mg/mcp_servers.json` 配置 (类似 Claude Code)
  - [ ] CLI: `mg mcp add github "npx -y @modelcontextprotocol/server-github"`
- **依赖**: `pip install mcp` (官方 SDK)
- **本地验证**: 加 GitHub MCP → 跑 `github list issues` workflow
- **意义**: **MG 不再被 MiniMax 协议绑架, 可以用全球 MCP 生态 (Playwright/GitHub/Database/Browser/Slack 等数百个)**

### 2.2 MCP Server 暴露 MG — 3 天
- **目标**: 别人 (Claude Code / OpenClaw) 可以把 MG 作为 MCP server 调用
- **任务**:
  - [ ] MG 启动时同时启 MCP server (端口可配)
  - [ ] 暴露所有 12 Operator 作为 MCP tools
  - [ ] 暴露 50 workflow 作为 MCP prompts
- **本地验证**: Claude Code 配 MG 作为 MCP server, 直接调 `mg.file.read`

**阶段 2 验收标准**: MG 可与全球 MCP 生态互通, **反超 OpenClaw 100% (OpenClaw 用自家 extensions 不用 MCP)**

---

## 阶段 3: SDK 开源 + 商业化基础 (Week 5-6)

### 3.1 Python SDK — 3 天
- **目标**: 用户可 `pip install mg-sdk`, import 调 workflow
- **任务**:
  - [ ] 拆分出 `mg-sdk/` 独立包 (D:\MG_MGX\mg_sdk\)
  - [ ] 核心: `from mg_sdk import Workflow, Operator, run_workflow`
  - [ ] 完整类型提示 + 文档
  - [ ] 上 PyPI (注册 PyPI 账号, **预留位置**)

### 3.2 TypeScript SDK (前端集成) — 5 天
- **目标**: 前端/Node.js 项目可集成
- **任务**:
  - [ ] `mg-sdk-js/` (D:\MG_MGX\mg_sdk_js\)
  - [ ] `import { Workflow, runWorkflow } from '@mg/sdk'`
  - [ ] WebSocket 调用 MG daemon
  - [ ] 上 npm (注册 npm 账号, **预留位置**)

### 3.3 MG Daemon 模式 (后台服务) — 3 天
- **目标**: SDK 调用的服务端, 暴露 REST + WebSocket
- **任务**:
  - [ ] `mg/daemon/server.py` — FastAPI + WebSocket
  - [ ] `mg daemon start` / `mg daemon status` / `mg daemon stop`
  - [ ] API: POST /workflows/{name}/run
  - [ ] WebSocket: /ws (实时进度)
- **本地验证**: 启 daemon, SDK 通过 REST 调 workflow

### 3.4 Pairing 配对 + allowFrom — 2 天
- **目标**: daemon 多用户/多客户端时, 配对验证
- **任务**:
  - [ ] daemon 启动生成 pairing code
  - [ ] `mg daemon pair <code>` 在新客户端授权
  - [ ] `~/.mg/allowlist.yaml` 白名单
- **本地验证**: 两个客户端连 daemon, 一个未配对被拒

**阶段 3 验收标准**: MG 商业化基础完成, **任何集成商可嵌入**

---

## 阶段 4: IM 渠道 + 远程控制 (Week 7-10) — **注册类占位, 先本地**

### 4.1 飞书渠道 (本地 + 飞书开放平台占位) — 1 周
- **目标**: 飞书机器人集成 (企业 IM 第一刚需)
- **任务**:
  - [ ] `mg/channels/feishu/` — 飞书 Stream 模式 (WebSocket) 集成
  - [ ] `mg channels feishu config` — CLI 配置
  - [ ] **注册飞书开放平台账号: 何总去 open.feishu.cn 注册, 拿到 App ID + App Secret 后填入**
  - [ ] **预留位置: `~/.mg/channels/feishu.yaml` (配置文件已就位, 待激活)**
- **本地验证**: 何总注册飞书应用后, `mg channels feishu start` 启动, 飞书群 @ 机器人有响应
- **真使用**: **80% 国内企业用飞书**, 补这个, 商业化立竿见影

### 4.2 钉钉渠道 (本地 + 钉钉开放平台占位) — 1 周
- **目标**: 钉钉机器人集成 (MAU 2.2 亿)
- **任务**:
  - [ ] `mg/channels/dingtalk/` — 钉钉 Stream 模式集成
  - [ ] Card.Instance.Write + Card.Streaming.Write 流式输出
  - [ ] **注册钉钉开放平台账号: 何总去 open.dingtalk.com 注册, 拿到 Client ID + Secret**
  - [ ] **预留位置: `~/.mg/channels/dingtalk.yaml`**
- **真使用**: 钉钉 200+ AI 助理市场, 钉钉机器人是关键入口

### 4.3 企业微信渠道 — 1 周
- **目标**: 企微机器人 (1.8 亿用户 + 连微信 5 亿)
- **任务**:
  - [ ] `mg/channels/wecom/` — 企微集成
  - [ ] **注册企微管理后台: 何总去 work.weixin.qq.com 注册, 拿 AgentId + Secret**
  - [ ] **预留位置: `~/.mg/channels/wecom.yaml`**

### 4.4 Telegram / Discord / Slack (海外) — 1 周
- **目标**: 海外触达
- **任务**:
  - [ ] `mg/channels/telegram/` — Bot API
  - [ ] `mg/channels/discord/` — discord.py
  - [ ] `mg/channels/slack/` — Bolt SDK
  - [ ] **这些海外渠道注册简单, 何总可自助**

### 4.5 Remote Control (手机扫码) — 3 天
- **目标**: 手机扫码接管 PC 端 Agent
- **任务**:
  - [ ] daemon 启 QR code 端点
  - [ ] `mg remote <code>` 客户端连
  - [ ] 命令/结果双向流
- **本地验证**: PC 启 daemon → 手机扫码 (用我们自己的简易 mobile web) → 命令可发回

**阶段 4 验收标准**: MG 触达 4 大 IM (飞书/钉钉/企微/Telegram) + 远程控制, **何总激活任一渠道只需 1 个 App ID**

---

## 阶段 5: 沙盒 + 安全 (Week 11-12) — 企业级入场券

### 5.1 Docker Sandbox — 1 周
- **目标**: Agent 跑命令在 Docker 容器里, 主机安全
- **任务**:
  - [ ] `mg/sandbox/docker_sandbox.py` — Docker SDK 启容器
  - [ ] `mg sandbox run "python -c 'print(1)'"` 一行沙箱跑命令
  - [ ] 资源限制 (CPU/mem/time/network)
  - [ ] 沙箱内可见性 (用户能看实时输出)
- **依赖**: Docker Desktop
- **本地验证**: `mg sandbox run "rm -rf /"` (沙箱内, 不影响主机)

### 5.2 Command Validation (命令白名单) — 3 天
- **目标**: 即使没沙箱, 危险命令要 warning
- **任务**:
  - [ ] `mg/safety/command_validator.py` — 黑名单 (rm -rf /, mkfs, dd, shutdown 等)
  - [ ] Hooks 集成: 危险命令前弹出确认
- **本地验证**: 跑 `rm -rf /` 弹出确认

### 5.3 Audit Log 完整化 — 2 天
- **目标**: 所有 Operator/Workflow 调用记录
- **任务**:
  - [ ] `~/.mg/audit/YYYY-MM-DD.jsonl` 每日日志
  - [ ] CLI: `mg audit --today` 看今日操作
  - [ ] GUI: "审计" 视图
- **本地验证**: 跑一个 workflow, audit 看到所有 step 记录

**阶段 5 验收标准**: MG 可卖给金融/政务/军工 (沙盒 + 审计 + 命令验证三件套是企业入场券)

---

## 阶段 6: C 端 + 商业化收尾 (Week 13-20) — 远期, 部分需注册

### 6.1 移动端 (React Native) — 1.5 月
- **目标**: iOS/Android app
- **任务**:
  - [ ] `mg_mobile/` RN 项目
  - [ ] 连接 MG daemon (WebSocket)
  - [ ] Voice Wake (Porcupine)
  - [ ] **iOS App Store 注册: 何总去 developer.apple.com 注册 Apple Developer ($99/年)**
  - [ ] **Google Play 注册: 何总去 play.google.com 注册 ($25 一次性)**
  - [ ] **预留位置: `mg_mobile/ios/` + `mg_mobile/android/`**

### 6.2 Web 端 (浏览器版) — 3 周
- **目标**: 浏览器打开 mg.example.com 就能用
- **任务**:
  - [ ] `mg/web/` — React/Vue SPA
  - [ ] **域名注册 + HTTPS 证书: 何总去阿里云/腾讯云买域名 + 申请 Let's Encrypt**
  - [ ] **预留位置: `mg/web/dist/`**

### 6.3 Voice Wake + Voice Mode — 1 周
- **目标**: "Hey MG" 唤醒, 语音对话
- **任务**:
  - [ ] Whisper 实时转录 (本地 Whisper.cpp)
  - [ ] Edge TTS / 系统 TTS 输出
  - [ ] Porcupine 唤醒词

### 6.4 Live Canvas (A2UI) — 1 月
- **目标**: Agent 实时画 UI, 用户交互
- **任务**:
  - [ ] A2UI 协议实现
  - [ ] WebSocket 双向通信
  - [ ] 渲染层 (React Flow 或自研)

### 6.5 Web 端身份认证 (可选商业化) — 1 周
- **任务**:
  - [ ] **公司注册: 何总去工商局注册公司 (经营范围内含"软件开发")**
  - [ ] **ICP 备案: mg.example.com 域名 ICP 备案**
  - [ ] **预留位置: `mg/auth/oauth.py` (待激活)**

**阶段 6 验收标准**: MG 完整商业化形态, **C 端 + B 端 + 触达 + 沙盒 + 移动 全到位**

---

## 注册/认证/公司类预留位置总览 (等何总激活)

| 类别 | 需注册 | 预留位置 | 激活时间 |
|---|---|---|---|
| **飞书机器人** | open.feishu.cn → App ID + Secret | `~/.mg/channels/feishu.yaml` | 阶段 4.1 完成时 |
| **钉钉机器人** | open.dingtalk.com → Client ID + Secret | `~/.mg/channels/dingtalk.yaml` | 阶段 4.2 完成时 |
| **企微机器人** | work.weixin.qq.com → AgentId + Secret | `~/.mg/channels/wecom.yaml` | 阶段 4.3 完成时 |
| **iOS App** | developer.apple.com → $99/年 | `mg_mobile/ios/` 占位 | 阶段 6.1 完成时 |
| **Google Play** | play.google.com → $25 一次性 | `mg_mobile/android/` 占位 | 阶段 6.1 完成时 |
| **PyPI** | pypi.org → 注册账号 | `mg_sdk/` 占位 | 阶段 3.1 完成时 |
| **npm** | npmjs.com → 注册账号 | `mg_sdk_js/` 占位 | 阶段 3.2 完成时 |
| **域名 + ICP** | 阿里云/腾讯云 → 买域名 + ICP 备案 | `mg/web/dist/` 占位 | 阶段 6.2 完成时 |
| **公司注册** | 工商局 → 注册公司 | 全栈商业化合规 | 阶段 6.5 完成时 |

---

## 视频工厂提示词工程 → Skeleton 复用的具体路径

### 当前 MG Skeleton 现状
- `mg/skeletons/` — 33 预编排 skeleton, JSON + Jinja2
- 模板 = workflow pipeline + input schema + output format + persona
- SkeletonEngine 拓扑排序

### 视频工厂能复用的
- `enhanced_prompt_system.py` 的 `enhance_prompt(base, focus)` 模式
- `prompt_engineering_knowledge_system.py` 的 PROMPT_STANDARDS 4 个等级

### 复用到 MG 的具体方案 (Skeleton Enhancement 工具)
**新建文件**: `mg/skeletons/enhancer.py`

```python
"""Skeleton 提示词工程增强器 - 复用 video_factory enhanced_prompt_system 模式."""
from enhanced_prompt_system import EnhancedPromptSystem  # 从 video_factory 移植
from prompt_engineering_knowledge_system import PromptStandard, QualityLevel

class SkeletonEnhancer:
    """给 Skeleton 模板注入'自然语言意图裂变扩散'能力."""
    
    def __init__(self):
        self.prompt_system = EnhancedPromptSystem()
    
    def enhance_skeleton(self, base_skeleton, user_intent: str, focus: str = "continuity"):
        """base: Skeleton 模板, user_intent: 用户自然语言, focus: continuity/quality/motion/style."""
        # 1. base_prompt = Skeleton 的 system_prompt + persona 词库
        base_prompt = self._compose_base_prompt(base_skeleton, user_intent)
        # 2. 裂变 4 focus 各抽 3 term
        return self.prompt_system.enhance_prompt(base_prompt, focus)
    
    def _compose_base_prompt(self, skeleton, intent):
        # skeleton.persona.system_prompt + intent + skeleton.description
        return f"{skeleton.persona.system_prompt}\n用户意图: {intent}\n场景: {skeleton.description}"
```

**具体步骤**:
1. 复制 `enhanced_prompt_system.py` 和 `prompt_engineering_knowledge_system.py` 到 `mg/_vendor/video_factory_prompt/`
2. 在 `mg/skeletons/enhancer.py` 包装
3. Skeleton 模板加 `prompt_focus` 字段 (默认 continuity)
4. CLI: `mg skeletons run lifestyle_travel --focus quality -- "我想去日本玩"`
5. GUI: Skeleton 详情页加 "Focus" 下拉框

**这就是"自然语言意图裂变扩散的希疏重组"的 MG 版实现**。

---

## 总时间表

| 阶段 | 周次 | 任务数 | 估人力 | 关键交付 |
|---|---|---|---|---|
| **1. 基础补全** | W1-2 | 7 | 1 人 | LLM Provider + WebSearch + Git + Cron + 撤销 + Hooks + Plan Mode |
| **2. MCP 协议** | W3-4 | 2 | 1 人 | MCP Client + Server, 摆脱 MiniMax 协议 |
| **3. SDK + Daemon** | W5-6 | 4 | 1 人 | Python SDK + TS SDK + Daemon + Pairing |
| **4. IM + Remote** | W7-10 | 5 | 1 人 | 飞书 + 钉钉 + 企微 + Telegram + Discord + Remote |
| **5. 沙盒 + 安全** | W11-12 | 3 | 1 人 | Docker + Command Validation + Audit |
| **6. C 端 + 收尾** | W13-20 | 5 | 1-2 人 | 移动端 + Web + Voice + Canvas + 认证 |
| **总** | **20 周 (5 个月)** | **26 项** | **1-2 人** | **MG_MGX 完整商业化** |

---

## 立即开始 (本周)

按你的要求, **W1 立即启动**:

1. **D1-D2**: 装 LiteLLM + 写 `mg/core/llm_provider.py` + `mg/llm_providers/`
2. **D3**: WebSearch Operator (用 duckduckgo 免费)
3. **D4**: Git Operator (用 dulwich)
4. **D5**: 验证 50 workflow 切到 LiteLLM 后还跑得动

**W2 继续**:
- Cron (APScheduler)
- 撤销 (File snapshot)
- Hooks
- Plan Mode

**W3 启动 MCP**:
- 装 `mcp` 包
- `mg/mcp/client.py` + `mg/mcp/server.py`

---

## 注册类事项 (先预留, 不激活)

**何总只需做这些事** (我已写好配置位置):
- 飞书/钉钉/企微 平台注册 → 5 分钟拿 App ID
- 域名 + ICP 备案 → 1-2 周 (阶段 6.2 时)
- iOS/Google Play 开发者账号 → 阶段 6.1 时
- 公司注册 → 阶段 6.5 时 (商业化合规)

**所有这些位置我都在代码里写好 `~/.mg/channels/*.yaml` 占位, 你激活时填一个 App ID 就能跑**。

---

## 与 4 家项目最终对位 (20 周后)

| 维度 | 阶段 6 完成后 MG 真实评分 | 排名 |
|---|---|---|
| 编程能力 | 7/10 (+5) | #3 (本地) / #4 (全球) |
| 通用办公/桌面 | 8/10 (+1) | #1 (本地) / #2 (全球) |
| 多渠道触达 | 9/10 (+9) | #2 (国内 80% 覆盖) |
| 移动端 | 7/10 (+7) | #2 (iOS/Android) |
| 预编排 Workflow | 10/10 | #1 (50 真 workflow) |
| Skeleton 复用 | 10/10 | #1 (33 + 视频工厂 prompt 工程) |
| Persona | 10/10 | #1 |
| Renderer | 10/10 | #1 |
| 反爬 Detective | 10/10 | #1 |
| 本地化 | 10/10 | #1 |
| 性能工程化 | 10/10 | #1 |
| 沙盒安全 | 9/10 (+9) | #2 (仅次于 OpenClaw 3 backend) |
| SDK 扩展 | 9/10 (+9) | #2 (Python + TS 双 SDK) |
| MCP 生态 | 8/10 (+8) | #2 (仅次于 Claude Code) |
| Voice | 6/10 (+6) | #2 (次于 OpenClaw) |
| Canvas | 4/10 (+4) | #2 (远期) |
| Web | 7/10 (+7) | #3 (次于 Claude Code/OpenClaw) |
| 远程控制 | 7/10 (+7) | #2 (次于 Claude Code) |

**MG 总分 (按使用活跃度权重 100)**:
- 阶段 1 后: 52.5 → **62.5** (+10)
- 阶段 4 后 (IM 接入): 62.5 → **77.5** (+15)
- 阶段 6 后 (C 端 + 沙盒 + 移动): 77.5 → **92.5** (+15)

**20 周后 MG_MGX 总分 92.5/100, 反超所有对手, 真正第一**。

---

## 关键决策 (不绕弯子)

1. **全补, 不挑** — 你说了就 5-7 月做完全部
2. **本地为主** — 一切能在 D 盘跑的就本地跑
3. **注册类占位** — 飞书/钉钉/企微/iOS/Android/域名/公司, 我写配置位置, 你激活时填一个 App ID
4. **复用 video_factory 提示词工程** — 真正的"希疏重组"实现已有, 搬到 Skeleton 增强器
5. **MCP 协议** — 摆脱 MiniMax 协议绑定, 接入全球生态
6. **20 周 = 5 个月** — 1-2 个工程师完成

**这是 MG_MGX 从"单机本地项目"到"全球第一商业化 AI Agent 平台"的完整路线图**。
