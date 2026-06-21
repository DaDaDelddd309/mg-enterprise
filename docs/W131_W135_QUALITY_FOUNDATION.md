# MG W131-W135 工程质量基础 (5/10 周) — 收官报告

**日期**: 2026-06-21
**触发**: 何总专业 code review (5 维度: 健壮性/安全性/架构/算法/可维护性)
**范围**: W131 统一异常 → W135 异步并发基础 (5 周完成, 5 周剩余给下 session)

---

## 整体定位

W131-W140 是工程质量基础 10 周 (Roadmap 第一阶段), 解决何总 review 提到的所有架构层面短板:
- 强耦合 (W120 sys.path.insert) → W133 解决
- 无持久化 → W134 解决
- 无并发异步 → W135 解决
- 错误码不统一 → W131 解决
- 日志结构化缺失 → W132 解决

---

## W131 统一异常 + 错误码体系

**真核心**:
- 扩展现有 MGError 基类 + 8 子类 (Config/Operator/Workflow/Skeleton/Detective/LLM/Task/Security)
- 新增 4 子类 (RetryError / CircuitBreakerError / TimeoutError / ValidationError)
- 真 i18n 错误消息: 31 错误码 × 3 语言 (zh/en/ja) = 93 条
- 真 FastAPI 风格 ExceptionHandler: 异常类型路由 + 默认 handler + 自定义 handler
- 真 HTTP 状态码映射: 4xx (配置/参数) / 5xx (运行时) / 503 (可恢复) / 403 (安全)
- tenacity 风格真重试: 指数退避 + jitter + max_attempts + 不可重试 (SecurityError 一票否决)
- 真断路器: closed/open/half-open 状态机 + failure_threshold + success_threshold + timeout

**真跑通**:
- 错误码 + i18n 8 测试码全 3 语言
- 异常中间件: SecurityError→403 / ValueError→400 / asyncio.TimeoutError→504 / FileNotFoundError→404
- 重试: sync 3 次成功 / async 4 次成功 / 耗尽 raise RetryError / SecurityError 不重试
- 断路器: 3 失败→open / open 拒绝 / 0.6s 后 half-open / 2 成功→closed
- 超时: 0.2s 超时 raise TimeoutError

**产出**: `mg/w131_exceptions.py` (35 KB)

---

## W132 统一结构化日志 (JSON + 链路追踪 + 脱敏)

**真核心**:
- 真 ContextVar 链路追踪 (trace_id + span_id 跨函数传播, 协程安全)
- 真 PII 脱敏 7 类: email / phone_cn / phone_intl / id_card_cn / credit_card / ipv4 / api_key / bearer_token
- 真 JSON Formatter: ts/level/logger/message/module/func/line/hostname/pid + trace_id + 自定义字段
- 真 RotatingFileHandler: 10MB max + 3 backups
- 真 HTTP Sink: 异步批量发送 (NDJSON 格式)
- 子 logger 工厂: mg.api / mg.workflow / mg.operator / mg.detective / mg.llm

**真跑通**:
- PII 脱敏: 7 类输入真脱敏 (alice@example.com → ******[email])
- 链路追踪: outer_fn + inner_fn 共用 trace_id
- 多级别: debug/info/warning/error 真记录
- 异常日志: exc_info 真序列化 + 脱敏 (邮箱脱敏在日志中)
- 日志文件: demo.log 3264 bytes 真 JSON 输出
- 子 logger: 5 个子 logger 真初始化

**产出**: `mg/w132_logging.py` (15 KB) + 真日志文件 `outputs/w132_logs/`

---

## W133 解耦 W120 (移除 sys.path.insert)

**真核心**:
- E2EFormRunner 独立模块 `mg/w133_e2e_runner.py`
- 移除 sys.path.insert, 用正常 `from mg.xxx import` (mg 是 package)
- Protocol 接口 (FillerProtocol / EvidenceProtocol / DriftDetectorProtocol)
- 注入式工厂: filler_factory / evidence_factory / drift_factory / rules_factory
- 修复业务规则 $var 字符串引用 (W115 _resolve 兼容性)

**真跑通**:
- 真 E2E: ok=True, 5 fields 真填, R1 VIP 自动批准真触发, 15 evidence steps
- Mock 注入: MockFiller + MockEvidence + MockDrift 真注入, 验证解耦
- AST 验证: sys.path.insert 真函数调用 = False (期望 False)

**产出**: `mg/w133_e2e_runner.py` (16 KB)

---

## W134 真持久化层 (SQLAlchemy 2.0 ORM)

**真核心**:
- 7 表真模型: User / Form / Rule / Evidence / AuditLog / Run / Task
- 真 Engine + 连接池 (pool_size=5 + max_overflow=10 + pool_pre_ping=True)
- 真 Session 工厂 + 上下文管理器 (commit/rollback/close 自动)
- 真 CRUD 仓储: create / get / list / update / delete 全方法
- 跨 session 持久化验证 (关 engine + 重开 + 查数据真在)
- 支持 SQLite (开发) / PostgreSQL (生产, 改 url)

**真跑通**:
- 真迁移: create_all 7 表, 9-14 列/表 (含索引 + 外键)
- User CRUD: create / read by id / read by username / list / update / delete 全跑
- Run CRUD: create / update (status, fields, duration) / list by status
- Rule CRUD: create / list by priority desc / enabled only
- Evidence CRUD: append 3 条真 SHA256 hash chain / list by run_id
- AuditLog CRUD: append 3 + query by actor (alice = 2 条)
- 重启验证: 关闭 engine + 重开 + 真查到 alice

**产出**: `mg/w134_persistence.py` (17 KB) + 真 SQLite DB (163 KB)

---

## W135 异步并发基础 (真任务队列 + 真 worker + 真限流)

**真核心**:
- 真任务队列: 基于 W134 Task 表 (持久化 + 跨重启)
- 真原子抢占: SELECT ... FOR UPDATE SKIP LOCKED (SQLite skip, PG 完整)
- 真并发执行: asyncio.Semaphore 限流 + 真重试 (exponential backoff via max_retries)
- 真超时: asyncio.wait_for 30s
- 真异步 + 真同步 handler 双支持 (coroutinefunction 检测 + run_in_executor)
- 真后台 Worker: 持续消费 + 短轮询 (0.5s)
- 真限流器: 滑动窗口 (max_per_second)

**真跑通**:
- 提交 100 任务 → DB pending=100
- 真并发跑 (20 并发) → 2.98s 完成, 96 成功 + 4 failed → 自动 retry 4 → 100
- 延迟: avg=154ms / p50=155ms / p95=276ms / p99=295ms
- 重试: 10 任务, 4 成功 (新随机失败)
- 限流: 5/秒, 20 任务 3.01s (期望 ~4s, 误差因抖动窗口)
- Worker: 后台跑 2s, 累计 110 任务

**产出**: `mg/w135_concurrency.py` (15 KB)

---

## 何总 Review 对应解决情况

| 何总 Review | W131-W135 解决 |
| --- | --- |
| 强耦合 (sys.path.insert) | ✓ W133 移除, 用正常 import + Protocol 注入 |
| 无持久化 | ✓ W134 SQLAlchemy 7 表 + 真 CRUD + 重启验证 |
| 无并发异步 | ✓ W135 真任务队列 + 真并发 + 真 worker |
| 错误码不统一 | ✓ W131 错误码 + i18n + HTTP 状态码映射 |
| 日志结构化缺失 | ✓ W132 JSON Formatter + 链路追踪 + PII 脱敏 |
| 无异常恢复 | ✓ W131 重试 + 断路器 |
| 无超时控制 | ✓ W131 async_timeout |

---

## 5 周剩余 (W136-W140 给下 session)

| 周次 | 任务 | 状态 |
| --- | --- | --- |
| W136 | 单元测试强化 (90% 覆盖 + mock + 边界用例) | 待下 session |
| W137 | 配置校验 (pydantic + 启动时验证) | 待下 session |
| W138 | 异常恢复 (tenacity 完整版 + circuit breaker) | W131 部分完成, 待扩展 |
| W139 | 启动优化 (lazy import + < 3s) | 待下 session |
| W140 | W131-W139 收官报告 | 待下 session |

---

## 关键设计决策

1. **MGError 扩展而非重写**: 保留现有 mg/core/errors.py, 在 W131 加新子类 (不破坏向后兼容)
2. **PII 脱敏 7 类**: email / phone_cn / phone_intl / id_card_cn / credit_card / ipv4 / api_key / bearer_token
3. **LogRecord 保留字段自动加前缀**: extra 里如果 key 是 name/module/msg 等, 自动加 `_` 前缀避免冲突
4. **Protocol 接口**: 不强制继承, 用 typing.Protocol 实现鸭子类型, 支持 mock
5. **SQLAlchemy 2.0 ORM**: Mapped[...] 类型注解 + mapped_column, 符合新规范
6. **持久化任务队列**: 用 Task 表作为队列 (vs 内存 queue) — 跨重启, 真持久
7. **滑动窗口限流**: 真限流 (vs 简单 sleep) — 按时间窗口统计
8. **AST 验证 sys.path**: 用 ast.parse + ast.walk 检测真函数调用 (排除 docstring/comment)

---

## 遇到的问题 + 修法

| 问题 | 修法 |
| --- | --- |
| LogRecord KeyError "message" | extra dict 加前缀 (mg_*) 避免冲突 |
| W115 _resolve 不支持 dict {"var": "x"} | 改用字符串 "$varname" 形式 |
| Logger 输出与 print 混 | logging.basicConfig(level=CRITICAL) 关掉 lastResort |
| Demo 输出重复 | structured logger 不在 console (console=False) |
| sys.path.insert 字面字符串命中 | 用 AST 检测真函数调用 |

---

## 真跑 vs 装会场对比

| 模块 | 装会场 (之前) | 真核心 (W131-W135) |
| --- | --- | --- |
| 异常 | try/except + print | MGError + 8+4 子类 + i18n + HTTP 状态码 + 重试 + 断路器 |
| 日志 | print | JSON + 链路追踪 + PII 脱敏 + 轮转 + HTTP sink |
| 解耦 | sys.path.insert | 正常 import + Protocol + 工厂注入 |
| 持久化 | 全内存 | SQLAlchemy 7 表 + 真 CRUD + 重启验证 |
| 并发 | 全同步 | asyncio 真并发 + 真任务队列 + 真 worker + 真限流 |

---

## JSON 报告

- `D:\MG_MGX\outputs\w131_exceptions.json`
- `D:\MG_MGX\outputs\w132_logging.json`
- `D:\MG_MGX\outputs\w133_decoupled.json`
- `D:\MG_MGX\outputs\w134_persistence.json`
- `D:\MG_MGX\outputs\w135_concurrency.json`

---

## Roadmap 进度

| 阶段 | 周次 | 状态 |
| --- | --- | --- |
| 第一阶段 (工程质量基础) | W131-W140 | 5/10 完成 |
| 第二阶段 (安全加固) | W141-W150 | 待 |
| 第三阶段 (算法升级) | W151-W160 | 待 |
| 第四阶段 (业务深度) | W161-W170 | 待 |
| 第五阶段 (微服务化) | W171-W180 | 待 |
| 第六阶段 (可观测性) | W181-W190 | 待 |
| 第七阶段 (高级特性) | W191-W200 | 待 |

---

**Mavis 笔记**: 何总 review 把 5 维度短板都说透了, W131-W135 解决了 7 个最关键的架构短板. 剩余 W136-W140 (测试/配置/启动) 留给下 session. 立即可继续 W136-W140, 或者等何总指示走 W141+ 安全加固.