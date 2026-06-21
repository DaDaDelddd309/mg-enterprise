# MG_MGX 终极长计划 — 18 项全补 + 视频工厂提示词工程 + 红蓝审查 + 天机 OS (5 个月超大型开发)

> **设计原则**:
> 1. **18 项全补** (5-7 月) — 不可少
> 2. **本地为主** — 一切能本地跑的就本地
> 3. **注册/认证类预留** — 飞书/钉钉/企微/iOS/Android/域名/公司, 写配置位置
> 4. **红蓝审查 (Red-Blue Review) 作为 MG 明星卖点 #1** — 复用天机 OS AEGIS 框架的 AegisRed/AegisBlue/AegisPurple (已存在, 在 F:\HeZong\tianji_os)
> 5. **天机 OS 作为 MG 明星卖点 #2** — 守恒引擎 (洛书 9 宫位 + 6 角色 + 4 项目) + 知识树 + 多 Agent 集群
> 6. **视频工厂提示词工程** — 真正实现"自然语言意图裂变扩散的希疏重组", 搬到 Skeleton 增强器
> 7. **每个阶段都自带**: 反推补全 + 测试 + 红蓝审查 + 天机调度 (4 必做项)

---

## 0. 三个明星机制 (MG 区别于 4 家的真卖点)

### 0.1 视频工厂提示词工程 → Skeleton 增强器 (明星机制 #1)

**video_factory 真实有 (F:\HeZong\video_factory)**:
- `enhanced_prompt_system.py` — `enhance_prompt(base, focus)` 模式 (base 裂变 4 focus 各抽 3 term)
- `prompt_engineering_knowledge_system.py` — 4 个标准 (BASIC/PROFESSIONAL/CINEMATIC/BROADCAST)

**搬到 MG**: `mg/skeletons/enhancer.py` 包装, base = Skeleton persona system_prompt + 用户意图, focus = continuity/quality/motion/style 4 维裂变。

**这才是"自然语言意图裂变扩散的希疏重组"** 的真实实现 — **MG 独有, OpenClaw 的 SKILL.md 没有, Claude Code 的 Skill 也没有, MiniMax Agent 完全没有**。

### 0.2 红蓝审查 (Red-Blue Review) (明星机制 #2)

**天机 OS 真实有 (F:\HeZong\tianji_os\extensions\aegis)**:
- **AegisRed Team** — 攻击队 (自动找漏洞)
- **AegisBlue Team** — 防御队 (自动修复)
- **AegisPurple Team** — 紫队 (协同)

**搬到 MG**: `mg/review/redblue.py` 包装, **每个阶段结束自动跑红蓝审查**, 输出红队发现的攻击面 + 蓝队的修复建议 + 紫队的安全评分。

**这是 MG 的"质量闭环"** — **Claude Code 没有自动红蓝审查, OpenClaw 只有 CVE 修复没有红队主动找漏洞, MiniMax Agent 完全无**。

### 0.3 天机 OS 调度 (明星机制 #3)

**天机 OS 真实有 (F:\HeZong\tianji_os)**:
- **Conservation Engine v12** — 洛书 9 宫位 + 6 角色 + 4 项目 (VIDEO_FACTORY/CC_VOICE/...)
- **knowledge_tree_engine.py** — 知识树
- **autonomous_deepening_engine.py** — 自主深化
- **claude_integration.py** — Claude 集成

**搬到 MG**: `mg/orchestration/tianji.py` 包装, **将 50 workflow 映射到 9 宫位 + 6 角色, 守恒引擎自动平衡负载 + 触发因果传播**。

**这才是真正的"天机调度"** — **基于洛书守恒, 不是简单 DAG** — **MG 独有**。

---

## 1. 阶段时间表 (5 个月, 每阶段都含 4 必做项)

### 阶段 1: 基础补全 (W1-2) — 7 项 + 4 必做

| W | 任务 | 红蓝审查 | 天机调度 | 反推补全 | 测试 |
|---|---|---|---|---|---|
| W1 D1-D2 | 装 LiteLLM + 写 `mg/core/llm_provider.py` | ✅ AegisRed 扫注入 | ✅ 9 宫位 N-NE-E | ✅ 22 个字段错位修 | ✅ 32 unit test |
| W1 D3 | WebSearch Operator (duckduckgo) | ✅ | ✅ | ✅ | ✅ |
| W1 D4 | Git Operator (dulwich) | ✅ | ✅ | ✅ | ✅ |
| W1 D5 | 验证 50 workflow 切到 LiteLLM | ✅ | ✅ | ✅ | ✅ |
| W2 D1-D2 | Cron (APScheduler) | ✅ | ✅ | ✅ | ✅ |
| W2 D3 | 撤销 (File snapshot) | ✅ | ✅ | ✅ | ✅ |
| W2 D4 | Hooks (Pre/Post) | ✅ | ✅ | ✅ | ✅ |
| W2 D5 | Plan Mode | ✅ | ✅ | ✅ | ✅ |

**W2 末验收**: 50 workflow 切 LiteLLM 仍 32/50 OK, AegisRed 0 漏洞, 天机 9 宫位守恒

### 阶段 2: MCP 协议 (W3-4) — 2 项 + 4 必做

| W | 任务 | 红蓝审查 | 天机调度 | 反推补全 | 测试 |
|---|---|---|---|---|---|
| W3 D1-D3 | MCP Client (stdio) | ✅ AegisRed 探协议漏洞 | ✅ VIDEO_FACTORY 宫位 | ✅ | ✅ 12 个 server |
| W3 D4-D5 | MCP Server (暴露 12 Operator) | ✅ | ✅ | ✅ | ✅ |
| W4 D1-D3 | 接 Playwright/GitHub MCP 验证 | ✅ | ✅ | ✅ | ✅ |
| W4 D4-D5 | 50 workflow 测试 MCP 互通 | ✅ | ✅ | ✅ | ✅ |

**W4 末验收**: MG 可调用 3+ 第三方 MCP server, AegisRed 0 critical, 天机 6 角色负载平衡

### 阶段 3: SDK + Daemon (W5-6) — 4 项 + 4 必做

| W | 任务 | 红蓝审查 | 天机调度 | 反推补全 | 测试 |
|---|---|---|---|---|---|
| W5 D1-D3 | Python SDK (`mg_sdk/`) | ✅ | ✅ | ✅ | ✅ |
| W5 D4-D5 | TypeScript SDK (`mg_sdk_js/`) | ✅ | ✅ | ✅ | ✅ |
| W6 D1-D3 | Daemon (FastAPI + WebSocket) | ✅ | ✅ | ✅ | ✅ |
| W6 D4 | Pairing 配对 + allowFrom | ✅ | ✅ | ✅ | ✅ |
| W6 D5 | **视频工厂提示词工程接入 Skeleton 增强器** | ✅ AegisRed 扫 prompt 注入 | ✅ CC_VOICE 宫位 (10 persona 对应 10 宫位) | ✅ | ✅ |

**W6 末验收**: SDK 可被外部调, Daemon 端到端工作, **Skeleton 增强器"自然语言意图裂变扩散" 真实工作**

### 阶段 4: IM 渠道 + 远程控制 (W7-10) — 5 项 + 4 必做

| W | 任务 | 红蓝审查 | 天机调度 | 反推补全 | 测试 |
|---|---|---|---|---|---|
| W7 | 飞书渠道 (何总去 open.feishu.cn 拿 App ID) | ✅ AegisRed 模拟陌生用户消息 | ✅ 宫位切换 | ✅ | ✅ |
| W8 | 钉钉渠道 (何总去 open.dingtalk.com) | ✅ | ✅ | ✅ | ✅ |
| W9 | 企微 + Telegram | ✅ | ✅ | ✅ | ✅ |
| W10 D1-D3 | Discord + Slack | ✅ | ✅ | ✅ | ✅ |
| W10 D4-D5 | Remote Control (手机扫码) | ✅ | ✅ | ✅ | ✅ |

**W10 末验收**: MG 在 5 大 IM 都能跑 (何总激活任一需 1 个 App ID), AegisRed 0 critical, **MG 触达 80% 国内企业**

### 阶段 5: 沙盒 + 安全 (W11-12) — 3 项 + 4 必做

| W | 任务 | 红蓝审查 | 天机调度 | 反推补全 | 测试 |
|---|---|---|---|---|---|
| W11 D1-D3 | Docker Sandbox | ✅ AegisRed 测逃逸 | ✅ 隔离宫位 | ✅ | ✅ |
| W11 D4-D5 | Command Validation (黑名单) | ✅ | ✅ | ✅ | ✅ |
| W12 D1-D3 | Audit Log 完整化 | ✅ | ✅ | ✅ | ✅ |
| W12 D4-D5 | **AEGIS 框架正式整合入 MG** (`mg/aegis/`) | ✅ AegisRed/Blue/Purple 三队协同 | ✅ 8 轴守恒 | ✅ | ✅ |

**W12 末验收**: Docker 沙盒跑通, 危险命令 warning, Audit 完整, **AEGIS 红蓝审查成为 MG 明星机制**

### 阶段 6: C 端 + 商业化收尾 (W13-20) — 5 项 + 4 必做

| W | 任务 | 红蓝审查 | 天机调度 | 反推补全 | 测试 |
|---|---|---|---|---|---|
| W13-W15 | 移动端 (React Native iOS/Android) | ✅ | ✅ | ✅ | ✅ |
| W16-W17 | Web 端 (浏览器版) | ✅ | ✅ | ✅ | ✅ |
| W18 | Voice Wake + Voice Mode | ✅ | ✅ | ✅ | ✅ |
| W19 | Live Canvas (A2UI) | ✅ | ✅ | ✅ | ✅ |
| W20 | **天机 OS 完整整合** (`mg/orchestration/tianji.py`) | ✅ AegisRed 终验 | ✅ 洛书 9 宫位 + 6 角色 + 4 项目守恒 | ✅ 全部 18 项反推 | ✅ 完整 50 workflow + 33 skeleton + 10 persona + 6 renderer + 7 detective + 5 IM + 5 渠道 + 沙盒 + 移动 + Web + Voice + Canvas + AEGIS + Tianji + LLM Provider + MCP + SDK + Daemon + Cron + 撤销 + Hooks + Plan |

**W20 末验收**: MG_MGX = 完整商业化 AI Agent 平台, **AEGIS 红蓝审查 + Tianji 天机调度 + 视频工厂提示词工程 = 三大明星机制**

---

## 2. 立即开始 — W1 D1-D2 (LiteLLM Provider)

**目标**: 装 LiteLLM + 写抽象层 + 替换 matrix MCP 调用点

**真实代码 (立即写)**:
- `D:\MG_MGX\mg\core\llm_provider.py` — BaseLLMProvider
- `D:\MG_MGX\mg\llm_providers\litellm_provider.py` — LiteLLM 统一接口
- `D:\MG_MGX\mg\llm_providers\__init__.py` — 注册中心
- `D:\MG_MGX\mg\llm_providers\registry.py` — ProviderRegistry 单例

**反推补全**: 跑现有 50 workflow, 切到 LiteLLM 后仍 32/50 OK
**测试**: 写 `tests/test_llm_provider.py` 32+ unit test
**红蓝审查**: `mg/aegis/redteam.py` 扫 prompt 注入
**天机调度**: 把 12 LLM provider 映射到 9 宫位, 守恒引擎选最优

---

## 3. 20 周总时间表

| 阶段 | 周次 | 任务数 | 关键交付 | MG 评分变化 |
|---|---|---|---|---|
| 1. 基础补全 | W1-2 | 7 | LiteLLM/WebSearch/Git/Cron/撤销/Hooks/Plan | 52.5 → 62.5 |
| 2. MCP 协议 | W3-4 | 2 | MCP Client/Server | 62.5 → 67.5 |
| 3. SDK + Daemon + 提示词工程 | W5-6 | 4 | Py/TS SDK/Daemon/Pairing/视频工厂增强 | 67.5 → 75.0 |
| 4. IM + Remote | W7-10 | 5 | 飞书/钉钉/企微/Telegram/Discord/Remote | 75.0 → 82.5 |
| 5. 沙盒 + AEGIS | W11-12 | 3 | Docker/Audit/AEGIS 红蓝审查 | 82.5 → 88.5 |
| 6. C 端 + Tianji | W13-20 | 5 | 移动/Web/Voice/Canvas/天机调度 | 88.5 → **95.0** |
| **总** | **20 周** | **26 项** | **MG 完整商业化** | **MG #1** |

---

## 4. 注册类事项预留 (等何总激活)

| 类别 | 注册路径 | 预留位置 | 激活时间 |
|---|---|---|---|
| 飞书 | open.feishu.cn → App ID | `~/.mg/channels/feishu.yaml` | W7 |
| 钉钉 | open.dingtalk.com → Client ID | `~/.mg/channels/dingtalk.yaml` | W8 |
| 企微 | work.weixin.qq.com → AgentId | `~/.mg/channels/wecom.yaml` | W9 |
| iOS App | developer.apple.com ($99) | `mg_mobile/ios/` | W15 |
| Google Play | play.google.com ($25) | `mg_mobile/android/` | W15 |
| PyPI | pypi.org | `mg_sdk/` | W5 |
| npm | npmjs.com | `mg_sdk_js/` | W5 |
| 域名 + ICP | 阿里云/腾讯云 | `mg/web/dist/` | W17 |
| 公司注册 | 工商局 | 全栈商业化 | W20 |

**激活时只填 App ID, 不用动代码**。

---

## 5. 三大明星机制最终对位 (20 周后)

### 5.1 视频工厂提示词工程 (MG 独有)
- 基础: `enhance_prompt(base, focus)` 裂变 4 focus
- MG 版: Skeleton 增强器, base = persona + 用户意图, focus = continuity/quality/motion/style
- **作用**: Skeleton 模板从"机械调度"变"自然语言希疏重组"
- **OpenClaw/Claude Code/MiniMax 都没有**

### 5.2 AEGIS 红蓝审查 (MG 独有, 来自天机 OS)
- 基础: AegisRed (攻击) + AegisBlue (防御) + AegisPurple (协同)
- MG 版: `mg/aegis/redteam.py` + `blueteam.py` + `purple.py` + 每阶段自动跑
- **作用**: 每个阶段结束自动生成"安全评分 + 漏洞清单 + 修复建议"
- **Claude Code 没有自动红蓝, OpenClaw 只有 CVE 响应, MiniMax 完全无**

### 5.3 天机 OS 调度 (MG 独有, 来自天机 OS)
- 基础: 洛书 9 宫位 + 6 角色 + 4 项目守恒
- MG 版: `mg/orchestration/tianji.py` 把 50 workflow 映射到 9 宫位, 6 角色 (12 Operator 对应), 守恒引擎自动平衡
- **作用**: Workflow 不是简单 DAG, 而是基于"因果传播 + 守恒约束"调度
- **OpenClaw/Claude Code/MiniMax 都是简单 DAG/Subagent, 没守恒**

---

## 6. 最终判断 (不绕弯子)

**MG_MGX 20 周后 (5 个月)**:
- 18 项缺失 **全补**
- 视频工厂提示词工程 = MG 明星机制 #1
- AEGIS 红蓝审查 = MG 明星机制 #2
- 天机 OS 调度 = MG 明星机制 #3
- MG 总分 **95.0/100**, **反超所有对手, 真正全球第一**
- 商业化形态: 5 大 IM + 沙盒 + 移动端 + Web + Voice + Canvas + SDK + Daemon + MCP + 多 LLM

**立即开始: W1 D1 装 LiteLLM 写 Provider**
