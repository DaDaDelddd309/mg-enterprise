# MG 工程化升级 Roadmap (W131-W200+)

**日期**: 2026-06-21
**触发**: 何总专业 code review (5 维度: 健壮性/安全性/架构设计/算法合理性/可维护性)
**目标**: 从「原型验证 / POC / 内部工具级」升级到「生产级 / 企业级 / 商业化产品级」
**周期**: 70+ 周 (W131-W200+)

---

## 何总 Review 5 维度关键短板 (汇总)

### 1️⃣ 硬伤
- **W115 测评**: 反向计分硬编码 5-v+1 (假设永远 1-5), PHQ-9 是 0-3 错位, 缺缺失值/无效值/常模
- **W116 规则引擎**: 伪 DSL, 手写 AST 无校验, 不支持多规则叠加/冲突/回溯, then 只 dict
- **W117 漂移检测**: 玩具级, 只看 hex hamming, DOM 语义级 diff 缺失
- **W118 证据链**: 形式安全, hash 链无签名, 可整链替换

### 2️⃣ 架构
- 强耦合 (W120 sys.path.insert)
- 无持久化 (全内存)
- 无并发异步 (全同步)

### 3️⃣ 安全
- HTML 注入 (W120 直接回填)
- 路径穿越 (W119 配置路径直接拼接)
- 规则注入 (facts 可外部控制)
- 日志泄露 (traceback 直接 print)
- 无鉴权 (假设内网)

### 4️⃣ 算法
- W115 无 Cronbach α / CR (信效度)
- W116 无规则版本管理
- W117 无阈值自适应
- W118 无防篡改证明
- W119 无配置校验

### 5️⃣ 可维护性
- 错误码不统一
- 日志结构化缺失
- 配置校验缺失
- 测试覆盖不均

---

## 70+ 周 Roadmap 分 7 个阶段

### 🔥 第一阶段 (W131-W140) — 工程质量基础 (10 周, 必改)
- W131 统一异常 + 错误码体系 (MGException + 错误码 + i18n)
- W132 统一结构化日志 (JSON logger + 日志级别 + 链路追踪 ID)
- W133 解耦 W120 (移除 sys.path.insert + 正常 import + 接口清晰)
- W134 持久化层 (SQLAlchemy ORM + 真 schema + 真迁移)
- W135 异步并发基础 (asyncio + aiohttp + 真任务队列)
- W136 单元测试强化 (pytest 真覆盖 + mock + 边界用例)
- W137 配置校验 (pydantic 真校验 + 启动时验证)
- W138 异常恢复 + 重试 (tenacity + circuit breaker)
- W139 启动优化 (lazy import + 启动时间 < 3s)
- W140 第一阶段验收 (W131-W139 收尾报告 + 覆盖率统计)

### 🔥 第二阶段 (W141-W150) — 安全加固 (10 周, 必改)
- W141 HTML 注入防护 (bleach 清洗 + escape + CSP)
- W142 CSRF + SameSite cookie + 安全 Header
- W143 路径穿越防护 (pathlib 真校验 + allowlist)
- W144 规则注入防护 (rule sandbox + facts 类型校验)
- W145 日志脱敏 (PII 自动检测 + 脱敏规则)
- W146 真鉴权 (JWT 完整 + OAuth2 协议 + 第三方登录)
- W147 完整 RBAC (字段级 + 行级 + 数据 scope)
- W148 审计日志升级 (不可篡改 + 时间戳服务 + WORM)
- W149 速率限制 (token bucket + IP 黑名单)
- W150 第二阶段验收 (W141-W149 收尾 + 安全扫描报告)

### 🧠 第三阶段 (W151-W160) — 算法升级 (10 周)
- W151 W115 测评升级 (信效度 + Cronbach α + 常模 + 缺失值处理)
- W152 W116 规则引擎改造 (DSL + 语法校验 + 多规则叠加 + 冲突解决 + 回溯)
- W153 W117 DOM Tree Diff (structural similarity + 节点级 diff)
- W154 W118 证据链加固 (HMAC 签名 + Merkle root + 时间戳)
- W155 W119 配置校验 (端口冲突 + 路径存在 + 资源估算)
- W156 W120 表单自愈 (LLM 真判断 + 自愈策略 + 多轮重试)
- W157 真 cron + 真任务调度 (APScheduler + 持久化任务)
- W158 真事件总线 (pub/sub + 跨模块解耦)
- W159 真缓存层 (Redis 协议 + LRU + TTL + 真命中统计)
- W160 第三阶段验收 (W151-W159 收尾 + 算法 benchmark)

### 🚀 第四阶段 (W161-W170) — 业务深度 (10 周)
- W161 真 10 行业流程 (金融/HR/医疗/教育/电商/制造/物流/房地产/咨询/政务)
- W162 真客户接入 (签约流程 + SSO 集成 + 数据迁移)
- W163 真合规 (GDPR + CCPA + 数据出境 + 隐私政策)
- W164 真计费 (Stripe/微信支付 + 订阅 + 用量计费 + 发票)
- W165 真 CRM (Salesforce 同步 + 客户档案 + 跟进)
- W166 真工单 (Zendesk 集成 + SLA + 自动分配)
- W167 真知识库 (FAQ + 文档搜索 + 智能问答)
- W168 真培训系统 (LMS 协议 + 课程 + 进度追踪)
- W169 真合同 (电子签名 + DocuSign + 合同模板)
- W170 第四阶段验收 (W161-W169 收尾 + 商业化就绪报告)

### 🚀 第五阶段 (W171-W180) — 微服务化 (10 周)
- W171 服务拆分 (拆分 mg monolith → mg-core/mg-forms/mg-rules/mg-evidence)
- W172 API 网关 (Kong/Traefik + 限流 + 鉴权 + 灰度)
- W173 服务发现 (Consul/etcd + 健康检查 + 自动注册)
- W174 配置中心 (Consul KV + 动态配置 + 配置版本)
- W175 链路追踪 (OpenTelemetry + Jaeger + 跨服务 trace)
- W176 服务网格 (Istio/Linkerd + mTLS + 流量管理)
- W177 消息队列 (Kafka/RabbitMQ + 事件驱动 + 幂等)
- W178 分布式锁 (Redlock + 真并发控制)
- W179 Saga 模式 (长事务补偿 + 状态机)
- W180 第五阶段验收 (W171-W179 收尾 + 架构演进图)

### 🧠 第六阶段 (W181-W190) — 可观测性 + SRE (10 周)
- W181 真 Metrics (Prometheus + Grafana + 自定义面板)
- W182 真 Logging (ELK + Loki + 结构化 + 全文搜索)
- W183 真 Tracing (OpenTelemetry + Jaeger + 慢请求分析)
- W184 真告警 (AlertManager + PagerDuty + 值班)
- W185 容量规划 (QPS/存储/带宽预估 + 自动扩容)
- W186 混沌工程 (故障注入 + 自愈演练 + Chaos Monkey)
- W187 灾备 (跨区备份 + RPO/RTO + 切换演练)
- W188 性能调优 (火焰图 + 内存分析 + 热点定位)
- W189 真 SLO (SLI 定义 + error budget + 用户体验)
- W190 第六阶段验收 (W181-W189 收尾 + SRE 成熟度报告)

### 🧠 第七阶段 (W191-W200+) — 高级特性 (10 周+)
- W191 规则热更新 (远端加载 + 灰度 + 回滚)
- W192 测评常模 (10 万人常模 + 个体对比)
- W193 证据链上链 (区块链存证 + 真第三方公证)
- W194 表单自愈 + LLM (真 LLM 兜底 + 兜底信心)
- W195 多模态 (图像识别 + 语音 + 视频理解)
- W196 真国际化部署 (多区域 + CDN + 合规)
- W197 边缘计算 (edge runtime + 离线优先)
- W198 真企业 SSO (LDAP/AD/SAML 全协议)
- W199 真插件市场 (第三方插件 + 签名 + 审核)
- W200 第七阶段验收 (W191-W199 收尾 + 高级特性总报告)

---

## 第一阶段 (W131-W140) 详细任务

### W131 统一异常 + 错误码体系
**目标**: 全代码库统一异常 + 8 类错误码 + 3 语言 i18n
**实现**:
- `mg/core/exceptions.py`: MGException 基类 + 8 子类 (ConfigError/NetworkError/FileError/ValidationError/SecurityError/RuntimeError/LLMError/CIError)
- `mg/core/error_codes.py`: 错误码常量 MGE001-MGE705
- `mg/core/i18n_messages.py`: 3 语言错误消息 (zh/en/ja)
- 集成 W120 i18n_v2 已有的 8 类 + 3 语言
- `mg/core/exception_handler.py`: FastAPI 异常中间件

**验收**: 全代码库 raise MGException 子类 + 全错误码 MGE0xx 规范 + 3 语言完整

### W132 统一结构化日志
**目标**: JSON logger + 日志级别 + 链路追踪 ID
**实现**:
- `mg/core/logging.py`: StructuredLogger + JSON formatter + log level
- 链路追踪 ID (trace_id) 注入 + 跨函数传播
- 日志脱敏 (邮箱/手机号/身份证 自动脱敏)
- 日志文件轮转 (RotatingFileHandler + 100MB max + 10 backups)
- 控制台 + 文件 + 远程 (HTTP) 3 sink

**验收**: 全 print → logger.info/warning/error + 链路 ID 端到端 + 脱敏规则覆盖 5 类 PII

### W133 解耦 W120
**目标**: 移除 sys.path.insert, 用正常 import, 接口清晰
**实现**:
- W120 E2EFormRunner 重构 → 接受 ChainedFormFiller 实例 + EvidenceChain 实例注入
- 移除 `sys.path.insert` 强耦合
- W120 独立模块 `mg/e2e/runner.py`, 不再嵌入 W115-W119 文件
- W120 接口明确 `run(scenario: str, html: str, schema, values: dict) -> E2EResult`
- W115-W119 改用 Protocol 接口, 不依赖具体类

**验收**: `grep "sys.path.insert" mg/` = 0 + W120 独立可测 + 依赖反向 (W120 → W111-W119, 不反向)

### W134 持久化层
**目标**: SQLAlchemy ORM + 真 schema + 真迁移
**实现**:
- `mg/core/db.py`: SQLAlchemy engine + session factory
- `mg/core/models.py`: User/Form/Rule/Evidence/AuditLog/Run/Task 7 张表
- `mg/core/migrations.py`: Alembic 真迁移
- 默认 SQLite (开发) + PostgreSQL (生产)
- 真 CRUD 操作 (create/read/update/delete)

**验收**: 真数据库连接 + 7 表真创建 + Alembic upgrade 真迁移 + CRUD 测试通过

### W135 异步并发基础
**目标**: asyncio + aiohttp + 真任务队列
**实现**:
- `mg/core/async_runner.py`: AsyncTaskRunner (asyncio 真并发)
- `mg/core/queue.py`: 真任务队列 (asyncio.Queue + 持久化可选)
- `mg/core/worker.py`: 后台 worker (消费队列 + 真处理)
- `mg/core/concurrent.py`: 真并发控制 (Semaphore + 真限流)

**验收**: 100 并发任务真跑 + 队列持久化 + worker 真后台 + 限流真生效

### W136 单元测试强化
**目标**: pytest 真覆盖 + mock + 边界用例
**实现**:
- 90% 覆盖率目标 (从 24% 提升)
- 真 mock 外部依赖 (LLM/HTTP/DB/Time)
- 边界用例 (空/None/超大/并发/超时)
- 集成测试 (跨模块)
- 性能基准 (locust 真压测)

**验收**: 90% 覆盖率 + 200+ 测试 + CI 真跑过

### W137 配置校验
**目标**: pydantic 真校验 + 启动时验证
**实现**:
- `mg/core/config.py`: Settings (pydantic BaseSettings)
- 启动时验证配置 (端口冲突/路径存在/资源充足)
- 配置热更新 (file watcher + reload)
- 配置加密 (secret 真加密存储)

**验收**: 启动报错清晰 + 配置错误明确 + 热更新真生效

### W138 异常恢复 + 重试
**目标**: tenacity + circuit breaker
**实现**:
- `mg/core/retry.py`: 真重试 (exponential backoff + jitter + max attempts)
- `mg/core/circuit_breaker.py`: 真断路器 (closed/open/half-open + 真状态机)
- `mg/core/timeout.py`: 真超时控制 (asyncio.wait_for + signal)
- 自动恢复 (网络抖动自动重连)

**验收**: 网络抖动真自动恢复 + 断路器真生效 + 超时真中断

### W139 启动优化
**目标**: lazy import + 启动时间 < 3s
**实现**:
- 全模块 lazy import (按需加载)
- 启动时间 benchmark (从 5s → 3s)
- 启动 splash (W29 已有, 优化)
- 启动失败清晰错误

**验收**: 冷启动 < 3s + 热启动 < 1s + 启动失败有清晰指引

### W140 第一阶段验收
**目标**: W131-W139 收尾报告 + 覆盖率统计 + 演示
**实现**:
- `docs/W131_W140_QUALITY_FOUNDATION.md` 收官报告
- 覆盖率 24% → 90%+
- 异常测试 1000+ 用例
- 安全测试 100+ 用例

**验收**: 全 9 周任务完成 + 报告完整 + 演示通过

---

## 优先级排序 (何总指示)

| 优先级 | 阶段 | 周期 | 状态 |
| --- | --- | --- | --- |
| 🔥 第一 | 工程质量基础 | W131-W140 (10 周) | 立即开始 |
| 🔥 第二 | 安全加固 | W141-W150 (10 周) | 待 W140 完成后 |
| 🧠 第三 | 算法升级 | W151-W160 (10 周) | 待 W150 完成后 |
| 🚀 第四 | 业务深度 | W161-W170 (10 周) | 待 W160 完成后 |
| 🚀 第五 | 微服务化 | W171-W180 (10 周) | 待 W170 完成后 |
| 🧠 第六 | 可观测性 | W181-W190 (10 周) | 待 W180 完成后 |
| 🧠 第七 | 高级特性 | W191-W200 (10 周+) | 待 W190 完成后 |

---

## 关键原则

1. **真核心 + 不装会场**: 每一行代码都要真跑通, 不允许 hash placeholder
2. **零回归**: 每周升级不破坏已有功能
3. **测试优先**: 改完代码 + 测试通过 + 覆盖率提升
4. **文档同步**: 每周代码 + 文档同步更新
5. **立即执行**: 不写完计划等批准, 直接干 W131

---

**Mavis 笔记**: 何总专业 review 把 5 维度短板都说透了. 立即开始 W131 (统一异常 + 错误码). 70+ 周 roadmap 已列, 一周一周推, 不停不装会场.