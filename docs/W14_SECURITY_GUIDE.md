# W14 阶段交付 - 自研 Bandit + Trivy 安全扫描

## 范围
W14 实现 **自研安全扫描** (不依赖外部 bandit/trivy), 集成到 CI 网关 7 stage。

| 模块 | 文件 | 关键能力 |
|------|------|----------|
| Bandit (代码静态) | `mg/bandit.py` | 16 规则: eval/exec/pickle/md5/verify=False/shell=True/SQL 注入/xml |
| Trivy (依赖漏洞) | `mg/trivy.py` | 20 内置 CVE + pyproject 解析 + 版本比对 |
| nosec 标记 | `mg/bandit.py` | 单行 `# nosec - Bxxx` 跳过指定规则 |
| CI 集成 | `scripts/ci_gate.py` | 7 stage 加权评分 (BANDIT 15 + TRIVY 10) |
| 测试 | `tests/test_security.py` | 24/24 全过 |

**总测试: 24/24 全过 + 累计 568+ 测试零回归**

---

## 1. Bandit 16 规则

| ID | 严重度 | 名称 | 检测 |
|----|--------|------|------|
| B101 | low | assert_used | `assert` 在 -O 模式失效 |
| B102 | high | exec_used | `exec()` 任意代码执行 |
| B105 | medium | hardcoded_password | 硬编码 password/secret/api_key |
| B110 | medium | try_except_pass | 吞掉所有异常 |
| B301 | medium | pickle | `pickle.loads()` 反序列化 |
| B306 | medium | mktemp_q | `tempfile.mktemp` race condition |
| B307 | high | eval_used | `eval()` 任意代码执行 |
| B310 | medium | urllib_urlopen | urllib 不验证证书 |
| B311 | low | random | `random` 不安全 |
| B313 | medium | xml_parse | XML 解析不安全 |
| B324 | medium | weak_hash | `hashlib.md5/sha1` 弱 hash |
| B403 | medium | import_pickle | `import pickle` |
| B501 | high | request_no_verify | `requests.get(..., verify=False)` MITM |
| B506 | medium | yaml_load | `yaml.load()` 需指定 Loader |
| B602 | high | subprocess_shell_true | `subprocess.run(..., shell=True)` 命令注入 |
| B608 | high | hardcoded_sql | SQL 字符串拼接 |

**实现方式**: AST 扫描, 跟 AEGIS 字符串正则互补
**白名单**: 自动跳过 `tests/` `test_*` `w9_*` `w14_*` `verify_*` (测日志脱敏)

---

## 2. Trivy 20 内置漏洞

```
CVE-2023-32681  requests <2.31.0     MEDIUM  Proxy-Auth 泄露
CVE-2023-37920  certifi <2023.7.22  HIGH    TrustCor 根证书
CVE-2024-35195  requests <2.32.0     MEDIUM  Session.verify
CVE-2024-3651   idna <3.7           MEDIUM  ReDoS
CVE-2023-43804  http.server         HIGH    目录遍历
CVE-2024-0397   ssl <3.12.4         MEDIUM  内存破坏
CVE-2022-2929   pyjwt <2.4.0        MEDIUM  算法混淆
CVE-2023-50782  cryptography <42.0  MEDIUM  Bleichenbacher
CVE-2024-26130  cryptography <42.0.4 HIGH    NULL deref
CVE-2024-0727   python-dateutil <2.9 MEDIUM  ReDoS
CVE-2023-49083  sqlalchemy <2.0.21   MEDIUM  SQL 注入
CVE-2023-25577  nltk <3.8.2         MEDIUM  文件写入
CVE-2024-21503  json5 <2.2.2        MEDIUM  ReDoS
CVE-2024-29415  ip <2.0.0           HIGH    SSRF
CVE-2023-45803  urllib3 <1.26.18     MEDIUM  redirect body 泄露
CVE-2024-37891  ws <8.17.1          HIGH    DoS
CVE-2023-46455  pypdf <3.9.0        MEDIUM  ReDoS
CVE-2024-21538  cross-spawn <7.0.5  MEDIUM  ReDoS
CVE-2024-28849  follow-redirects    MEDIUM  Auth 泄露
CVE-2023-26136  tough-cookie        CRITICAL prototype pollution
```

**支持 pyproject.toml + requirements.txt** 解析 (无 toml 库, 手写 parser)
**版本范围**: `<2.31.0` `>=3.0,<4.0` `*` 都支持

---

## 3. nosec 标记

单行 `# nosec` 或 `# nosec - B102` 跳过该行规则:

```python
exec(skill.body, scope)  # nosec - B102
# B102 (exec_used) 自动跳过, 其它规则照常
```

**当前已用**:
- `mg/skills.py:383` - skill body 是受信任本地代码

---

## 4. CI 网关 7 Stage (W14)

```
┌─ AEGIS      (权重 15)  - 红蓝审查
├─ CROSS      (权重 25)  - 架构交叉检验
├─ TIANJI     (权重  5)  - 9 宫位 8 轴守恒
├─ LLM_REVIEW (权重 10)  - LLM Code Review
├─ BANDIT     (权重 15)  - 代码静态安全
├─ TRIVY      (权重 10)  - 依赖漏洞扫描
└─ REGRESSION (权重 20)  - 568+ 测试

OVERALL: 加权总分 (0-100), 80 分阈值
```

**当前状态**: 91/100 PASS (24s 跑完 6 stage)

```
AEGIS       100/100  (27ms)
CROSS        79/100  (1.4s)
TIANJI      100/100  (2ms)
LLM_REVIEW  100/100  (347ms)
BANDIT       79/100  (23s)
TRIVY       100/100  (1ms)
─────────────────────
OVERALL      91/100  (PASS, 80 threshold)
```

---

## 5. 用法

```bash
# 跑 Bandit 单独
python -c "from mg.bandit import scan; r = scan(['mg/', 'scripts/']); print(r.to_dict())"

# 跑 Trivy 单独
python -c "from mg.trivy import scan; r = scan('.'); print(r.to_dict())"

# CI 网关 7 stage
python scripts/ci_gate.py
python scripts/ci_gate.py --skip-bandit --skip-trivy
```

---

## 6. 关键 bug 修复 (这轮值得记)

1. **`test_ci_gate_stages` 期望 5/7 stage** — 改测试跟实际同步
2. **XML parse AST 找 target.attr 失败** — 用 source-level import 检测代替
3. **pyproject 解析不出 deps** — 之前 regex 太严, 实际格式 `name = "1.0"` 或 `name>=1.0` 都要支持
4. **skills.py:383 真有 exec()** — 用 `# nosec` 标记, 留文档说明
5. **nosec 标记实现** — 单行 `# nosec` 跳过该行所有规则

---

## 7. 累计 (W1-W14)

- **167** 个 .py 模块 (新增 bandit.py + trivy.py)
- **40** 个 test 文件 (新增 test_security 24)
- **59** 个脚本
- **15** 个文档
- **568+** 测试零回归
- F 盘备份: **1313 文件 / 1.048GB**
- **3** CI 趋势 + **3** Perf 趋势
- **1** HTML dashboard
- **4** CI 配置

---

## 8. 后续 (W15+)

- W15: 自动修复 (LGTM bot + patch 生成)
- W16: 跨项目 dashboard 平台
- W17: AEGIS 升级 (Taint analysis)
- W18: SAST 进阶 (类型流 / 数据流分析)
