# MG 部署包 / Distribution Package

> MG Enterprise v1.0.0 完整部署包说明

---

## 1. 部署包总览

| 包类型 | 格式 | 适用 | 大小估计 |
| --- | --- | --- | --- |
| Python Wheel | `.whl` | pip / 通用 | ~10 MB |
| Source | `.tar.gz` | 源码 / 开发 | ~2 MB |
| Docker Image | `.tar` / Docker Hub | 容器化 | ~500 MB |
| Windows MSI | `.msi` | 桌面 / Windows Server | ~200 MB |
| Linux deb | `.deb` | Debian / Ubuntu | ~50 MB |
| Linux rpm | `.rpm` | CentOS / RHEL | ~50 MB |
| macOS pkg | `.pkg` | macOS | ~150 MB |
| K8s Helm Chart | `.tgz` | Kubernetes | ~5 KB |
| Terraform Module | `.tf` | 基础设施即代码 | ~10 KB |

---

## 2. Python Wheel (.whl)

### 2.1 构建
```bash
# 安装构建工具
pip install build twine

# 构建
cd mg-enterprise/
python -m build

# 产物
dist/
├── mg_enterprise-1.0.0-py3-none-any.whl
└── mg_enterprise-1.0.0.tar.gz
```

### 2.2 上传 PyPI
```bash
# 测试
twine upload --repository testpypi dist/*

# 正式
twine upload dist/*
```

### 2.3 用户安装
```bash
pip install mg-enterprise
# 或指定版本
pip install mg-enterprise==1.0.0
# 或完整版 (含 LLM/ASR/TTS)
pip install mg-enterprise[full]
```

### 2.4 验证
```bash
python -c "import mg; print(mg.__version__)"
# 期望: 1.0.0
```

---

## 3. Source (.tar.gz)

### 3.1 打包
```bash
cd mg-enterprise/
tar czf mg-enterprise-1.0.0.tar.gz \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  --exclude='.git' \
  --exclude='venv*' \
  --exclude='.pytest_cache' \
  --exclude='outputs/' \
  .

# 大小估计: ~2 MB
```

### 3.2 用户使用
```bash
tar xzf mg-enterprise-1.0.0.tar.gz
cd mg-enterprise-1.0.0/
pip install -e ".[full]"
```

---

## 4. Docker Image

### 4.1 构建
```bash
# 单架构
docker build -t mg-mgx/enterprise:1.0.0 .

# 多架构 (x86_64 + arm64)
docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t mg-mgx/enterprise:1.0.0 \
  --push .

# 离线包
docker save -o mg-enterprise-1.0.0.tar mg-mgx/enterprise:1.0.0
# 离线安装
docker load -i mg-enterprise-1.0.0.tar
```

### 4.2 Dockerfile
```dockerfile
# 见 k8s/Dockerfile (W122 生成的多阶段构建)
# 阶段 1: builder (装编译工具 + Python 依赖)
# 阶段 2: final (无编译器 + tini + non-root user)

# 镜像层:
# - python:3.12-slim base
# - gcc + libffi-dev + libssl-dev (builder only)
# - libssl3 + ca-certificates + tini (final)
# - gunicorn + uvicorn worker

# 镜像大小: ~500 MB
# 启动时间: < 3s
# 内存占用: ~150 MB (idle)
```

### 4.3 Docker Compose
```yaml
# docker-compose.yml
version: '3.8'
services:
  mg-api:
    image: mg-mgx/enterprise:1.0.0
    ports:
      - "8080:8080"
    environment:
      MG_ENV: production
      MG_DB: postgresql://mg:pass@db:5432/mg
      MG_JWT_SECRET: ${MG_JWT_SECRET}
    volumes:
      - mg-data:/data
      - mg-logs:/logs
    depends_on:
      - db
    restart: always
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://localhost:8080/health"]
      interval: 30s
      timeout: 5s
      retries: 3

  db:
    image: postgres:14
    environment:
      POSTGRES_USER: mg
      POSTGRES_PASSWORD: pass
      POSTGRES_DB: mg
    volumes:
      - pg-data:/var/lib/postgresql/data
    restart: always

  prometheus:
    image: prom/prometheus:latest
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml
    ports:
      - "9090:9090"

  grafana:
    image: grafana/grafana:latest
    ports:
      - "3000:3000"

volumes:
  mg-data:
  mg-logs:
  pg-data:
```

---

## 5. Windows MSI (.msi)

### 5.1 构建 (用 WiX)
```bash
# 安装 WiX
dotnet tool install --global wix

# 构建
cd installer/
wix build mg-enterprise.wxs

# 产物
MG_Enterprise_1.0.0_x64_en-US.msi
```

### 5.2 MSI 包含
- 主程序 (`C:\Program Files\MG Enterprise\`)
- Python 嵌入版 (Python 3.12)
- 依赖包 (pip 自动装)
- 桌面快捷方式
- 开始菜单项
- Windows Service 注册
- 卸载程序

### 5.3 用户安装
1. 双击 `MG_Enterprise_1.0.0_x64_en-US.msi`
2. 接受许可
3. 选择安装路径
4. 等待安装完成
5. 自动启动 MG 服务
6. 浏览器打开 http://localhost:8080

### 5.4 卸载
- 控制面板 → 程序和功能 → MG Enterprise → 卸载
- 或 PowerShell: `msiexec /x MG_Enterprise_1.0.0_x64_en-US.msi`

---

## 6. Linux deb / rpm

### 6.1 deb 包
```bash
# 构建
cd installer/
dpkg-buildpackage -us -uc

# 产物
mg-enterprise_1.0.0_amd64.deb
```

### 6.2 安装 deb
```bash
sudo dpkg -i mg-enterprise_1.0.0_amd64.deb
sudo apt-get install -f  # 自动解决依赖

# 启动
sudo systemctl start mg-enterprise
sudo systemctl enable mg-enterprise
```

### 6.3 rpm 包
```bash
# 构建
cd installer/
rpmbuild -ba mg-enterprise.spec

# 产物
RPMS/x86_64/mg-enterprise-1.0.0-1.x86_64.rpm
```

### 6.4 安装 rpm
```bash
sudo yum install mg-enterprise-1.0.0-1.x86_64.rpm
sudo systemctl start mg-enterprise
sudo systemctl enable mg-enterprise
```

### 6.5 包内容
- `/opt/mg-enterprise/` - 主程序
- `/etc/mg-enterprise/mg.env` - 配置
- `/var/lib/mg-enterprise/` - 数据
- `/var/log/mg-enterprise/` - 日志
- `/lib/systemd/system/mg-enterprise.service` - systemd unit

---

## 7. macOS pkg

### 7.1 构建
```bash
cd installer/
pkgbuild --root dist/mg-app \
         --identifier com.mg-mgx.enterprise \
         --version 1.0.0 \
         --install-location /Applications/MG\ Enterprise \
         MG_Enterprise_1.0.0.pkg
```

### 7.2 安装
```bash
sudo installer -pkg MG_Enterprise_1.0.0.pkg -target /
```

---

## 8. K8s Helm Chart

### 8.1 目录结构
```
mg-enterprise/
├── Chart.yaml
├── values.yaml
├── values-production.yaml
├── templates/
│   ├── deployment.yaml
│   ├── service.yaml
│   ├── ingress.yaml
│   ├── configmap.yaml
│   ├── secret.yaml
│   ├── serviceaccount.yaml
│   ├── hpa.yaml
│   ├── pdb.yaml
│   ├── networkpolicy.yaml
│   ├── pvc.yaml
│   └── servicemonitor.yaml
└── README.md
```

### 8.2 Chart.yaml
```yaml
apiVersion: v2
name: mg-enterprise
description: MG Enterprise - AI-Powered Workflow Automation
type: application
version: 1.0.0
appVersion: "1.0.0"
home: https://github.com/mg-mgx/mg-enterprise
sources:
  - https://github.com/mg-mgx/mg-enterprise
maintainers:
  - name: MG Team
    email: ops@mg-mgx.com
keywords:
  - ai
  - workflow
  - automation
  - enterprise
```

### 8.3 values.yaml (主要)
```yaml
image:
  repository: mg-mgx/enterprise
  tag: "1.0.0"
  pullPolicy: IfNotPresent

replicaCount: 3

resources:
  requests:
    cpu: 500m
    memory: 512Mi
  limits:
    cpu: 2
    memory: 2Gi

autoscaling:
  enabled: true
  minReplicas: 3
  maxReplicas: 10
  targetCPUUtilizationPercentage: 70

ingress:
  enabled: true
  className: nginx
  host: mg.example.com
  tls:
    enabled: true
    secretName: mg-tls

database:
  url: "postgresql://mg:pass@mg-db:5432/mg"
  poolSize: 20

monitoring:
  prometheus:
    enabled: true
  opentelemetry:
    enabled: true
    endpoint: http://otel-collector:4317
```

### 8.4 使用
```bash
helm install mg-enterprise ./mg-enterprise \
  -n mg-prod --create-namespace \
  -f values-production.yaml

helm upgrade mg-enterprise ./mg-enterprise \
  --reuse-values \
  --set image.tag=1.0.1
```

---

## 9. Terraform Module

### 9.1 main.tf (AWS)
```hcl
module "mg_enterprise" {
  source  = "mg-mgx/enterprise/aws"
  version = "1.0.0"

  name        = "mg-prod"
  vpc_id      = data.aws_vpc.main.id
  subnet_ids  = data.aws_subnets.private.ids

  instance_type = "t3.large"
  min_size      = 3
  max_size      = 10
  desired_size  = 3

  db_password = data.aws_secretsmanager_secret_version.db_password.secret_string
  jwt_secret  = data.aws_secretsmanager_secret_version.jwt_secret.secret_string

  domain       = "mg.example.com"
  cert_arn     = data.aws_acm_certificate.mg.arn

  tags = {
    Environment = "production"
    Project     = "mg-enterprise"
  }
}

output "api_url" {
  value = module.mg_enterprise.api_url
}
```

### 9.2 输出
- ALB DNS
- EKS cluster endpoint
- RDS endpoint
- S3 bucket
- CloudFront distribution
- Route53 records

---

## 10. 离线包

### 10.1 完全离线 (内网)
```bash
# 1. 在有网机器下载所有依赖
pip download mg-enterprise[full] -d ./mg_deps/
docker pull mg-mgx/enterprise:1.0.0
docker save -o mg-enterprise-1.0.0.tar mg-mgx/enterprise:1.0.0

# 2. 打包
tar czf mg-enterprise-offline-1.0.0.tar.gz \
  mg-enterprise-1.0.0/ \
  mg_deps/ \
  mg-enterprise-1.0.0.tar

# 大小: ~600 MB
```

### 10.2 离线安装
```bash
# 1. 加载 Docker
docker load -i mg-enterprise-1.0.0.tar

# 2. 装 Python 依赖
pip install --no-index --find-links=./mg_deps/ mg-enterprise

# 3. 启动
docker run -d -p 8080:8080 mg-mgx/enterprise:1.0.0
```

---

## 11. 安装包校验

### 11.1 校验和
```bash
# SHA256
sha256sum mg-enterprise-1.0.0.tar.gz
# 期望: <见官网 checksum 文件>

# GPG 签名
gpg --verify mg-enterprise-1.0.0.tar.gz.asc
```

### 11.2 SBOM (软件物料清单)
```bash
# 用 syft 生成 SBOM
syft mg-mgx/enterprise:1.0.0 -o spdx-json > sbom.spdx.json

# 用 grype 扫描漏洞
grype sbom.spdx.json
```

---

## 12. 包大小对比

| 包 | 大小 | 安装时间 | 启动时间 |
| --- | --- | --- | --- |
| pip wheel | 10 MB | 30s | 3s |
| Source tar | 2 MB | 60s | 3s |
| Docker | 500 MB | 30s | 2s |
| Windows MSI | 200 MB | 2 min | 5s |
| Linux deb/rpm | 50 MB | 1 min | 5s |
| macOS pkg | 150 MB | 1 min | 5s |
| Helm | 5 KB | 30s (kubectl apply) | 3s |
| Offline tar | 600 MB | 5 min | 5s |

---

## 13. 发布流程

```bash
# 1. 更新版本号
vim mg/__init__.py  # __version__ = "1.0.0"

# 2. 更新 CHANGELOG
vim CHANGELOG.md

# 3. Git tag
git tag -a v1.0.0 -m "Release 1.0.0"
git push origin v1.0.0

# 4. CI 自动构建 + 测试 + 发布
# 触发 .github/workflows/release.yml

# 5. 产物:
# - PyPI: mg-enterprise
# - Docker Hub: mg-mgx/enterprise:1.0.0
# - GitHub Release: v1.0.0 (含 wheel/source/msi/deb/rpm/pkg)
# - Helm: charts.mg-mgx.com
```

---

## 14. 总结

| 部署包 | 适用 | 推荐 |
| --- | --- | --- |
| pip wheel | 通用 | ⭐⭐⭐⭐⭐ |
| Docker | 容器化 | ⭐⭐⭐⭐⭐ |
| K8s Helm | 大规模 | ⭐⭐⭐⭐ |
| Linux deb/rpm | 服务器 | ⭐⭐⭐ |
| Windows MSI | 桌面/Windows Server | ⭐⭐ |
| Source tar | 开发 | ⭐⭐⭐⭐ |
| Offline tar | 内网/无网 | ⭐⭐⭐ |

---

**Mavis 笔记**: 选择部署包根据场景. 生产推荐 Docker + K8s Helm; 桌面推荐 Windows MSI; 开发用 pip; 内网用 offline. 完整安装细节见 INSTALL.md.