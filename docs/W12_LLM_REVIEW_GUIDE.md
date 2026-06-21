# W12 阶段交付 - LLM Code Review Bot

## 范围
W12 实现 **LLM Code Review Bot**, 自动评审 PR 变更。复用 W1 的 LLM 抽象层 (LiteLLM 5 provider) + 启发式 mock 兜底。

| 模块 | 文件 | 关键能力 |
|------|------|----------|
| Diff 解析 | `mg/llm_review.py` (DiffParser) | git diff 文本 → 文件级变更 (hunk, added/removed) |
| 启发式评审 | `mg/llm_review.py` (MockReviewer) | 6 维度规则: eval/exec/shell=True/bare except/print/debug |
| LLM 评审 | `mg/llm_review.py` (LLMReviewer) | 单文件 prompt → JSON 评审, 6 维度评分 |
| 报告生成 | `mg/llm_review.py` (ReviewReporter) | markdown + JSON 双输出 |
| CLI 入口 | `scripts/llm_review.py` | git diff 拉取 + 评审 + 退出码 |
| 测试 | `tests/test_llm_review.py` | 21/21 全过 |

**总测试: 21/21 全过**

---

## 1. 架构

```
PR diff (git diff)
    ↓
DiffParser
    ↓
[FileDiff, FileDiff, ...]
    ↓
BaseReviewer (LLMReviewer | MockReviewer)
    ↓
[FileReview, FileReview, ...]
    ↓
ReviewReporter
    ↓
{markdown, json}
```

---

## 2. 6 评审维度

| 维度 | 启发式规则 (mock) | LLM 评审增强 |
|------|-------------------|-------------|
| 代码质量 | 重复 print/debug 残留 | 命名/复杂度/重复 |
| 安全性 | eval/exec/shell=True/pickle | XSS/SQLi/SSRF/Path Traversal |
| 性能 | 无 | O(n^2)/N+1/内存泄漏/同步阻塞 |
| 可读性 | 缺 docstring | 命名/类型/格式 |
| 测试覆盖 | 新代码无 tests/ | 边界用例/集成测试 |
| 错误处理 | bare except: pass | 异常吞掉/SWALLOW |

---

## 3. Diff 解析

```python
from mg.llm_review import DiffParser

parser = DiffParser()
files = parser.parse(git_diff_output)
# [FileDiff(path='mg/foo.py', hunks=[DiffHunk(...)], added_count=6, removed_count=0, is_new=True), ...]
```

支持的 diff 格式:
- `diff --git a/... b/...` - 文件切换
- `new file` / `deleted file` - 标记
- `@@ -X,Y +A,B @@` - hunk 头
- `+` / `-` / ` ` - 增/删/上下文

---

## 4. LLM 评审 (有 LLM 时)

```python
from mg.llm_review import LLMReviewer, ReviewReporter

reviewer = LLMReviewer(model_name="gpt-4o")
reports = reviewer.review_batch(file_diffs)
# [FileReview(score=85, findings=[...]), ...]
```

**Prompt 模板** (在 `LLMReviewer.PROMPT_TEMPLATE`):
- 文件路径 + +/- 行数
- 完整代码片段
- 6 维度评分 (0-10)
- JSON 格式严格输出
- 中文 / 简明扼要 / 重复合并

**降级策略**:
- 无 API key / 网络失败 → MockReviewer
- LLM 输出非 JSON → 解析失败 → 75 分默认

---

## 5. CLI 用法

```bash
# 评审当前 commit 跟上一个的 diff
python scripts/llm_review.py

# 评审指定 diff 文本
python scripts/llm_review.py --diff patch.diff

# 强制 mock (不开 LLM)
python scripts/llm_review.py --mock

# 输出 JSON + markdown
python scripts/llm_review.py --output report.json --markdown report.md

# 自定义阈值
python scripts/llm_review.py --min-score 80 --max-critical 0 --max-high 5
```

**退出码**:
- 0 = pass
- 1 = score < min-score / critical 超 / high 超

---

## 6. 输出格式

### Markdown
```markdown
## ✅ LLM Code Review — 85/100

> 发现 2 个 high

### Summary
- Files reviewed: 3
- Critical findings: 0
- High findings: 2
- Praise: 1
- Duration: 1234ms
- Model: gpt-4o

### Dimensions
| 维度 | 分数 |
|------|------|
| 代码质量 | 90/100 |
| 安全性 | 60/100 |
...

### ⚠️ `mg/bad.py` (80/100)
- 🟠 **HIGH** [安全性] 使用 eval/exec (`mg/bad.py:3`)
  - 细节: `eval(user_input)` 可能执行任意代码
  - 💡 用 ast.literal_eval 或专门的解析库
```

### JSON
```json
{
  "overall_score": 85,
  "duration_ms": 1234,
  "dimensions": {"security": 60, "quality": 90, ...},
  "model": "gpt-4o",
  "files": [
    {
      "file": "mg/bad.py",
      "score": 80,
      "findings": [
        {"severity": "high", "title": "...", "line": 3, "suggestion": "..."}
      ]
    }
  ]
}
```

---

## 7. 跟 CI 网关集成

```python
# ci_gate.py 加一个 LLM review stage
from mg.llm_review import review_diff
r = review_diff(diff_text=open("pr.diff").read(), use_llm=not args.mock)
# 评分加入 ci_gate 总分
```

或者独立 stage (W12.5 后续可加):
```python
# scripts/ci_gate.py 加 LLM review stage
# 权重 15 (次于 CROSS 35, 跟 AEGIS 25 接近)
```

---

## 8. 关键 bug 修复 (这轮值得记)

1. **hunk header `+0,0` 算成 added line** — 修: parser 跳过 `+++` `---` 行
2. **testing finding 污染 clean 状态** — 修: 评分后判定 (>90 分不加)
3. **readability finding 提前 append** — 修: 移到评分后判断

---

## 9. 累计 (W1-W12)

- **165** 个 .py 模块 (新增 llm_review.py)
- **38** 个 test 文件 (新增 test_llm_review 21)
- **56** 个脚本 (新增 llm_review.py)
- **13** 个文档
- **528+** 测试零回归
- F 盘备份: **1280+ 文件 / 1.04GB**
- **3** 趋势快照
- **1** 个 HTML dashboard
- **4** 个 CI 配置

---

## 10. 后续 (W13+)

- W13: LLM review 集成到 CI 网关 (5 stage 评分)
- W14: 性能回归跟踪 (perf 基准)
- W15: 安全扫描 (bandit + trivy 自研版)
- W16: 自动修复 (LGTM bot + patch 生成)
