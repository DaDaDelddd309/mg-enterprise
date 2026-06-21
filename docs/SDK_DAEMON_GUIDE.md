# MG-MGX SDK + Daemon 完整文档

> 国际第一梯队标准 · 跨平台 · 零依赖 · 端到端打通

## 1. 架构总览

```
┌─────────────────────┐         ┌──────────────────────┐
│ Python SDK          │         │ TypeScript SDK       │
│ (mg_sdk.py)         │         │ (sdks/typescript)    │
│ - 同步/异步          │         │ - 同步 Promise        │
│ - 重试/超时          │         │ - WebSocket EventStream│
│ - 类型化错误         │         │ - WebSocket Remote    │
└──────────┬──────────┘         └──────────┬───────────┘
           │                                │
           │  HTTPS    ┌──────────────┐    │  HTTPS/WS
           └─────────►│  MG Daemon   │◄───┘
                       │ (mg/daemon.py)│
                       │ - FastAPI     │
                       │ - WebSocket   │
                       │ - 15 Operators│
                       │ - Hooks/AEGIS │
                       │ - Plan Mode   │
                       │ - Pairing     │
                       └──────┬───────┘
                              │  in-process
                       ┌──────▼─────────────────────┐
                       │  MG Core (mg/)              │
                       │  - 16 operators             │
                       │  - 50 workflows             │
                       │  - 33 skill templates       │
                       │  - AEGIS (red/blue)         │
                       │  - Tianji (conservation)    │
                       │  - Feedback / Metrics       │
                       │  - i18n / UX                │
                       └────────────────────────────┘
```

## 2. 快速开始 (3 步)

### 2.1 启动 Daemon
```bash
# 方式 1: 直接启动
python -m mg.daemon --host 0.0.0.0 --port 7890

# 方式 2: 模块化
from mg.daemon import create_app
import uvicorn
app = create_app()
uvicorn.run(app, host="0.0.0.0", port=7890)

# 方式 3: 带 token
MG_DAEMON_TOKEN=mysecret python -m mg.daemon
```

### 2.2 Python SDK
```python
from mg_sdk import connect
client = connect(base_url="http://localhost:7890", token="mysecret")

# 健康检查
print(client.health())
# {'status': 'ok', 'version': '1.0.0', ...}

# 列出 16 个 operator
ops = client.operators.list()

# 执行 operator
r = client.operators.run("shell", command=["cmd", "/c", "echo hello"])
print(r.data["stdout"])

# 提交反馈
client.feedback.submit(operator="shell", rating=5, comment="great")

# 上下文管理器 (自动 close)
with connect(base_url="http://localhost:7890") as c:
    c.operators.run("file", action="read", path="x.txt")
```

### 2.3 TypeScript SDK
```typescript
import { connect } from 'mg-sdk';

const client = connect({
  baseUrl: 'http://localhost:7890',
  token: 'mysecret',
});

const ops = await client.operators.list();
const r = await client.operators.run('shell', { command: ['echo', 'hi'] });
await client.feedback.submit({ operator: 'shell', rating: 5 });
```

## 3. API 完整参考

### 3.1 Health / Metrics
```
GET /health                          # 健康检查
GET /metrics                         # Prometheus 格式
```

### 3.2 Server
```
GET /v1/server/info
```

### 3.3 Operators
```
GET    /v1/operators                  # 列出所有
GET    /v1/operators/{name}/schema    # 单个 schema
POST   /v1/operators/{name}/run       # 执行 (body = args)
```

### 3.4 Workflows
```
GET    /v1/workflows
POST   /v1/workflows/{name}/run
POST   /v1/workflows/plan             # 创建 plan
POST   /v1/workflows/plan/{id}/decide # 批准/拒绝
```

### 3.5 Skills
```
GET    /v1/skills
POST   /v1/skills/{name}/run
```

### 3.6 Feedback
```
POST   /v1/feedback
GET    /v1/feedback/stats
```

### 3.7 Pairing
```
POST   /v1/pair/init           # 生成 6 位配对码 (server 端)
POST   /v1/pair/claim          # 输码拿 token (client 端)
GET    /v1/pair/devices        # 列出已配对设备
DELETE /v1/pair/devices/{id}   # 撤销
```

### 3.8 WebSocket
```
WS /ws/events          # 事件流 (operator/workflow/hook)
WS /ws/control         # 远程控制 (screenshot/click/type)
```

## 4. 错误码

| HTTP | SDK Exception | 含义 |
|------|---------------|------|
| 401  | `MGAuthError`    | 未提供 token |
| 403  | `MGAuthError`    | token 无效 |
| 404  | `MGNotFoundError` | operator/skill 不存在 |
| 429  | `MGRateLimitError` | 限流 (自动重试) |
| 5xx  | `MGServerError` | 服务器错 (自动重试) |
| 网络 | `MGError`       | 超时/连接失败 |

## 5. 配对流程 (W4 D3)

跟 Anthropic 设备配对 / 微信扫码 一致:

```
┌────────────┐                ┌────────────┐
│ Daemon     │                │ Client     │
│ (Server)   │                │ (新设备)    │
└─────┬──────┘                └──────┬─────┘
      │                              │
      │  POST /v1/pair/init          │
      │ ──────────────────────────► │
      │  { code: "123456",           │
      │    expires: 5min }          │
      │                              │
      │  用户看到码                   │
      │  输到 Client 端              │
      │                              │
      │  POST /v1/pair/claim         │
      │ ◄────────────────────────── │
      │  { code: "123456",           │
      │    device: "my-mac" }       │
      │                              │
      │  { token: "mg-xxxxx",       │
      │    device_id: "..." }       │
      │ ──────────────────────────► │
      │                              │
      │  Client 用 token 连          │
      │  Authorization: Bearer mg-xx │
      └──────────────────────────────┘
```

## 6. 远程控制流程 (W4 D4)

```typescript
import { RemoteControl } from 'mg-sdk';

const remote = new RemoteControl('http://daemon:7890', 'mg-token');
await remote.connect();

// 截屏
const shot = await remote.screenshot();
console.log('Screenshot saved:', shot.path);

// 鼠标点击
await remote.click(100, 200);

// 键盘输入
await remote.type('Hello World');

// 组合操作
async function takeOver() {
  await remote.click(50, 50);
  await remote.type('open terminal\n');
  await remote.screenshot();
}
```

## 7. 性能 & 限流

- **默认 timeout**: 30s
- **默认重试**: 3 次 (指数退避 0.5s, 1s, 2s)
- **限流**: 服务端可配 (默认无限流)
- **WebSocket 事件**: 保留最近 100 条 (重连时 replay)
- **多客户端**: 支持 N 个 SDK 同时连

## 8. 安全

- **Auth**: Bearer token (可选, 默认 dev 模式)
- **HTTPS**: 生产建议配 (Nginx 反代)
- **Pairing lockout**: 3 次失败锁 5 分钟
- **Audit log**: `outputs/audit/hooks.jsonl`
- **AEGIS**: 危险命令自动 block (`rm -rf`, `format`, `shutdown`)

## 9. 部署架构

### 单机 (个人/小团队)
```
[MG Daemon] ──> [16 Operators] ──> [Local Files/Apps]
       ▲
       │  HTTP/WS
       │
[Python/TS SDK] ──> [Web UI] ──> [Mobile App]
```

### 分布式 (企业)
```
[Nginx + TLS] ──> [MG Daemon × N]
                     │
                     ├─ [PostgreSQL] (audit + feedback + metrics)
                     ├─ [Redis] (cache + session)
                     ├─ [MinIO] (screenshots + outputs)
                     └─ [LLM Cluster] (qwen2.5 / OpenAI)
```

### 私有化
```
[Docker Compose]
  ├─ mg-core (daemon)
  ├─ mg-web (React/Vue)
  ├─ nginx (HTTPS)
  └─ [可选] llm-cluster
```

## 10. 升级路径

- v1.0 (当前): 16 operators, 50 workflows, REST + WS, pair + remote
- v1.1 (W5): SSE streaming + 视频工厂 + 飞书/钉钉/企微
- v1.2 (W6-W8): Mobile (React Native) + Voice Wake + Live Canvas
- v2.0 (W9-W12): 天机 OS 完整版 + AEGIS Pro + Plan Mode Pro

## 11. 故障排除

**Q: SDK 连不上 daemon?**
A: 检查 `--host 0.0.0.0` (不是 127.0.0.1), 防火墙, token 正确

**Q: 配对码 一直 invalid?**
A: 5 分钟过期, 重 init; 检查字符是否完整 (前导 0)

**Q: WebSocket 频繁断?**
A: 加 ping/pong 心跳; 客户端实现重连

**Q: AEGIS 阻挡了正常命令?**
A: 检查 pattern 列表, 加白名单; 或禁用 AEGIS (不推荐)

## 12. SDK 参考

### Python
- 文件: `mg_sdk.py`
- 依赖: `httpx`
- API: `connect()`, `MGClient`, `AsyncMGClient`
- 错误: 5 类 `MG*Error`

### TypeScript
- 文件: `sdks/typescript/mg-sdk.ts`
- 依赖: `fetch` (Node 18+ / 浏览器)
- API: `connect()`, `MGClient`, `EventStream`, `RemoteControl`
- 错误: 5 类 `MG*Error`

## 13. 完整示例

### Python: 自动化部署
```python
from mg_sdk import connect
client = connect(base_url="http://daemon:7890", token="mg-xxx")

# 1. 检查环境
health = client.health()
assert health["status"] == "ok"

# 2. 拉代码
r = client.operators.run("shell", command=["git", "pull"])
assert r.success

# 3. 装依赖
r = client.operators.run("shell", command=["npm", "install"], timeout=300)
assert r.success

# 4. 跑测试
r = client.operators.run("shell", command=["npm", "test"], timeout=300)
print(r.data["stdout"])

# 5. 部署
r = client.operators.run("shell", command=["npm", "run", "deploy"], timeout=600)
assert r.success

# 6. 反馈
client.feedback.submit(operator="shell", rating=5, comment="Deploy success!")
print("Done!")
```

### TypeScript: 实时监控
```typescript
import { connect, EventStream } from 'mg-sdk';

const client = connect({ baseUrl: 'http://daemon:7890', token: 'mg-xxx' });
const events = new EventStream('http://daemon:7890', 'mg-xxx');

events.connect();
events.on(async (event) => {
  if (event.type === 'operator') {
    console.log(`[${event.name}] ${event.result.success ? '✓' : '✗'}`);
    if (!event.result.success) {
      // 失败时自动提交负面反馈
      await client.feedback.submit({
        operator: event.name,
        rating: 1,
        comment: event.result.error || '',
      });
    }
  }
});
```
