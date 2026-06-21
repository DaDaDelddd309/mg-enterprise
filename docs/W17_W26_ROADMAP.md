# MG_MGX 长计划 (W17-W26)

## 原则
- 每个 W = 5 个工作日 (D1-D5)
- 每个 W 收尾 = 回归测试 + F 盘备份 + 文档
- 每 2-3 个 W 必跑一次 AEGIS 红蓝 + 交叉检验
- 总目标: 6 个月内对标国际大厂 (OpenHands / Adept / Devin / Anthropic Computer Use)

## 路线图

### W17: AEGIS 升级 - Taint Analysis (污点追踪)
- D1: TaintSource / TaintSink / TaintPath 数据结构
- D2: 入口点识别 (input()/sys.argv/file()/os.environ/urlopen)
- D3: 出口点识别 (eval/exec/subprocess.run/cur.execute/open()w/sql)
- D4: 路径追踪 (BFS, AST 节点 propagation)
- D5: 测试 + 文档 + 备份
- 目标: 跨函数污点追踪, 找 B608/SQL 注入/命令注入的源头

### W18: SAST 进阶 - 类型流 + 跨文件
- D1: TypeFlowAnalyzer (literal type 推断)
- D2: CrossFileResolver (import chain)
- D3: 5 个新规则 (Pydantic miss/None deref/list index out of bound)
- D4: 集成 Bandit (新增 5 规则)
- D5: 测试 + 文档 + 备份

### W19: LLM 真 patch 生成
- D1: DiffParser 升级 (unified diff)
- D2: LLM Patch Generator (prompt 模板 + few-shot)
- D3: 规则 patch 兜底 (规则先生, LLM 补)
- D4: 真实 patch 写回文件 + git diff 输出
- D5: 测试 + 文档 + 备份
- 依赖: LLM (Mock 兜底, 真 LLM 网通时启用)

### W20: Self-Healing
- D1: CI fail 自动定位 (从 ci_gate.json 找根因)
- D2: Auto-fix pipeline (find -> patch -> test -> re-CI)
- D3: Loop guard (max 3 轮, 避免无限)
- D4: PR 自动创建 (mock, 不真用 git)
- D5: 测试 + 文档 + 备份
- 目标: 一条命令 `mg heal <project>` 修到 PASS

### W21: 跨项目 hook 链
- D1: Repo 注册 (project -> path mapping)
- D2: Cross-hook (一个 project commit -> 触发相关项目 CI)
- D3: 依赖图 (project A 改 API -> 自动 CI project B/C)
- D4: 跨项目 dashboard 升级 (含依赖关系)
- D5: 测试 + 文档 + 备份

### W22: 90 天趋势持久化
- D1: History DB (SQLite)
- D2: 每日 cron 跑 CI + 写历史
- D3: Trend 渲染 (折线图 SVG)
- D4: Anomaly detection (突降 > 10% 告警)
- D5: 测试 + 文档 + 备份

### W23: 国际化 + 多语言错误
- D1: i18n 升级 (zh-CN/en-US/ja-JP 3 套)
- D2: 错误码系统 (MGE001-MGE999)
- D3: ErrorMessage 多语言
- D4: CLI `--lang` 参数
- D5: 测试 + 文档 + 备份

### W24: Operator 生态 (12 个补全)
- D1: 4 桌面 operator (clipboard/ocr/desktop/notification)
- D2: 4 文件 operator (zip/tar/pdf/word)
- D3: 4 网络 operator (http/dns/whois/geoip)
- D4: Operator registry 自动发现
- D5: 测试 + 文档 + 备份

### W25: Skeleton Template v2
- D1: 50 个内置骨架 (旅游/美食/学习/工作/健康/创作)
- D2: 10 种 persona (暖男/专业/干练/技术宅/...)
- D3: Skeleton 渲染器 (Jinja2)
- D4: Skeleton marketplace
- D5: 测试 + 文档 + 备份

### W26: 终极整合 + Roadmap 收官
- D1: 性能压测 (1000 workflow 跑)
- D2: 文档全整理 (40+ 篇)
- D3: Dockerfile + 离线包
- D4: 用户手册 + Demo 视频
- D5: 最终交付 + 6 月 Roadmap 完结

## 6 月累计目标
- **90+ .py 模块** (已有 170)
- **1200+ 测试** (已有 639)
- **80+ 脚本**
- **30+ 文档**
- **0 外部 SaaS 依赖** (除可选 LLM)
- **对标**: OpenHands 60% / Devin 50% / Adept 55%
