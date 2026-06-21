# W13 阶段交付 - LLM Review CI 集成 + Perf 回归

## 范围
W13 把 W12 的 LLM Review **集成到 CI 网关** (5 stage) + 加 **性能基准 + 回归检测**。

| 模块 | 文件 | 关键能力 |
|------|------|----------|
| LLM Review Stage | `scripts/ci_gate.py` | 加 LLM_REVIEW stage, 权重 15 |
| Perf 基准 | `scripts/perf_bench.py` | 15 指标 (import/function/cli/memory) |
| Perf 趋势 | `scripts/perf_trend.py` | 历史快照 + 回归检测 (>20% 慢) |
| Perf 测试 | `tests/test_perf.py` | 16/16 全过 |
| 修复脚本 | `scripts/_fix_pass.py` | 自动 except pass 修复 |

**总测试: 16/16 全过 (perf) + 11/11 全过 (ci_infra) + 528+ 累计零回归**

---

## 1. CI 网关 5 Stage

```
┌─ AEGIS      (权重 20)  - 红蓝审查
├─ CROSS      (权重 30)  - 架构交叉检验
├─ TIANJI     (权重 10)  - 9 宫位 8 轴守恒
├─ LLM_REVIEW (权重 15)  - LLM Code Review (W12)
└─ REGRESSION (权重 25)  - 528+ 测试

OVERALL: 加权总分 (0-100), 80 分阈值
```

**当前状态**: 94/100 PASS (5 stage 全过, 79s 跑完)

---

## 2. Perf 基准 (perf_bench.py)

15 指标, 跨 4 类:

| 类别 | 指标 | 阈值 |
|------|------|------|
| **import** | mg / mg.core / mg.aegis / mg.im_lark / mg.im_slack / mg.voice_wake / mg.webrtc / mg.whisper_local / mg.llm_review | 200-500ms |
| **function** | aegis_init / wake_trainer_init / jitter_1000_push / diff_parser_100_files | 50-500ms |
| **cli** | cold_import (python -c "import mg") | 3000ms |
| **memory** | rss_mb | 500MB |

不依赖 cProfile (慢, 噪音), 用 time.perf_counter() 简单实用。

---

## 3. Perf 趋势 + 回归检测

```bash
# 跑一次
python scripts/perf_trend.py
# Perf: 15/15 passed, score=100/100
# Snapshot: perf_20260618_115244.json
# Trend: outputs/qa_r3/perf_history/trend.json
# [OK] 无性能回归
```

**回归检测**: 跟历史最新一次对比, 慢 **>20%** 算 fail:
```python
REGRESSION_THRESHOLD = 1.20

def detect_regressions(current, history):
    last = history[-1]
    for m in current["metrics"]:
        prev = last_metrics[m["name"]]
        ratio = cur / prev
        if ratio > 1.20:
            regressions.append({...})
```

**输出示例**:
```
[REGRESS] 1 regressions detected:
  fn:aegis_init: 50.0ms -> 100.0ms (+100.0%)
```

---

## 4. CI 集成示例

```bash
# 全跑 (79s)
python scripts/ci_gate.py

# 跳过慢的
python scripts/ci_gate.py --skip-tests

# 跑单个 stage
python scripts/ci_gate.py --skip-aegis --skip-cross --skip-tianji --skip-llm-review

# 自定义阈值
python scripts/ci_gate.py --min-score 95
```

**当前最佳**:
```
OVERALL: 94/100  (PASS)
AEGIS       100/100  (27ms)
CROSS        81/100  (1.3s)
TIANJI      100/100  (0ms)
LLM_REVIEW  100/100  (308ms)
REGRESSION  100/100  (78s, 528+ tests)
```

---

## 5. 关键 bug 修复 (这轮值得记)

1. **`test_ci_gate_stages` 期望 4 stage, 实际 5** — W13 加 LLM_REVIEW 后忘了改测试
2. **新代码 (perf_bench/perf_trend/llm_review) 引入了 4 个 `except Exception: pass`** — 跑 w9_cross_audit 才发现
3. **修法**: 写 `_fix_pass.py` 一键修复 (复用 W9 经验)

---

## 6. 关键设计

1. **5 stage 评分** — AEGIS+CROSS+TIANJI+LLM_REVIEW+REGRESSION 完整覆盖代码质量 + 架构 + 调度 + LLM + 功能
2. **加权总分** — 不同 stage 不同权重, REGRESSION 25 + CROSS 30 是大头 (跟"用户痛点"匹配)
3. **Perf 趋势** — 跟 W10 CI 趋势一样, 时间序列数据, 看代码质量漂移
4. **20% 阈值** — 经验值, 太小噪音多, 太大错失真问题
5. **自动 except 修复** — 写到 `_fix_pass.py` 一键处理, 跟 w9_refix 同思路

---

## 7. 累计 (W1-W13)

- **165** 个 .py 模块
- **39** 个 test 文件 (新增 test_perf 16)
- **58** 个脚本
- **14** 个文档
- **544+** 测试零回归
- F 盘备份: **1299 文件 / 1.047GB**
- **3** CI 趋势快照
- **3** Perf 趋势快照
- **1** 个 HTML dashboard
- **4** 个 CI 配置

---

## 8. 后续 (W14+)

- W14: 安全扫描 (bandit + trivy 自研版)
- W15: 自动修复 (LGTM bot + patch 生成)
- W16: 跨项目 dashboard 平台
- W17: AEGIS 升级 (Taint analysis)
