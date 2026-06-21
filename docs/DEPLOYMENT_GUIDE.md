# MG-MGX 私有化部署指南

> 国际第一梯队标准 · 离线优先 · 数据主权 · 零外联 · 跨平台

## 1. 概述

MG-MGX 支持 4 种部署方式：

| 方式 | 适用场景 | 用户体验 | 体积 |
|------|---------|---------|------|
| **单文件 EXE** | 个人 / 小团队 | 双击即用 | ~80MB |
| **pip install** | 开发者 / 集成 | `pip install mg-mgx` | ~30MB |
| **Docker** | 企业 / 服务器 | 一键启动 | ~500MB 镜像 |
| **源码** | 定制 / 审计 | git clone + install | - |

## 2. 系统要求

### 最低配置
- **CPU**: x86_64 双核 1.5GHz+
- **内存**: 2GB RAM (4GB 推荐)
- **存储**: 1GB 可用空间
- **系统**: Windows 10+ / Ubuntu 20.04+ / macOS 11+
- **Python**: 3.10+ (源码 / pip 部署)
- **网络**: 可选 (默认离线)

### 推荐配置
- **CPU**: 4 核+ (含 AVX2)
- **内存**: 8GB+
- **存储**: SSD 10GB+
- **GPU**: NVIDIA RTX 4060 8GB+ (本地 LLM 加速)
- **网络**: 千兆以太网 (远程 LLM 可选)

## 3. 部署方式

### 3.1 单文件 EXE (推荐个人/小团队)

**Windows**:
```cmd
:: 1. 下载 mg-mgx.exe (从官网或构建产出)
:: 2. 双击运行
:: 3. 首次启动: 自动激活 30 天试用
:: 4. 输入 license key 升级 (可选)
```

**macOS / Linux**: 暂未提供 (欢迎贡献)

### 3.2 pip install (开发者)

```bash
# 1. 装 MG-MGX
pip install mg-mgx

# 2. 启动 daemon
mg-mgx daemon --host 0.0.0.0 --port 7890

# 3. 访问 http://localhost:8080 (Web UI, 可选)
```

**自包含安装 (含依赖)**:
```bash
pip install "mg-mgx[all]"  # 装全部 optional deps
```

### 3.3 Docker (推荐企业/服务器)

**快速启动**:
```bash
cd D:\MG_MGX\build
docker-compose up -d
```

**生产部署 (带 Nginx + HTTPS)**:
```bash
# 1. 配证书
mkdir -p nginx/certs
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout nginx/certs/key.pem -out nginx/certs/cert.pem

# 2. 启动
docker-compose --profile production up -d
```

**Kubernetes**:
```yaml
# k8s/deployment.yaml (示例)
apiVersion: apps/v1
kind: Deployment
metadata:
  name: mg-mgx
spec:
  replicas: 3
  selector:
    matchLabels:
      app: mg-mgx
  template:
    metadata:
      labels:
        app: mg-mgx
    spec:
      containers:
      - name: mg-mgx
        image: mg-mgx:1.0.0
        ports:
        - containerPort: 7890
        volumeMounts:
        - name: data
          mountPath: /app/data
        - name: outputs
          mountPath: /app/outputs
      volumes:
      - name: data
        persistentVolumeClaim:
          claimName: mg-data
      - name: outputs
        persistentVolumeClaim:
          claimName: mg-outputs
```

### 3.4 源码 (定制/审计)

```bash
git clone https://github.com/mg-mgx/mg-mgx.git
cd mg-mgx
pip install -e ".[all]"

# 开发模式启动
python -m mg.cli daemon --reload
```

## 4. 首次启动

### 4.1 自动试用 (推荐)

首次启动自动激活 **30 天试用**，包含**全部本地功能**：
- 16 个 operator (mouse/keyboard/shell/file/git/cron/undo/...)
- 50 个 workflow
- 33 个骨架模板
- AEGIS 红蓝审查
- Tianji OS 调度
- Plan Mode 风险评估

**试用限制**: 仅 30 天 + 单机 (基于机器指纹)

### 4.2 离线激活 (生产环境)

1. 收集机器指纹: `mg-mgx license fingerprint`
2. 发送指纹给 MG 客服
3. 客服返回 license key
4. 激活: `mg-mgx license activate <key>`

**License key 格式**: `base64(payload.signature)`, 离线有效, 无需联网。

### 4.3 在线激活 (可选)

如果允许外联, 可用在线激活: `mg-mgx license activate-online <key>`

## 5. 配置

### 5.1 配置文件

`data/config/config.json` (用户级):
```json
{
  "network": {
    "allow_external": false,
    "allowed_domains": ["api.openai.com"]
  },
  "llm": {
    "default_provider": "ollama",
    "providers": {
      "ollama": {"base_url": "http://localhost:11434"}
    }
  },
  "security": {
    "aegis_enabled": true,
    "plan_mode_enabled": true
  },
  "privacy": {
    "telemetry": false,
    "crash_reports": false
  }
}
```

### 5.2 环境变量

```bash
export MG_LICENSE_AUTO_TRIAL=true
export MG_NETWORK_ALLOW_EXTERNAL=false
export MG_AEGIS_ENABLED=true
export MG_PLAN_MODE_ENABLED=true
export MG_LLM_DEFAULT=ollama
```

### 5.3 CLI 配置

```bash
mg-mgx config get network.allow_external
mg-mgx config set network.allow_external true
mg-mgx config reset  # 还原默认
```

## 6. 数据主权

### 6.1 数据存储位置

| 类型 | 路径 |
|------|------|
| 数据库 | `data/sqlite/*.db` |
| 输出 | `outputs/` |
| 缓存 | `cache/` |
| 日志 | `logs/` |
| 许可证 | `data/license/license.json` |

### 6.2 数据加密

- 本地 SQLite: **AES-256-GCM** (默认开启)
- 备份: 加密 zip (可选)
- 传输: TLS 1.3 (HTTPS / WSS)

### 6.3 审计日志

所有操作写到 `outputs/audit/hooks.jsonl` (JSON Lines), 不可篡改。

## 7. 升级

### 7.1 单文件 EXE

下载新版本, 覆盖旧文件, 数据**自动保留**。

### 7.2 pip

```bash
pip install --upgrade mg-mgx
```

### 7.3 Docker

```bash
docker-compose pull
docker-compose up -d
```

## 8. 备份与恢复

### 8.1 自动备份

```bash
mg-mgx backup create  # 加密备份到 data/backups/
mg-mgx backup list    # 列出所有备份
mg-mgx backup restore <id>  # 恢复
```

### 8.2 手动备份

备份整个 `data/` 目录即可:
```bash
tar -czf mg-mgx-backup-$(date +%Y%m%d).tar.gz data/
```

## 9. 监控

### 9.1 健康检查

```bash
curl http://localhost:7890/health
# {"status": "ok", "version": "1.0.0", "uptime": 3600}
```

### 9.2 Prometheus 指标

```bash
curl http://localhost:7890/metrics
# mg_operator_total{name="shell",status="success"} 1234
# mg_workflow_total{name="..."} 567
```

### 9.3 日志

```bash
tail -f logs/mg-mgx.log  # 主日志
tail -f logs/audit.log   # 审计日志
```

## 10. 故障排除 (FAQ)

### Q1: 启动失败 "DLL load failed"
**A**: Windows 缺 Visual C++ Redistributable. 下载装 [VC_redist.x64.exe](https://aka.ms/vs/17/release/vc_redist.x64.exe)。

### Q2: 激活失败 "signature mismatch"
**A**: 
1. 检查 license key 是否复制完整 (64 字符)
2. 确认机器指纹匹配 (换主板/系统会变)
3. 联系客服重新生成

### Q3: Docker 容器启动后立刻退出
**A**:
```bash
docker logs mg-mgx-core
# 常见原因: 端口冲突 / 卷权限 / Python 依赖
```

### Q4: 试用过期怎么办?
**A**:
- 试用 30 天后降级为**只读模式** (仍可查询历史)
- 联系商务购买正式 license
- 试用期内**所有数据保留**, 激活后立即恢复

### Q5: 怎样迁移到新机器?
**A**:
1. 旧机器 `mg-mgx license deactivate`
2. 新机器 `mg-mgx license activate <key>` (新指纹)
3. 复制 `data/` 目录到新机器

### Q6: 离线环境如何使用?
**A**: MG-MGX **默认离线**, 仅 LLM/网络搜索需外联。配 `network.allow_external=false` 即可。

### Q7: 怎么定制自己的 operator?
**A**: 详见 `docs/operator_development.md`

### Q8: LLM 不响应
**A**:
1. 检查 `mg-mgx llm status` 看 provider 状态
2. 本地 LLM: 确认 Ollama 跑起来 (`ollama serve`)
3. 远程 LLM: 确认 API key 配对 (`mg-mgx config set llm.providers.openai.api_key sk-...`)

### Q9: 性能优化
**A**:
- 本地 LLM 优先 (RTX 4060 8GB+ 推荐)
- 关闭未用 operator (`mg-mgx operator disable <name>`)
- 调大 `performance.max_workers`
- 启用 cache (`cache_ttl_minutes > 0`)

### Q10: 安全审计
**A**:
```bash
mg-mgx aegis scan .  # 扫描当前目录
mg-mgx audit export  # 导出审计日志
```

## 11. 卸载

### 11.1 单文件 EXE
直接删除 exe 文件, **数据保留**在原位置 (`data/` `outputs/` `logs/`)。

### 11.2 pip
```bash
pip uninstall mg-mgx
```

### 11.3 Docker
```bash
docker-compose down -v  # -v 删除卷
```

### 11.4 完全清除 (含数据)
```bash
rm -rf data/ outputs/ logs/ cache/  # 谨慎!
```

## 12. 技术支持

- **文档**: https://docs.mg-mgx.com
- **GitHub**: https://github.com/mg-mgx/mg-mgx/issues
- **企业支持**: support@mg-mgx.com
- **紧急热线**: +86-xxx-xxxx-xxxx (Enterprise 客户)

## 13. 许可

- **Trial**: 30 天, 全部功能
- **Personal**: 永久, 个人使用
- **Team**: 永久, 5 人
- **Enterprise**: 永久, 无限, 含商业支持
- **Custom**: 按需定制

详见 LICENSE 文件。
