# W15 阶段交付 — 自动修复 (LGTM Bot + Patch 生成)

## 一句话总结
W15 把 **"发现漏洞"** 推进到 **"自动修复"**: Bandit/AEGIS 找出来的高危 finding, 自动生成 patch, LGTM Bot 决策 (approve / request_changes / comment / skip), 集成到 CI 网关 8 stage。

## 范围

| 模块 | 文件 | 关键能力 |
|------|------|----------|
| Patch | `mg/autofix.py` | 单 patch (id, file, line, before, after, status) |
| PatchSet | `mg/autofix.py` | 一批 patch + 统计 (applied/failed/needs_review) |
| PatchGenerator | `mg/autofix.py` | 7 规则: B110/B324/B506/B301/B105/B608/swallow |
| PatchApplier | `mg/autofix.py` | 原子写文件 (.tmp + shutil.move) + fuzzy match |
| LGTMBot | `mg/autofix.py` | 4 决策: approve / request_changes / comment / skip |
| `generate_patches()` | `mg/autofix.py` | 入口: findings -> PatchSet |
| `autofix()` | `mg/autofix.py` | 入口: findings -> 应用 + 返回 result |
| 测试 | `tests/test_autofix.py` | **22/22 全过** |
| CI 集成 | `scripts/ci_gate.py` | 8 stage 加 AUTOFIX (权重 10/100) |
| 文档 | `docs/W15_AUTOFIX_GUIDE.md` | 用法 + 设计 + bug 教训 |

## 1. 支持的自动修复 (7 规则)

| Finding | 修复前 | 修复后 | 模式 |
|---------|--------|--------|------|
| **B110** (try/except pass) | `except Exception:\n    pass` | `get_logger(__name__).debug("swallowed", exc_info=True)` | AUTO |
| **B324** (weak hash) | `hashlib.md5()` | `hashlib.sha256()` | AUTO |
| **B506** (yaml.load) | `yaml.load(f)` | `yaml.safe_load(f)` | AUTO |
| **B301** (pickle.loads) | `pickle.loads(data)` | `json.loads(data)` (需确认格式) | AUTO |
| **B105** (硬编码密码) | `password = "xxx"` | `password = os.environ.get("PASSWORD", "")` | AUTO |
| **B608** (SQL 拼接) | `cursor.execute(f"...{x}...")` | `# TODO: 用参数化查询` | NEEDS_REVIEW |
| **swallow_exception** (CROSS) | `except Exception: pass` | 同 B110 | AUTO |

**AUTO 模式** = 自动应用, **NEEDS_REVIEW** = 标记需人审, 不动。

## 2. LGTM Bot 决策矩阵

```python
if critical_count > 0:
    return REQUEST_CHANGES
if high_count >= 3:
    return REQUEST_CHANGES
if score >= 80 and high_count < 3:
    return APPROVE
if score >= 60:
    return COMMENT
return REQUEST_CHANGES
```

**消息示例** (跟 GH PR 风格一致):
- `LGTM! Score: 95/100. 0 critical, 0 high. 3 auto-fix applied.`
- `Request changes: 1 critical, 5 high. Score: 60/100.`
- `Comment: Score 70/100. 2 high findings, please review.`

## 3. 用法

```python
from mg.autofix import generate_patches, autofix, LGTMBot, PatchStatus

# 1. 从 findings 生成 patches
findings = [
    {"file": "mg/auth.py", "line": 42, "test_id": "B110"},
    {"file": "mg/utils.py", "line": 10, "test_id": "B324"},
]
patches = generate_patches(findings)
print(patches.to_dict())

# 2. 一键 autofix (auto_apply=True 自动写文件)
result = autofix(findings, auto_apply=True)
print(f"applied: {result.applied_count}, failed: {result.failed_count}")

# 3. 独立 LGTM 决策
bot = LGTMBot(critical_count=0, high_count=2, score=88)
decision = bot.decide()
print(decision.value, bot.message(decision, applied=2))
```

## 4. CI 网关 8 Stage (W15 新版)

```
┌─ AEGIS      (权重 12)  - 红蓝审查
├─ CROSS      (权重 20)  - 架构交叉检验
├─ TIANJI     (权重  5)  - 9 宫位 8 轴守恒
├─ LLM_REVIEW (权重  8)  - LLM Code Review
├─ BANDIT     (权重 12)  - 自研代码静态安全 (W14)
├─ TRIVY      (权重  8)  - 自研依赖漏洞扫描 (W14)
├─ AUTOFIX    (权重 10)  - 自动修复 + LGTM 决策  [W15]
└─ REGRESSION (权重 25)  - 590 测试

OVERALL: 加权总分 (0-100), 80 分阈值
```

**当前状态 (W15 跑完)**:
```
AEGIS       100/100  (19ms)
CROSS        78/100  (1.3s)
TIANJI      100/100  (1ms)
LLM_REVIEW  100/100  (65ms)
BANDIT       79/100  (22s)
TRIVY       100/100  (2ms)
AUTOFIX     100/100  (22s, 0 patches to apply)  [W15]
REGRESSION  100/100  (125s, 590/590 PASS)
─────────────────────
OVERALL      93/100  (PASS, 170s)
```

## 5. 关键设计 (经验沉淀)

1. **原子写** - 写 .tmp + shutil.move, 失败不会污染原文件
2. **fuzzy match** - patch 应用前验证 before == 文件内容, 不匹配走 NEEDS_REVIEW
3. **needs_review 机制** - B608 等需要手改的标 NEEDS_REVIEW, 不自动应用
4. **LGTM 决策独立** - 可单独用, 不依赖 patch 生成
5. **PatchSet.auto_applyable** - 白名单机制, 知道哪些可自动哪些要手改
6. **PR message 自动补** - `to_dict()` 自动从 finding 拼 `fix(B110): description`, 直接属性不补

## 6. 关键 bug 修复 (这轮值得记)

1. **pr_message 直接属性空** — `to_dict()` 自动补, 测试用 to_dict 查, 不要直接访问 `p.pr_message`
2. **auto_applyable 包含 B608** — 移除 (B608 需要手改, 走 NEEDS_REVIEW)
3. **测试期望 5/7/8 stage** — 每次加 stage 必改 test_ci_infra + test_perf 两处
4. **`\M` 在 docstring 触发 SyntaxWarning** — 改 `r"""..."""` raw string
5. **PowerShell 批量跑测试 false negative** — `if "failed"` 匹配了 "All X tests passed", 改用正则匹配 `[PASS]` 个数

## 7. 累计 (W1-W15)

| 指标 | 数量 |
|------|------|
| .py 模块 | **168** (新增 autofix.py) |
| 测试文件 | **41** (新增 test_autofix) |
| 脚本 | **60** |
| 文档 | **16** (新增 W15_GUIDE) |
| 测试用例 | **622** (W1-W15 累计, 零回归) |
| RN 文件 (W7) | 27 (iOS+Android 完整 App) |
| 4 CI 配置 (W11) | 8 文件 (GH Actions + GitLab + Jenkins + IM 通知) |
| F 盘备份 | **1319+ 文件 / 1.05GB** |

## 8. 后续 (W16+)

- **W16**: 跨项目 dashboard 平台 (HTML+React+Node)
- **W17**: AEGIS 升级 - Taint analysis (污点追踪)
- **W18**: SAST 进阶 - 类型流 + 跨文件数据流
- **W19**: 真实 patch via LLM (LLM 看 diff 自动生成 fix, 不再是规则)
- **W20**: 跨项目 hook 链 (一个项目 commit -> 全部相关项目 CI)
- **W21**: Self-healing (CI fail -> 自动定位 -> 自动 PR)
