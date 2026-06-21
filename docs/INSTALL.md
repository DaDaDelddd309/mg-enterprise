# MG 安装手册 / Installation Guide

> 适用: MG Enterprise v1.0.0+ | 平台: Windows 10/11, Linux (Ubuntu 20.04+/CentOS 8+), macOS 12+ | Python 3.10+

---

## 1. 系统要求

### 1.1 最低配置
| 项目 | 最低 | 推荐 |
| --- | --- | --- |
| CPU | 4 核 | 8 核+ |
| 内存 | 8 GB | 16 GB+ |
| 磁盘 | 20 GB 可用 | 100 GB+ SSD |
| Python | 3.10 | 3.12 |
| 网络 | 1 Gbps | 10 Gbps |

### 1.2 操作系统
- **Windows**: 10 (1809+), 11, Server 2019+
- **Linux**: Ubuntu 20.04 LTS+, CentOS Stream 8+, Debian 11+
- **macOS**: 12 Monterey+

### 1.3 外部依赖
- **数据库**: SQLite (默认, 免安装) 或 PostgreSQL 13+
- **LLM 推理** (可选): LM Studio / Ollama + Qwen2.5-Coder-1.5B-Instruct
- **ASR/TTS** (可选): Whisper + GPT-SoVITS

---

## 2. 安装方式

MG 提供 4 种安装方式, 按推荐顺序:

### 方式 1: pip 安装 (推荐)

```bash
# 1. 创建虚拟环境
python -m venv venv_mg
# Windows
venv_mg\Scripts\activate
# Linux/macOS
source venv_mg/bin/activate

# 2. 升级 pip
python -m pip install --upgrade pip

# 3. 安装 MG (从 PyPI)
pip install mg-enterprise

# 4. (可选) 安装 LLM/ASR/TTS 依赖
pip install mg-enterprise[full]

# 5. 验证安装
python -c "import mg; print(mg.__version__)"
```

### 方式 2: 源码安装 (开发)

```bash
# 1. 克隆
git clone https://github.com/mg-mgx/mg-enterprise.git
cd mg-enterprise

# 2. 创建虚拟环境
python -m venv venv_mg
source venv_mg/bin/activate  # 或 venv_mg\Scripts\activate (Windows)

# 3. 安装依赖
pip install -e ".[dev,test,full]"

# 4. 验证
python -m mg.monitoring.system_monitor
```

### 方式 3: Docker (生产推荐)

```bash
# 1. 拉镜像
docker pull mg-mgx/enterprise:1.0.0

# 2. 启动
docker run -d --name mg-api \
  -p 8080:8080 \
  -v /var/lib/mg/data:/data \
  -v /var/lib/mg/models:/models \
  -v /var/log/mg:/logs \
  -e MG_ENV=production \
  -e MG_DB=postgresql://mg:pass@db:5432/mg \
  mg-mgx/enterprise:1.0.0

# 3. (可选) docker-compose
curl -O https://raw.githubusercontent.com/mg-mgx/mg-enterprise/main/docker-compose.yml
docker-compose up -d
```

### 方式 4: 离线安装 (内网/无网)

```bash
# 1. 在有网机器下载所有依赖
pip download mg-enterprise[full] -d ./mg_deps/

# 2. 拷贝到目标机器

# 3. 离线安装
pip install --no-index --find-links=./mg_deps/ mg-enterprise
```

### 方式 5: Windows MSI 安装包 (桌面用户)

1. 下载 `MG_Enterprise_1.0.0_x64.msi` (从官网)
2. 双击安装
3. 选择安装路径 (默认 `C:\Program Files\MG Enterprise`)
4. 安装完成后, 桌面会有 "MG Enterprise" 快捷方式
5. 启动: 双击快捷方式 / 开始菜单 → MG Enterprise

### 方式 6: Linux deb/rpm 包

```bash
# Ubuntu/Debian
wget https://github.com/mg-mgx/mg-enterprise/releases/download/v1.0.0/mg-enterprise_1.0.0_amd64.deb
sudo dpkg -i mg-enterprise_1.0.0_amd64.deb
sudo apt-get install -f  # 自动解决依赖

# CentOS/RHEL
wget https://github.com/mg-mgx/mg-enterprise/releases/download/v1.0.0/mg-enterprise-1.0.0.x86_64.rpm
sudo yum install mg-enterprise-1.0.0.x86_64.rpm

# 启动 (作为 systemd 服务)
sudo systemctl start mg-enterprise
sudo systemctl enable mg-enterprise
```

---

## 3. Python 依赖

### 3.1 核心依赖 (必须)
```
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
pydantic>=2.5.0
sqlalchemy>=2.0.23
prometheus-client>=0.19.0
bcrypt>=4.1.0
cryptography>=41.0.0
PyJWT>=2.8.0
bleach>=6.1.0
aiohttp>=3.9.0
Pillow>=10.1.0
opencv-python>=4.8.0
beautifulsoup4>=4.12.0
PyYAML>=6.0.1
psutil>=5.9.0
```

### 3.2 可选依赖 (按需)
```
# LLM
openai>=1.0.0
vllm>=0.2.0  # GPU 推理

# ASR/TTS
openai-whisper>=20231117
TTS>=0.22.0

# 压测
locust>=2.20.0

# 监控
opentelemetry-api>=1.21.0
opentelemetry-sdk>=1.21.0

# 安全
cryptography>=41.0.0  # 已包含

# 文档
mkdocs>=1.5.0
mkdocs-material>=9.4.0
```

### 3.3 完整安装
```bash
pip install mg-enterprise[full]
# 等价于
pip install fastapi uvicorn pydantic sqlalchemy prometheus-client \
            bcrypt cryptography PyJWT bleach aiohttp Pillow opencv-python \
            beautifulsoup4 PyYAML psutil locust opentelemetry-api \
            opentelemetry-sdk mkdocs mkdocs-material
```

---

## 4. 验证安装

### 4.1 健康检查
```bash
# 1. CLI 检查
python -c "import mg; print(f'MG version: {mg.__version__}')"

# 2. 启动前环境探测
python -m mg.monitoring.system_monitor
# 期望: "Overall: OK" 或 0 warnings

# 3. 启动 API (前台)
uvicorn mg.api.app:app --port 8080

# 4. 另一终端检查健康
curl http://localhost:8080/health
# 期望: {"ok": true, "components": {...}, "uptime_seconds": ...}

# 5. 访问 OpenAPI 文档
open http://localhost:8080/docs
```

### 4.2 完整功能测试
```bash
# 1. 跑端到端
python -m mg.api.app  # (含 E2E demo)

# 2. 跑压测
python outputs/loadtest.py
# 期望: P99 < 500ms, success_rate > 80%

# 3. 跑单元测试
pytest tests/ -v --cov=mg
# 期望: 100% pass, 覆盖率 > 80%
```

---

## 5. 升级

### 5.1 升级 MG
```bash
# pip
pip install --upgrade mg-enterprise

# Docker
docker pull mg-mgx/enterprise:latest

# 源码
cd mg-enterprise
git pull
pip install -e . --upgrade
```

### 5.2 数据迁移
```bash
# 1. 备份
pg_dump mg > mg_backup_$(date +%Y%m%d).sql

# 2. 跑迁移
alembic upgrade head

# 3. 验证
python -c "
from mg.w134_persistence import make_engine, make_session_factory, Repository
e = make_engine('postgresql://mg:pass@localhost/mg')
sf = make_session_factory(e)
repo = Repository(sf)
print(f'users: {len(repo.list_users())}')
print(f'runs: {len(repo.list_runs())}')
"
```

---

## 6. 卸载

```bash
# pip
pip uninstall mg-enterprise

# Docker
docker stop mg-api
docker rm mg-api
docker rmi mg-mgx/enterprise:1.0.0

# 源码
cd mg-enterprise
pip uninstall mg-enterprise
rm -rf venv_mg/

# 清理数据
rm -rf /var/lib/mg/
rm -rf /var/log/mg/
```

---

## 7. 故障排除

详见 [TROUBLESHOOTING.md](TROUBLESHOOTING.md)

**快速诊断**:
```bash
# 1. 看崩溃
cat outputs/crash/crash_*.json | python -c "import json,sys; d=json.load(sys.stdin); print(d['exception']['type'], d['recovery_hints'])"

# 2. 看环境
python -m mg.monitoring.system_monitor

# 3. 看运行
cat outputs/runtime_report.json
```

---

## 8. 下一步

- 部署: [DEPLOY.md](DEPLOY.md)
- API 文档: http://localhost:8080/docs
- 故障: [TROUBLESHOOTING.md](TROUBLESHOOTING.md)
- 项目主页: https://github.com/mg-mgx/mg-enterprise