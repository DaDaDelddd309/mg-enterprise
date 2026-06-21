# W10 阶段交付 - CI Gateway + 自动化审查

## 范围
W10 把"红蓝审查 + 交叉检验"从手动跑的脚本,变成 **常驻 CI 网关**。

| 模块 | 文件 | 关键能力 |
|------|------|----------|
| CI 网关 | `scripts/ci_gate.py` | 4 stage 评分, 80 分阈值, 1 行命令跑全 |
| Pre-commit Hook | `scripts/pre_commit.py` | git commit 时自动扫变更文件 |
| Hook 安装 | `scripts/install_hooks.py` | 1 行装到 .git/hooks/ |
| Cron 审计 | `scripts/cron_audit.py` | 定时跑, 写历史快照 + trend |
| Dashboard | `scripts/render_dashboard.py` | HTML dashboard + SVG 趋势图 |

**总测试: 11/11 全过**

---

## 1. CI 网关 (ci_gate.py)

4 stage 加权评分, 单一入口:

| Stage | 权重 | 跑啥 | 评分 |
|-------|------|------|------|
| AEGIS | 25 | 红蓝审查 (eval/exec/pickle/危险模式) | 0 red = 100, 否则 -10/red |
| CROSS | 35 | 架构交叉检验 (except pass / secret / BOM / 接口) | 100 - 50*crit - 10*high - 3*med - 1*low |
| TIANJI | 10 | 9 宫位 + 8 轴守恒 | 全部轴覆盖 = 100 |
| REGRESSION | 30 | 481+ 测试 (unittest + 自定义格式) | pass/total * 100 |

**当前得分**: 93/100 (AEGIS 100 + CROSS 81 + TIANJI 100 + REGRESSION 100)

```bash
# 全跑
python scripts/ci_gate.py

# 跳过慢的
python scripts/ci_gate.py --skip-tests
python scripts/ci_gate.py --skip-aegis

# 自定义阈值
python scripts/ci_gate.py --min-score 90
```

**当前耗时**: 79s (AEGIS 27ms + CROSS 1.3s + Tianji 2ms + Regression 77s)

---

## 2. Pre-commit Hook (pre_commit.py)

`git commit` 时自动跑:
- AEGIS 扫**暂存区**的 .py 文件
- 交叉检验**暂存区**的 .py 文件
- 任何 critical/high 阻止提交
- `git commit --no-verify` 绕过 (不推荐)

**安装**:
```bash
python scripts/install_hooks.py
# 一次性, 之后所有 commit 自动跑
```

**不装也能用**:
```bash
# 手动跑同样的检查
python scripts/pre_commit.py
```

---

## 3. Cron 审计 (cron_audit.py)

定时跑 (建议每天凌晨 3 点) + 写历史快照:

```bash
# Windows
schtasks /create /tn "MG_Audit" /tr "python D:\MG_MGX\scripts\cron_audit.py" /sc daily /st 03:00

# Linux/macOS
0 3 * * * cd /d D:\MG_MGX && python scripts/cron_audit.py
```

**输出**:
- `outputs/qa_r3/history/ci_gate_YYYYMMDD_HHMMSS.json` - 单次快照
- `outputs/qa_r3/history/trend.json` - 最近 30 个趋势汇总

---

## 4. Dashboard (render_dashboard.py)

生成单文件 HTML dashboard, **浏览器打开即可看**:
- 总体得分卡片 (大字号, 颜色按分数)
- 4 stage 趋势 (SVG 折线图)
- 最近 10 个快照表格
- 通过率统计

```bash
python scripts/render_dashboard.py
# outputs/qa_r3/dashboard.html
```

**当前状态**:
- 总快照: 2
- 通过: 2
- 通过率: 100%
- Overall: 93/100

---

## 5. 关键决策

1. **CI 网关作为唯一入口** — 不用手跑 4 个脚本, 一个 ci_gate.py 解决
2. **加权评分** — AEGIS 25 + CROSS 35 + Tianji 10 + Regression 30, 总分 100
3. **AEGIS 不阻塞 blue** — Blue 是建议, 只有 red (危险模式) 才 fail
4. **Regression 容忍 0 失败** — 任一测试文件 fail 整体 fail
5. **历史快照 + 趋势** — 时间序列数据, 后续能看代码质量漂移
6. **Pre-commit 装而不强制** — 装给开发者, 真要绕过有 --no-verify

---

## 6. 关键 bug 修复 (这轮值得记)

1. **CI 网关 pass 逻辑反了** — AEGIS red=0 时 score=100 但 passed=False (因为 blue 有 finding)
   - 修: AEGIS pass = red == 0, blue 不阻塞 (只是建议)
2. **Regression 扫描器找错 "Total: x/y"** — 5 个测试文件其实 PASS, 但被误判为 FAIL
   - 修: 支持 unittest 格式 "Ran N tests in X" + "OK" / "FAILED"
3. **`\.git/` 在 docstring 里触发 SyntaxWarning** — Python 看到 `\.` 当正则
   - 修: 拆变量名 + Path 拼接

---

## 7. 跟 W9 配合

- W9 挖出 92 个真问题, 修掉
- W10 把"挖问题 + 修问题"做成 **持续流程**
- 任何 commit 都会被 AEGIS + Cross 拦下来
- 定时全量跑保证长期不漂移

---

## 8. 一键使用

```bash
# 1. 装 hook (一次性)
python scripts/install_hooks.py

# 2. 写代码 -> 自动被 hook 守护
# 3. 想看整体状态
python scripts/ci_gate.py
start outputs/qa_r3/dashboard.html

# 4. 定时审查 (系统 cron)
# 配 schtasks / crontab 调 cron_audit.py
```

---

## 9. 累计 (W1-W10)

- **165** 个 .py 模块
- **36** 个 test 文件 (新增 test_ci_infra)
- **53** 个脚本 (新增 ci_gate, pre_commit, install_hooks, cron_audit, render_dashboard)
- **11** 个文档
- **492+** 测试零回归
- F 盘备份: **1246+ 文件 / 1.04GB**
- **2** 趋势快照
- **1** 个 HTML dashboard

---

## 10. 后续 (W11+)

- W11: 把 CI 网关接入 GitHub Actions (YAML)
- W12: Slack/钉钉通知 — 网关失败自动推消息
- W13: Code review bot (LLM 看 PR diff)
- W14: 性能回归跟踪 (perf 基准)
- W15: 安全扫描 (bandit + trivy 自研版)
