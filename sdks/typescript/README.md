"""
MG-MGX TypeScript SDK - 使用示例

跟 Python SDK (mg_sdk.py) 1:1 对应.

## 安装
```bash
npm install mg-sdk
# 或本地开发
npm link
```

## 基础用法
```typescript
import { MGClient, connect } from 'mg-sdk';

const client = connect({
  baseUrl: 'http://localhost:7890',
  token: 'mg-xxxxx',
});

// 列出所有 operator
const ops = await client.operators.list();
console.log(`${ops.length} operators`);

// 执行 operator
const result = await client.operators.run('shell', {
  command: ['cmd', '/c', 'echo hello'],
});
console.log(result.stdout);

// 异步函数
async function main() {
  const info = await client.info();
  console.log(info.name, info.version);
}

main();
```

## 反馈
```typescript
await client.feedback.submit({
  operator: 'shell',
  rating: 5,
  comment: 'great!',
});

const stats = await client.feedback.stats();
console.log(stats);
```

## 配对
```typescript
// Server 端
const pair = await client.pairing.init('laptop-1');
console.log('Code:', pair.code);  // 6 位

// Client 端 (另一台电脑)
const result = await client.pairing.claim('123456', 'client-mac');
console.log('Token:', result.token);
```

## WebSocket 事件流
```typescript
import { EventStream } from 'mg-sdk';

const stream = new EventStream('http://localhost:7890', 'mg-xxx');
stream.connect();
stream.on((event) => {
  console.log('Event:', event);
});
```

## 远程控制
```typescript
import { RemoteControl } from 'mg-sdk';

const remote = new RemoteControl('http://localhost:7890', 'mg-xxx');
await remote.connect();

await remote.screenshot();
await remote.click(100, 200);
await remote.type('Hello World');
```

## 错误处理
```typescript
import { MGError, MGAuthError, MGNotFoundError } from 'mg-sdk';

try {
  await client.operators.run('nonexistent', {});
} catch (e) {
  if (e instanceof MGNotFoundError) {
    console.log('Not found:', e.message);
  } else if (e instanceof MGAuthError) {
    console.log('Auth failed:', e.message);
  } else if (e instanceof MGError) {
    console.log('MG error:', e.message, e.statusCode);
  }
}
```

## 流式 (SSE) - TODO W5

## 完整 API
```typescript
// Client
client.info()
client.health()
client.request('GET', '/v1/...')

// Operators
client.operators.list()
client.operators.get(name)
client.operators.run(name, args)
client.operators.schema(name)

// Workflows
client.workflows.list()
client.workflows.run(name, args)
client.workflows.createPlan(steps, options)
client.workflows.decidePlan(planId, decision, reason)

// Skills
client.skills.list()
client.skills.run(name, input)

// Feedback
client.feedback.submit({operator, rating, comment})
client.feedback.stats()

// Pairing
client.pairing.init(deviceName)
client.pairing.claim(code, deviceName)
client.pairing.listDevices()
client.pairing.revokeDevice(deviceId)

// WebSocket
new EventStream(baseUrl, token)
new RemoteControl(baseUrl, token)
```
"""
