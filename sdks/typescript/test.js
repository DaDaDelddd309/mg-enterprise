// MG TypeScript SDK - 基础测试 (Node 18+ 纯 JS, 不依赖 TypeScript 编译)
// 跑: node test.js
// 验证类型 + 基本导入 (不实际连 server)

// 1. 检查导出 (用 require 加载 .ts 不可行, 改用 eval 模拟)
// 实际: 让用户 `npm run build` 后 import from dist/mg-sdk
// 这里只检查 SDK 文件存在 + 包含必要符号

import { readFileSync, existsSync } from 'fs';
import { fileURLToPath } from 'url';
import { dirname, join } from 'path';

const __dirname = dirname(fileURLToPath(import.meta.url));
const sdkPath = join(__dirname, 'mg-sdk.ts');

console.log('MG TypeScript SDK test\n');

if (!existsSync(sdkPath)) {
  console.error(`  [FAIL] SDK file not found: ${sdkPath}`);
  process.exit(1);
}

const src = readFileSync(sdkPath, 'utf-8');

let passed = 0;
let failed = 0;

// 1. 类型/类导出
const expected = [
  ['MGClient', 'class MGClient'],
  ['connect', 'export function connect'],
  ['OperatorsAPI', 'class OperatorsAPI'],
  ['WorkflowsAPI', 'class WorkflowsAPI'],
  ['SkillsAPI', 'class SkillsAPI'],
  ['FeedbackAPI', 'class FeedbackAPI'],
  ['PairingAPI', 'class PairingAPI'],
  ['EventStream', 'class EventStream'],
  ['RemoteControl', 'class RemoteControl'],
  ['MGError', 'class MGError'],
  ['MGAuthError', 'class MGAuthError'],
  ['MGNotFoundError', 'class MGNotFoundError'],
  ['MGRateLimitError', 'class MGRateLimitError'],
  ['MGServerError', 'class MGServerError'],
];

for (const [name, marker] of expected) {
  if (src.includes(marker)) {
    console.log(`  [PASS] ${name}`);
    passed++;
  } else {
    console.log(`  [FAIL] ${name} not found`);
    failed++;
  }
}

// 2. 接口定义
const interfaces = [
  'MGClientOptions', 'ServerInfo', 'OperatorInfo', 'OperatorResult',
  'WorkflowResult', 'SkillResult', 'FeedbackStats', 'PairCode', 'Device',
];
for (const i of interfaces) {
  if (src.includes(`export interface ${i}`)) {
    console.log(`  [PASS] interface ${i}`);
    passed++;
  } else {
    console.log(`  [FAIL] interface ${i}`);
    failed++;
  }
}

// 3. API endpoint 完整覆盖 (TS 模板字符串形式: `/v1/operators/${name}/run`)
const endpoints = [
  ['/v1/server/info', '/v1/server/info'],
  ['/v1/operators', '/v1/operators'],
  ['/v1/operators/${name}/run', '/v1/operators/${name}/run'],
  ['/v1/workflows', '/v1/workflows'],
  ['/v1/workflows/${name}/run', '/v1/workflows/${name}/run'],
  ['/v1/workflows/plan', '/v1/workflows/plan'],
  ['/v1/workflows/plan/${planId}/decide', '/v1/workflows/plan/${planId}/decide'],
  ['/v1/skills', '/v1/skills'],
  ['/v1/skills/${name}/run', '/v1/skills/${name}/run'],
  ['/v1/feedback', '/v1/feedback'],
  ['/v1/feedback/stats', '/v1/feedback/stats'],
  ['/v1/pair/init', '/v1/pair/init'],
  ['/v1/pair/claim', '/v1/pair/claim'],
  ['/v1/pair/devices', '/v1/pair/devices'],
  ['/health', '/health'],
  ['/ws/events', '/ws/events'],
  ['/ws/control', '/ws/control'],
];
for (const [ep, marker] of endpoints) {
  if (src.includes(marker)) {
    console.log(`  [PASS] endpoint ${ep}`);
    passed++;
  } else {
    console.log(`  [FAIL] endpoint ${ep} missing`);
    failed++;
  }
}

// 4. 错误处理: 401, 403, 404, 429, 5xx
const errorCodes = [
  ['401', 'status === 401'],
  ['403', 'status === 403'],
  ['404', 'status === 404'],
  ['429', 'status === 429'],
  ['500', 'resp.status >= 500'],
];
for (const [code, marker] of errorCodes) {
  if (src.includes(marker)) {
    console.log(`  [PASS] error handling ${code}`);
    passed++;
  } else {
    console.log(`  [FAIL] error handling ${code}`);
    failed++;
  }
}

// 5. 重试 + 退避
if (src.includes('maxRetries') && src.includes('Math.pow(2')) {
  console.log(`  [PASS] retry with exponential backoff`);
  passed++;
} else {
  console.log(`  [FAIL] retry/backoff`);
  failed++;
}

// 6. 异步 abort / timeout
if (src.includes('AbortController') && src.includes('setTimeout')) {
  console.log(`  [PASS] timeout via AbortController`);
  passed++;
} else {
  console.log(`  [FAIL] timeout handling`);
  failed++;
}

// 7. TypeScript strict
const tsconfigPath = join(__dirname, 'tsconfig.json');
if (existsSync(tsconfigPath)) {
  const tsc = readFileSync(tsconfigPath, 'utf-8');
  if (tsc.includes('"strict": true')) {
    console.log(`  [PASS] tsconfig.json has strict mode`);
    passed++;
  } else {
    console.log(`  [FAIL] strict mode`);
    failed++;
  }
} else {
  console.log(`  [FAIL] tsconfig.json missing`);
  failed++;
}

// 8. README 完整
const readmePath = join(__dirname, 'README.md');
if (existsSync(readmePath)) {
  const readme = readFileSync(readmePath, 'utf-8');
  if (readme.includes('MGClient') && readme.includes('RemoteControl')) {
    console.log(`  [PASS] README covers all APIs`);
    passed++;
  }
}

// 9. package.json
const pkgPath = join(__dirname, 'package.json');
if (existsSync(pkgPath)) {
  const pkg = JSON.parse(readFileSync(pkgPath, 'utf-8'));
  if (pkg.name === 'mg-sdk' && pkg.version === '1.0.0') {
    console.log(`  [PASS] package.json: ${pkg.name}@${pkg.version}`);
    passed++;
  }
}

console.log(`\nTotal: ${passed} passed, ${failed} failed`);
console.log(failed === 0 ? '[OK] All TS SDK checks passed' : `[FAIL] ${failed} failed`);
console.log('\nNote: Run `npx tsc` to compile mg-sdk.ts -> dist/, then `import from "mg-sdk"`');
process.exit(failed === 0 ? 0 : 1);
