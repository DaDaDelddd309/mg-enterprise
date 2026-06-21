# W16 阶段交付 — 跨项目 CI Dashboard

## 一句话总结
W16 把 **"单项目 CI 网关"** 升级到 **"跨项目 CI Dashboard"**: 自动扫多项目 ci_gate.json, 渲染统一 HTML+SVG 看板, 健康度 4 态, 跨项目告警经 IM 推送。

## 范围

| 模块 | 文件 | 关键能力 |
|------|------|----------|
| HealthStatus | `mg/dashboard.py` | 4 态: green/yellow/red/unknown |
| ProjectCI | `mg/dashboard.py` | 单项目 CI 状态 + health 计算 |
| DashboardSummary | `mg/dashboard.py` | 多项目聚合 + 统计 (count/avg/min/max) |
| `load_project` | `mg/dashboard.py` | 加载 ci_gate.json (含 error 容错) |
| `discover_projects` | `mg/dashboard.py` | rglob 自动发现 **/ci_gate.json |
| `render_html` | `mg/dashboard.py` | HTML 渲染 (内嵌 SVG 柱状图 + threshold 虚线) |
| `render_cross_alert` | `mg/dashboard.py` | 跨项目告警 (critical/error/warning 3 级) |
| 渲染脚本 | `scripts/cross_dashboard.py` | CLI 入口: --root / --explicit / --out-html |
| 告警脚本 | `scripts/cross_alert.py` | 告警 -> IM 推送 (5 平台, W11 notify 复用) |
| 测试 | `tests/test_dashboard.py` | **17/17 全过** |

## 1. Health 4 态

| 状态 | 分数 | 视觉 |
|------|------|------|
| GREEN | >= 90 | 绿色 #10b981 |
| YELLOW | 80-89 | 黄色 #f59e0b |
| RED | < 80 | 红色 #ef4444 |
| UNKNOWN | error | 灰色 #6b7280 |

## 2. 用法

### A. 自动扫目录
```bash
python scripts/cross_dashboard.py --root D:\projects --out-html cross.html
```

### B. 显式传 [name:path] 列表
```bash
python scripts/cross_dashboard.py --explicit mg:outputs/qa_r3/ci_gate.json api:api.json
```

### C. 跨项目告警 -> IM
```bash
python scripts/cross_alert.py --root D:\projects --platforms slack lark --threshold 80
```

### D. 库 API
```python
from mg.dashboard import load_dashboard, render_html, render_cross_alert
summary = load_dashboard([("mg", Path("ci.json")), ("api", Path("api.json"))])
html = render_html(summary, title="My Org Dashboard")
alerts = render_cross_alert(summary, threshold=80)
```

## 3. 输出

**JSON** (`cross_dashboard.json`):
```json
{
  "projects": [{"name": "alpha", "overall_score": 95, "health": "green", ...}, ...],
  "total_projects": 4,
  "green_count": 2, "yellow_count": 1, "red_count": 1, "unknown_count": 0,
  "avg_score": 86.8, "min_score": 72, "max_score": 95,
  "timestamp_ms": 1718700000000
}
```

**HTML** (`cross_dashboard.html`):
- 顶部 5 卡片 (Total/Green/Yellow/Red/Avg)
- 左: SVG 柱状图 (每项目一柱, 红虚线 80 阈值)
- 右: 详细表 (含 stage 状态色块)

## 4. 跨项目告警

| Level | 触发 | 含义 |
|-------|------|------|
| critical | 项目 ci_gate.json 缺失/损坏 | 数据问题, 优先处理 |
| error | score < 70 | 严重不达标 |
| warning | score < threshold (默认 80) | 触发阈值 |

**消息格式** (5 平台统一):
```
[MG 跨项目 CI 告警] threshold=80

[WARN] (1):
  - gamma score=72 < 80 threshold (PASS=False)
```

## 5. 真实 demo 数据

4 项目演示 (`D:\MG_MGX\outputs\cross_demo`):

| 项目 | Score | Pass | Health |
|------|-------|------|--------|
| alpha | 95 | ✓ | GREEN |
| beta | 88 | ✓ | YELLOW |
| **gamma** | **72** | **✗** | **RED (1 alert)** |
| delta | 92 | ✓ | GREEN |

**渲染结果**:
```
Found 4 projects
  - alpha, beta, delta, gamma
HTML: cross_dashboard.html
JSON: cross_dashboard.json
Alerts (threshold=80): 1
```

## 6. 关键设计

1. **错误容错** — JSON 损坏 / 文件缺失 -> UNKNOWN (不阻断其他项目)
2. **rglob 自动发现** — `**/ci_gate.json` 扫到所有项目, 不需配置
3. **health 与 score 解耦** — 显式 4 态而非连续值, 适合 dashboard 显示
4. **SVG 内嵌** — 不需 chart.js / d3, 纯字符串生成, 离线可用
5. **IM 复用** — 告警直接调 W11 notify 的 5 平台, 不重复造轮子
6. **threshold 参数化** — 严苛 90 / 默认 80 / 宽松 60 按场景切换

## 7. 关键 bug 修复

1. **误判 70 vs warning 级别** — 测试里写 "72 < 70 -> error" 错, 实际是 "warning", 改测试断言
2. **W10 残留 SyntaxWarning** — `\M` 在 docstring, 改 `r"""..."""` raw string (W15 已修)

## 8. 累计 (W1-W16)

| 指标 | 数量 |
|------|------|
| .py 模块 | **170** (新增 dashboard.py) |
| 测试文件 | **42** (新增 test_dashboard) |
| 脚本 | **62** (新增 cross_dashboard/cross_alert) |
| 文档 | **17** (新增 W16_DASHBOARD) |
| 测试用例 | **639** (W1-W16 累计, 零回归) |
| F 盘备份 | **1326+ 文件 / 1.05GB** |

## 9. 后续 (W17+)

- **W17**: AEGIS 升级 - Taint analysis (污点追踪)
- **W18**: SAST 进阶 - 类型流 + 跨文件数据流
- **W19**: 真实 patch via LLM (LLM 看 diff 自动生成 fix)
- **W20**: 跨项目 hook 链 (一个项目 commit -> 全部相关项目 CI)
- **W21**: Self-healing (CI fail -> 自动定位 -> 自动 PR)
- **W22**: 历史趋势持久化 (90 天 score 变化图)
