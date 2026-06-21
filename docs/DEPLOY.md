# MG 部署手册 / Deployment Guide

> 适用: MG Enterprise v1.0.0+ | 场景: 开发 / Staging / 生产 / Kubernetes / 多区域

---

## 1. 部署清单

### 1.1 服务器清单

| 角色 | 数量 | 最低配置 | 推荐配置 |
| --- | --- | --- | --- |
| API Server | 2+ | 4C8G | 8C16G |
| Database | 1 (主) + 1 (从) | 4C8G | 8C32G SSD |
| Load Balancer | 1 | 2C4G | 4C8G |
| Monitoring | 1 | 2C4G | 4C8G |
| Object Storage | 1 | - | S3 / OSS / MinIO |

### 1.2 网络端口

| 端口 | 用途 | 公网开放 |
| --- | --- | --- |
| 8080 | API HTTP | 是 (用 Nginx 反代) |
| 8443 | API HTTPS | 是 |
| 5432 | PostgreSQL | 否 (内网) |
| 9090 | Prometheus | 否 (内网) |
| 3000 | Grafana | 否 (内网, VPN) |
| 6379 | Redis (可选) | 否 |

---

## 2. 部署方式

MG 支持 4 种部署方式, 按场景选:

### 方式 1: 单机部署 (开发 / 小团队)

适用: < 100 用户, < 1000 RPS

```bash
# 1. 安装 (见 INSTALL.md)
pip install mg-enterprise[full]

# 2. 初始化
mg init --dir /var/lib/mg
mg db migrate

# 3. 启动 (前台)
mg serve --port 8080

# 或后台 (nohup)
nohup mg serve --port 8080 > /var/log/mg/server.log 2>&1 &

# 4. 设置开机自启 (systemd)
sudo tee /etc/systemd/system/mg.service << EOF
[Unit]
Description=MG Enterprise Server
After=network.target

[Service]
Type=simple
User=mg
WorkingDirectory=/var/lib/mg
ExecStart=/opt/mg/venv/bin/mg serve --port 8080
Restart=always
RestartSec=10
StandardOutput=append:/var/log/mg/server.log
StandardError=append:/var/log/mg/server.log

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable mg
sudo systemctl start mg
```

### 方式 2: Docker (推荐, 中小规模)

```bash
# 1. 拉镜像
docker pull mg-mgx/enterprise:1.0.0

# 2. 准备目录
sudo mkdir -p /var/lib/mg/{data,models,logs,configs}
sudo chown -R 1000:1000 /var/lib/mg/

# 3. 准备配置
sudo tee /var/lib/mg/configs/mg.env << EOF
MG_ENV=production
MG_PORT=8080
MG_DB=postgresql://mg:StrongP@ssw0rd!@db:5432/mg
MG_JWT_SECRET=$(openssl rand -hex 32)
MG_LOG_LEVEL=INFO
EOF

# 4. docker-compose.yml
curl -O https://raw.githubusercontent.com/mg-mgx/mg-enterprise/main/docker-compose.yml

# 5. 启动
docker-compose up -d

# 6. 验证
docker ps
docker logs mg-api --tail 50
curl http://localhost:8080/health
```

### 方式 3: Kubernetes (生产大规模)

适用: > 1000 RPS, 多区域

```bash
# 1. 应用 manifests
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-configmap.yaml
kubectl apply -f k8s/02-secret.yaml
kubectl apply -f k8s/03-pvc.yaml
kubectl apply -f k8s/04-serviceaccount.yaml
kubectl apply -f k8s/05-deployment.yaml
kubectl apply -f k8s/06-service.yaml
kubectl apply -f k8s/07-ingress.yaml
kubectl apply -f k8s/08-hpa.yaml
kubectl apply -f k8s/09-networkpolicy.yaml
kubectl apply -f k8s/10-pdb.yaml

# 2. 验证
kubectl get pods -n mg-prod
kubectl logs -n mg-prod mg-enterprise-xxx --tail 50
kubectl port-forward -n mg-prod svc/mg-enterprise 8080:80

# 3. 蓝绿部署
./scripts/blue_green_deploy.sh production v1.0.0
```

完整 K8s manifests 见 `k8s/` 目录 (W123 生成的 11 个 manifest).

### 方式 4: Helm Chart (K8s 高级)

```bash
# 1. 添加 chart repo
helm repo add mg-mgx https://charts.mg-mgx.com
helm repo update

# 2. 安装
helm install mg-enterprise mg-mgx/enterprise \
  --namespace mg-prod --create-namespace \
  --set image.tag=1.0.0 \
  --set replicaCount=3 \
  --set database.url=postgresql://mg:pass@db:5432/mg \
  --set ingress.host=mg.example.com \
  --set ingress.tls.enabled=true

# 3. 升级
helm upgrade mg-enterprise mg-mgx/enterprise \
  --reuse-values \
  --set image.tag=1.0.1

# 4. 回滚
helm rollback mg-enterprise 1
```

---

## 3. 配置文件

### 3.1 mg.env (主配置)

```bash
# 环境
MG_ENV=production  # dev / staging / production
MG_LOG_LEVEL=INFO  # DEBUG / INFO / WARNING / ERROR
MG_PORT=8080
MG_HOST=0.0.0.0

# 数据库
MG_DB=postgresql://mg:StrongP@ssw0rd!@db:5432/mg
MG_DB_POOL_SIZE=20
MG_DB_MAX_OVERFLOW=10
MG_DB_POOL_TIMEOUT=30

# 安全
MG_JWT_SECRET=<openssl rand -hex 32>
MG_JWT_ALG=HS256
MG_JWT_ACCESS_TTL=3600
MG_JWT_REFRESH_TTL=604800
MG_RATE_LIMIT_CAPACITY=1000
MG_RATE_LIMIT_REFILL=100

# 模型
MG_MODEL_DIR=/var/lib/mg/models
MG_QUANTIZATION=4bit
MG_BATCH_SIZE=10

# 监控
MG_PROMETHEUS_ENABLED=true
MG_PROMETHEUS_PORT=9090
MG_OPENTELEMETRY_ENABLED=true
MG_OPENTELEMETRY_ENDPOINT=http://otel-collector:4317

# 外部
MG_LM_STUDIO_URL=http://lm-studio:1234/v1
MG_WHISPER_URL=http://whisper:8000
MG_SOVITS_URL=http://sovits:8000

# 存储
MG_LOG_DIR=/var/log/mg
MG_DATA_DIR=/var/lib/mg/data
MG_CACHE_TTL=3600
MG_CACHE_MAX_SIZE=10000

# 高级
MG_MAX_CONCURRENT=100
MG_REQUEST_TIMEOUT=60
MG_GC_INTERVAL=300
MG_PROFILING_ENABLED=false
```

### 3.2 production 特定

```bash
# 必设
MG_ENV=production
MG_DEBUG=false
MG_SECRET_KEY=<64-char random>
MG_DB_POOL_SIZE=20
MG_LOG_LEVEL=INFO

# 推荐
MG_PROMETHEUS_ENABLED=true
MG_OPENTELEMETRY_ENABLED=true
MG_SENTRY_DSN=https://xxx@sentry.io/123
MG_NEWRELIC_LICENSE=xxx
```

---

## 4. 反向代理 (Nginx)

```nginx
# /etc/nginx/conf.d/mg.conf
upstream mg_api {
    least_conn;
    server mg-api-1:8080 max_fails=3 fail_timeout=30s;
    server mg-api-2:8080 max_fails=3 fail_timeout=30s;
    server mg-api-3:8080 max_fails=3 fail_timeout=30s;
    keepalive 32;
}

server {
    listen 80;
    server_name mg.example.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name mg.example.com;
    
    ssl_certificate /etc/ssl/certs/mg.example.com.pem;
    ssl_certificate_key /etc/ssl/private/mg.example.com.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    
    client_max_body_size 50M;
    proxy_read_timeout 60s;
    proxy_send_timeout 60s;
    
    # 安全头
    add_header X-Frame-Options "DENY" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; connect-src 'self' https:; frame-ancestors 'none'; base-uri 'self'; form-action 'self';" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Permissions-Policy "geolocation=(), microphone=(), camera=(), payment=(), usb=(), magnetometer=()" always;
    
    # 限流
    limit_req_zone $binary_remote_addr zone=mg_limit:10m rate=10r/s;
    limit_req zone=mg_limit burst=20 nodelay;
    
    location / {
        proxy_pass http://mg_api;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location /health {
        access_log off;
        proxy_pass http://mg_api;
    }
}
```

---

## 5. 数据库 (PostgreSQL)

### 5.1 部署
```bash
# Ubuntu
sudo apt install postgresql-14
sudo systemctl start postgresql

# 创建数据库
sudo -u postgres psql << EOF
CREATE USER mg WITH PASSWORD 'StrongP@ssw0rd!';
CREATE DATABASE mg OWNER mg;
GRANT ALL PRIVILEGES ON DATABASE mg TO mg;
EOF

# 启用 pg_stat_statements (慢查询)
echo "shared_preload_libraries = 'pg_stat_statements'" >> /etc/postgresql/14/main/postgresql.conf
echo "pg_stat_statements.max = 10000" >> /etc/postgresql/14/main/postgresql.conf
echo "pg_stat_statements.track = top" >> /etc/postgresql/14/main/postgresql.conf
sudo systemctl restart postgresql
```

### 5.2 备份
```bash
# 每天凌晨 2 点全量备份
cat > /etc/cron.daily/mg_backup << EOF
#!/bin/bash
BACKUP_DIR=/var/backups/mg
mkdir -p $BACKUP_DIR
pg_dump -U mg -h localhost mg | gzip > $BACKUP_DIR/mg_$(date +\%Y\%m\%d).sql.gz
# 保留 30 天
find $BACKUP_DIR -name "mg_*.sql.gz" -mtime +30 -delete
EOF
sudo chmod +x /etc/cron.daily/mg_backup
```

### 5.3 监控
```bash
# 加 pg_exporter (Prometheus)
docker run -d --name pg-exporter \
  -e DATA_SOURCE_NAME="postgresql://mg:pass@db:5432/mg" \
  -p 9187:9187 \
  quay.io/prometheuscommunity/postgres-exporter
```

---

## 6. 监控 (Prometheus + Grafana)

### 6.1 Prometheus
```yaml
# /etc/prometheus/prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'mg-api'
    kubernetes_sd_configs:
      - role: pod
    relabel_configs:
      - source_labels: [__meta_kubernetes_pod_label_app]
        regex: mg-enterprise
        action: keep

  - job_name: 'node'
    static_configs:
      - targets: ['node-exporter:9100']

  - job_name: 'postgres'
    static_configs:
      - targets: ['pg-exporter:9187']
```

### 6.2 Grafana Dashboard
MG 提供官方 dashboard: https://grafana.com/grafana/dashboards/mg-enterprise

```bash
# 导入
curl -X POST http://admin:admin@localhost:3000/api/dashboards/import \
  -H "Content-Type: application/json" \
  -d @dashboards/mg-enterprise-dashboard.json
```

### 6.3 告警
```yaml
# /etc/prometheus/rules/mg.yml
groups:
  - name: mg_alerts
    rules:
      - alert: MGHighErrorRate
        expr: |
          sum by (component) (rate(mg_errors_total[5m])) > 0.1
        for: 2m
        labels:
          severity: critical
        annotations:
          summary: "MG error rate too high"
          description: "{{ $labels.component }}: {{ $value }} errors/sec"

      - alert: MGHighP99Latency
        expr: |
          histogram_quantile(0.99,
            sum by (le) (rate(mg_http_request_duration_seconds_bucket[5m]))
          ) > 1.0
        for: 3m
        labels:
          severity: warning
        annotations:
          summary: "P99 latency > 1s"

      - alert: MGServiceDown
        expr: up{job="mg-api"} == 0
        for: 1m
        labels:
          severity: critical
```

---

## 7. CI/CD (GitHub Actions)

```yaml
# .github/workflows/deploy.yml
name: Deploy to Production
on:
  push:
    tags: ['v*']

jobs:
  test:
    uses: ./.github/workflows/test.yml

  build:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Build Docker
        run: docker build -t mg-mgx/enterprise:${{ github.ref_name }} .
      - name: Push
        run: docker push mg-mgx/enterprise:${{ github.ref_name }}

  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment: production
    steps:
      - uses: actions/checkout@v4
      - name: Configure kubectl
        run: |
          echo "${{ secrets.KUBECONFIG_PROD }}" | base64 -d > $HOME/.kube/config
      - name: Blue/Green Deploy
        run: |
          ./scripts/blue_green_deploy.sh production ${{ github.ref_name }}
      - name: Smoke test
        run: |
          kubectl exec -n mg-prod deploy/mg-enterprise -- \
            curl -fsS http://localhost:8080/health
```

详见 [INSTALL.md](INSTALL.md) 和 [TROUBLESHOOTING.md](TROUBLESHOOTING.md)

---

## 8. 容量规划

### 8.1 估算公式
- **CPU**: 1 核可处理 ~100 并发请求
- **内存**: 每个 API worker ~200MB, 加上 DB pool ~50MB
- **磁盘**: 日志 ~1GB/天, 数据库 ~10GB/月 (含 index)
- **网络**: 1Gbps 足够 10K RPS

### 8.2 扩展策略
- **垂直扩展**: 单实例增加 CPU/内存 (W171 HPA 触发条件)
- **水平扩展**: 增加 pod 数 (HPA min=3, max=10)
- **数据库**: 主从复制 + 读写分离
- **缓存**: Redis 缓存热点数据 (W159 LRUCache 已实现)
- **CDN**: 静态资源 CDN 加速

---

## 9. 多区域部署 (W196)

```bash
# US East
helm install mg-us-east mg-mgx/enterprise \
  --set ingress.host=us.mg.example.com \
  --set database.url=postgresql://...us-east... \
  --region us-east-1

# EU West
helm install mg-eu-west mg-mgx/enterprise \
  --set ingress.host=eu.mg.example.com \
  --set database.url=postgresql://...eu-west... \
  --region eu-west-1

# AP East
helm install mg-ap-east mg-mgx/enterprise \
  --set ingress.host=ap.mg.example.com \
  --set database.url=postgresql://...ap-east... \
  --region ap-east-1
```

DNS 智能解析 (Route 53 / Cloudflare):
- `us.mg.example.com` → US East ALB
- `eu.mg.example.com` → EU West ALB
- `ap.mg.example.com` → AP East ALB

数据驻留检查: W196 GlobalDeployment 已实现

---

## 10. 部署后验证

### 10.1 健康检查
```bash
# API
curl https://mg.example.com/health

# Metrics
curl https://mg.example.com/metrics | head -20

# OpenAPI
open https://mg.example.com/docs
```

### 10.2 跑 E2E
```bash
python -m mg.api.app
# 期望: 8 步全链路 ok
```

### 10.3 跑压测
```bash
# 真压 10K 请求
python outputs/loadtest.py --n-requests 10000

# 期望: P99 < 500ms, success_rate > 95%
```

### 10.4 安全扫描
```bash
# Trivy
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
  aquasec/trivy image mg-mgx/enterprise:1.0.0

# Bandit
bandit -r mg/ -ll

# OWASP ZAP
docker run --rm owasp/zap2docker-stable zap-baseline.py \
  -t https://mg.example.com
```

---

## 11. 升级策略

### 11.1 滚动升级 (零停机)
```bash
# K8s 默认 rolling update
kubectl set image deployment/mg-enterprise \
  mg-enterprise=mg-mgx/enterprise:1.0.1 \
  -n mg-prod
```

### 11.2 蓝绿部署
```bash
# 1. 部署 green
kubectl apply -f k8s/05-deployment-green.yaml -n mg-prod

# 2. 等待 green ready
kubectl rollout status deployment/mg-enterprise-green -n mg-prod

# 3. 切流量
kubectl patch service mg-enterprise -n mg-prod \
  -p '{"spec":{"selector":{"version":"green"}}}'

# 4. 监控 5 分钟

# 5. 删除 blue
kubectl delete deployment/mg-enterprise-blue -n mg-prod
```

### 11.3 回滚
```bash
# K8s
kubectl rollout undo deployment/mg-enterprise -n mg-prod

# Helm
helm rollback mg-enterprise 1
```

---

## 12. 联系

- 部署支持: ops@mg-mgx.com
- 紧急故障: +86 1xx-xxxx-xxxx
- 文档: https://docs.mg-mgx.com

---

**Mavis 笔记**: 这本手册覆盖 90% 部署场景. 部署前先跑 `python -m mg.monitoring.system_monitor` 做启动前探测, 确认 0 warnings 再部署.