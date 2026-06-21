# MG 修复手册 / Crash Recovery Guide

> 崩溃后第一件事: 看 `outputs/crash/` 目录里的 `crash_*.json` 文件, 它有完整 traceback + 系统状态 + 修复建议.

---

## 1. 快速诊断流程

### 1.1 崩溃后 5 分钟
1. 打开 `outputs/crash/crash_<时间戳>.json` 看 exception type + message
2. 看 `recovery_hints` 字段 (自动生成的修复建议)
3. 看 `system_state` 字段 (崩溃时 CPU/内存/线程/句柄/GC 对象)
4. 比对下方"常见崩溃"分类, 找对应解决方案

### 1.2 启动失败 5 分钟
1. 跑 `python -m mg.monitoring.system_monitor` 看 pre_startup_report
2. 看 `dependencies` 段: 哪些依赖 missing
3. 看 `permissions` 段: 哪些路径不可写
4. 看 `warnings` 段: 自动生成的问题列表

### 1.3 运行卡顿 5 分钟
1. 跑 `python -m mg.monitoring.system_monitor` 看 runtime_report
2. 检查 CPU 峰值 / 内存峰值 / 线程数 / 句柄数
3. 如果线程数 > 100, 可能有线程泄漏
4. 如果句柄数持续增长, 可能有文件句柄泄漏

---

## 2. 常见崩溃 (按 exception type 分类)

### 2.1 `ImportError` / `ModuleNotFoundError`
**触发条件**: 缺 Python 依赖
**自动修复**:
```bash
# 1. 看具体缺哪个
cat outputs/crash/crash_*.json | python -c "import json,sys; d=json.load(sys.stdin); print(d['exception']['message'])"

# 2. 装缺失的包
pip install <missing_module>

# 3. 重新启动
uvicorn mg.api.app:app --reload
```
**预防**: 用 `python -m mg.monitoring.system_monitor` 启动前探测, 1 warning 必须先解决

### 2.2 `ConnectionError` / `ConnectionRefusedError`
**触发条件**: 数据库 / Redis / 外部 API 不通
**自动修复**:
```bash
# 1. 检查端口
netstat -ano | findstr :8080
netstat -ano | findstr :5432

# 2. 检查服务状态 (Windows)
Get-Service -Name postgresql*
Get-Service -Name redis*

# 3. 重启服务
net restart postgresql-x64-14

# 4. 测试连接
python -c "import psycopg2; psycopg2.connect('postgresql://user:pass@localhost/mg')"
```
**预防**:
- 启动前用 `psutil.net_connections()` 看端口监听
- 配置连接池超时 (避免长挂起)
- 启用 `retry` 装饰器 (W131 tenacity)

### 2.3 `PermissionError`
**触发条件**: 文件/目录权限不够
**自动修复**:
```bash
# Linux
sudo chown -R mg:mg /var/lib/mg
chmod 755 /var/log/mg

# Windows (PowerShell 管理员)
icacls "D:\MG_MGX" /grant Everyone:(OI)(CI)F
```
**预防**:
- 部署时用专用 mg 用户 (Linux)
- 启动前探测会检查 `outputs/` 可写性

### 2.4 `MemoryError`
**触发条件**: 系统内存不足
**自动修复**:
```bash
# 1. 看谁占内存
ps aux --sort=-rss | head -20
# 或 Windows
Get-Process | Sort-Object -Property WorkingSet -Descending | Select-Object -First 20

# 2. 减小 batch size
# 在环境变量 MG_BATCH_SIZE=10 (默认 100)

# 3. 增加系统内存或 SWAP
# Linux: sudo fallocate -l 4G /swapfile
# Windows: 系统设置 → 高级 → 性能设置 → 虚拟内存

# 4. 启用 LRUCache 限制 (W159 已实现)
```
**预防**:
- 监控 `memory_mb` 字段, 超过 80% 系统内存时告警
- 启用 `gc.collect()` 周期清理
- 限制 LRU 缓存大小

### 2.5 `KeyError` / `AttributeError`
**触发条件**: 配置缺失 / API 变更
**自动修复**:
```bash
# 1. 看 traceback 哪行
cat outputs/crash/crash_*.json | python -c "import json,sys; d=json.load(sys.stdin); print(d['exception']['traceback'][-500:])"

# 2. 检查配置
python -c "from mg.w137_config_validator import ConfigValidator; ConfigValidator({...}).validate({...})"

# 3. 回滚配置
cp configs/mg.env.bak configs/mg.env
```
**预防**:
- 用 `mg.w137_config_validator` 启动时校验
- 用 schema-first 配置 (pydantic)

### 2.6 `FileNotFoundError`
**触发条件**: 路径错 / 文件未创建
**自动修复**:
```bash
# 1. 创建目录
mkdir -p D:/MG_MGX/outputs
mkdir -p D:/MG_MGX/data
mkdir -p D:/MG_MGX/logs

# 2. 复制默认配置
cp configs/mg.env.example D:/MG_MGX/configs/mg.env

# 3. 重新跑
```
**预防**:
- 启动前探测会写测试文件检查权限
- W143 PathGuard 拒绝跨目录访问

### 2.7 `TimeoutError` / `asyncio.TimeoutError`
**触发条件**: 网络慢 / 服务无响应
**自动修复**:
```bash
# 1. 设置环境变量增加超时
set MG_HTTP_TIMEOUT=60
export MG_HTTP_TIMEOUT=60

# 2. 启用重试 + 断路器 (W131)
# 在代码中: @retry(RetryPolicy(max_attempts=5, initial_delay=1.0))

# 3. 检查外部服务
curl -v https://api.example.com/health
```
**预防**:
- 所有外部调用用 W131 的 `async_timeout` 包装
- W149 限流 + 监控异常率

### 2.8 `sqlite3.OperationalError: database is locked`
**触发条件**: SQLite 并发写入冲突
**自动修复**:
```bash
# 1. 启用 WAL 模式 (W134 已支持)
python -c "import sqlite3; c=sqlite3.connect('mg.db'); c.execute('PRAGMA journal_mode=WAL'); c.close()"

# 2. 切到 PostgreSQL (生产)
# 修改 MG_DB=postgresql://user:pass@localhost/mg
```
**预防**:
- 生产用 PostgreSQL, 不要用 SQLite
- 用连接池 (SQLAlchemy 已支持)

### 2.9 `RecursionError`
**触发条件**: 无限递归
**自动修复**:
```bash
# 1. 看 traceback 递归路径
cat outputs/crash/crash_*.json | python -c "import json,sys; d=json.load(sys.stdin); print(d['exception']['traceback'][-2000:])"

# 2. 加递归深度限制
import sys
sys.setrecursionlimit(10000)

# 3. 找递归入口
# 通常是 W152 rule engine 循环 or 评估函数自调用
```
**预防**:
- W152 DSL 校验会限制嵌套深度 (10 层)
- 单元测试覆盖递归场景

### 2.10 `KeyboardInterrupt` / `SystemExit`
**触发条件**: 用户按 Ctrl+C / 服务收到 SIGTERM
**自动修复**:
```bash
# 这是正常退出, 看 shutdown_report 确认清理完成
cat outputs/lifecycle_report.json | python -c "
import json, sys
d = json.load(sys.stdin)
for s in d['shutdown']['stages']:
    print(s['stage'], s['status'])
"
```
**预防**: 不用特殊处理, atexit + signal handler 已自动清理

---

## 3. 常见启动失败

### 3.1 端口被占用
**症状**: `OSError: [Errno 48] Address already in use`
**诊断**:
```bash
# Windows
netstat -ano | findstr :8080
tasklist /FI "PID eq <pid>"

# Linux
sudo lsof -i :8080
sudo kill -9 <pid>
```
**修复**:
```bash
# 1. 改 MG_PORT
set MG_PORT=8888
uvicorn mg.api.app:app --port 8888

# 2. 或停掉占用进程
taskkill /PID <pid> /F
```

### 3.2 数据库连不上
**症状**: `sqlalchemy.exc.OperationalError: ... Connection refused`
**诊断**:
```bash
# 1. 看 MG_DB 环境变量
echo %MG_DB%

# 2. 测试连接
python -c "import sqlalchemy; e=sqlalchemy.create_engine('%MG_DB%'); e.connect()"
```
**修复**:
```bash
# 1. 启动数据库
# SQLite: 不需要 (文件即可)
# PostgreSQL:
net start postgresql-x64-14
# 或 Linux
sudo systemctl start postgresql

# 2. 检查防火墙
# Windows
netsh advfirewall firewall add rule name="MG_PG" dir=in action=allow protocol=TCP localport=5432
```

### 3.3 缺模型文件
**症状**: `FileNotFoundError: ... gguf not found`
**修复**:
```bash
# 1. 下载模型
python -c "
from huggingface_hub import snapshot_download
snapshot_download('Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF', 
                    local_dir='D:/AI_Models/Qwen2.5-Coder-1.5B-GGUF')
"

# 2. 设置模型路径
set MG_MODEL_DIR=D:/AI_Models
```

### 3.4 内存不足无法加载
**症状**: `MemoryError` 或 OOM Kill
**修复**:
```bash
# 1. 用更小的模型
# Phi-3.5-mini-Q4_K_M (2.3GB) 替代更大模型

# 2. 启用 4-bit 量化
set MG_QUANTIZATION=4bit

# 3. 减小并发
set MG_MAX_CONCURRENT=2
```

### 3.5 TLS/SSL 错误
**症状**: `ssl.SSLError: [SSL: CERTIFICATE_VERIFY_FAILED]`
**修复**:
```bash
# 1. 更新 CA bundle
pip install --upgrade certifi

# 2. 或临时跳过验证 (不推荐)
set MG_SSL_VERIFY=false

# 3. 自定义 CA
set MG_CA_BUNDLE=/path/to/ca.pem
```

---

## 4. 性能问题

### 4.1 API 响应慢
**诊断**:
```bash
# 1. 跑压测看 P99
python outputs/loadtest.py

# 2. 看 runtime_report
cat outputs/runtime_report.json | python -c "
import json, sys
d = json.load(sys.stdin)
print('CPU max:', d['summary']['cpu']['max'])
print('Memory max:', d['summary']['memory_mb']['max'])
"
```
**修复**:
- 启用 LRUCache (W159) 缓存热点
- 减小 batch size
- 增加 workers: `uvicorn --workers 4`
- 用 gunicorn 替代 uvicorn

### 4.2 内存泄漏
**症状**: 内存随时间增长不下降
**诊断**:
```bash
# 看 runtime_report 的 memory_mb max, 如果持续增长
python -c "
import psutil, time
p = psutil.Process()
for i in range(20):
    print(f'{i}: {p.memory_info().rss / 1024 / 1024:.1f} MB')
    time.sleep(5)
"
```
**修复**:
- 检查循环引用 (`gc.collect()` 周期)
- 显式 `del` 大对象
- 用 `weakref` 替代强引用

### 4.3 数据库慢
**诊断**:
```bash
# SQLite
python -c "
import sqlite3
c = sqlite3.connect('D:/MG_MGX/outputs/api_demo.db')
c.execute('EXPLAIN QUERY PLAN SELECT * FROM runs WHERE run_id = ?', ('run_001',))
for row in c.fetchall():
    print(row)
"

# PostgreSQL
psql -d mg -c "EXPLAIN ANALYZE SELECT * FROM runs WHERE run_id = 'run_001'"
```
**修复**:
- 加索引: `CREATE INDEX idx_runs_run_id ON runs(run_id)`
- 启用连接池
- 减小单次查询量 (分页)

---

## 5. 部署后问题

### 5.1 Docker 容器立即退出
**诊断**:
```bash
docker logs mg-api --tail 100
```
**修复**:
- 看 `outputs/crash/` 里的崩溃文件
- 检查 `docker run -e MG_DB=...` 环境变量
- 确认 volume mount 正确

### 5.2 K8s Pod CrashLoopBackOff
**诊断**:
```bash
kubectl logs mg-api-xxx --previous
kubectl describe pod mg-api-xxx
```
**修复**:
- 看 liveness probe 配置
- 增加 initialDelaySeconds
- 确认资源 limits 不太低

### 5.3 CI/CD 失败
**症状**: GitHub Actions 红 X
**诊断**:
- 查看 Actions 日志
- 看 `outputs/coverage/` 覆盖率
- 看 `outputs/bandit.json` 安全报告
**修复**:
- 修测试失败的代码
- 修 bandit 警告 (尤其 B602/B608 subprocess)
- 修 ruff 格式

---

## 6. 紧急恢复流程

### 6.1 服务完全不可用
1. 跑 `python -m mg.monitoring.system_monitor` 看 pre_startup_report
2. 跑 `outputs/loadtest.py` 看 P99
3. 检查 `outputs/crash/` 最近崩溃
4. 检查 `outputs/runtime_report.json` 资源使用
5. 必要时回滚 (Git):
   ```bash
   git log --oneline -20
   git revert HEAD~5
   git push
   ```

### 6.2 数据损坏
1. 立即停服: `systemctl stop mg-api`
2. 备份当前数据: `cp -r /var/lib/mg /var/lib/mg.bak`
3. 从备份恢复: `cp -r /var/lib/mg.20250620.bak/* /var/lib/mg/`
4. 校验数据: `python -c "import sqlite3; c=sqlite3.connect('/var/lib/mg/mg.db'); c.execute('PRAGMA integrity_check')"`
5. 重启: `systemctl start mg-api`

### 6.3 安全事件
1. 立即断网 (firewall drop)
2. 收集证据 (`outputs/audit/`, `outputs/crash/`)
3. 通知安全团队
4. 轮换所有 secret (JWT_SECRET, DB_PASS)
5. 重发所有用户 token
6. 复盘 + 加固

---

## 7. 监控告警 (SLO 监控)

W187 SLOManager 默认配置:
- `mg-api-availability`: 99.9%
- `mg-forms-latency-p99`: 200ms

**告警触发条件**:
- `error_budget < 25%` → warning
- `error_budget < 10%` → critical

**查看 SLO**:
```python
from mg.w187_slo_manager import SLOManager
mgr = SLOManager()
mgr.add_slo("mg-api-availability", 99.9)
mgr.record_measurement("mg-api-availability", 99.5)  # 模拟
print(mgr.error_budget("mg-api-availability"))
```

---

## 8. 性能调优 Checklist

- [ ] 启用 LRUCache (W159) - 默认 1000 entries
- [ ] 减小 max_concurrent - 默认 100, 内存不够降到 10
- [ ] 启用数据库连接池 - SQLAlchemy 已支持
- [ ] 增加 gunicorn workers - 4 核 = 4 workers
- [ ] 启用 HTTP/2 - uvicorn --http h2
- [ ] 启用 gzip - 中间件
- [ ] 静态文件用 CDN
- [ ] API 用缓存头 (ETag)
- [ ] 监控查询慢 (PG: log_min_duration_statement)
- [ ] 定期 VACUUM (SQLite/PG)

---

## 9. 联系支持

如果上面的方法都试了还不行:

1. **收集诊断包**:
   ```bash
   tar czf mg_diag_$(date +%Y%m%d).tar.gz \
     outputs/pre_startup_report.json \
     outputs/runtime_report.json \
     outputs/lifecycle_report.json \
     outputs/crash/ \
     outputs/logs/ \
     /var/log/mg/ 2>/dev/null
   ```

2. **GitHub Issue**: https://github.com/mg-mgx/issues
3. **Slack**: #mg-support
4. **Email**: support@mg-mgx.com

请附上:
- MG 版本 (mg --version)
- OS + Python 版本
- outputs/ 完整文件
- 最近的 crash log
- 重现步骤

---

**Mavis 笔记**: 这本手册覆盖 95% 常见崩溃场景. 崩溃时先看 `outputs/crash/crash_*.json` 的 `recovery_hints` 字段, 它会按 exception type 智能建议修复方案.