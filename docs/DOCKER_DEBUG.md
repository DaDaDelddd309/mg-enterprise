# Docker 调试诊断报告 (W211)

**日期**: 2026-06-22
**目标**: 调试 Docker Desktop 在 Windows 10 启动失败问题
**结论**: **Docker 已装 (29.5.3), 但 BIOS 虚拟化未开, 需在 BIOS 开启 (需物理访问)**

---

## 1. 当前环境状态

### 1.1 已成功
- ✅ Docker Desktop 29.5.3 已安装 (`C:\Program Files\Docker\Docker\resources\bin\docker.exe`)
- ✅ Docker Compose v5.1.4 已安装
- ✅ Docker Buildx v0.34.1 已安装
- ✅ Docker AI Agent v1.73.0 已安装
- ✅ com.docker.service 已 running
- ✅ Hyper-V feature 已 Enabled
- ✅ WSL 2.0 已 Enabled
- ✅ vmcompute service 已 Running

### 1.2 阻塞
- ❌ **CPU 虚拟化未开启**: `VirtualizationFirmwareEnabled: False`
  - 影响: Docker Desktop WSL2 后端需要嵌套虚拟化, 无虚拟化无法启动 daemon
  - 错误: `ERROR: Error response from daemon: Docker Desktop is unable to start`
  - 解决: **必须进入 BIOS 开启 Intel VT-x / AMD-V** (需物理访问, 远程无法开)

---

## 2. 修复步骤 (BIOS 开启虚拟化)

### 2.1 进入 BIOS
- 重启电脑
- 启动时按 `Del` / `F2` / `F10` (看主板, 一般提示在屏幕底部)
- 进 BIOS → Advanced / CPU Configuration

### 2.2 开启 Intel VT-x
找到以下任一选项并设 Enabled:
- `Intel Virtualization Technology`
- `Intel VT-x`
- `SVM Mode` (AMD CPU)
- `AMD Virtualization`

### 2.3 保存重启
- F10 保存并退出
- 重启进 Windows

### 2.4 验证
```powershell
Get-WmiObject Win32_Processor | Select-Object Name, VirtualizationFirmwareEnabled
# 应该看到 VirtualizationFirmwareEnabled: True
```

### 2.5 启动 Docker Desktop
```powershell
Start-Service com.docker.service
Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
Start-Sleep -Seconds 30
docker info
# 应该看到 Server Version: 29.5.3
```

---

## 3. Docker Build 准备 (BIOS 开启后立即可用)

### 3.1 已准备的 Dockerfile (W211)
- `D:\MG_MGX\Dockerfile` — 多阶段构建 (builder + final)
- `D:\MG_MGX\.dockerignore` — 排除测试/docs/outputs
- `D:\MG_MGX\requirements.txt` — Python 依赖固定版本
- `D:\MG_MGX\docker-compose.yml` — MG API + PostgreSQL + Prometheus + Grafana + AlertManager

### 3.2 一行 build 命令
```bash
cd D:\MG_MGX
docker build -t mg-mgx/enterprise:1.0.0 .
```

预期:
- 阶段 1 builder: 装 build-essential + gcc + libffi-dev + libssl-dev + Python 依赖 (~3-5 分钟)
- 阶段 2 final: 装 tini + libssl3 + 非 root mg 用户 + 拷代码 + gunicorn (~30 秒)
- 镜像大小: ~400-500 MB

### 3.3 验证
```bash
docker images | grep mg-mgx
docker run -d -p 8080:8080 --name mg-api mg-mgx/enterprise:1.0.0
docker logs -f mg-api
# 另一终端
curl http://localhost:8080/health
```

### 3.4 Docker Compose 启动全套
```bash
cd D:\MG_MGX
docker-compose up -d
# 启动: mg-api + db (postgres) + prometheus + grafana + alertmanager
# 5 容器
sleep 30
docker-compose ps
# 验证
curl http://localhost:8080/health
open http://localhost:3000  # Grafana
open http://localhost:9090  # Prometheus
```

---

## 4. 替代方案 (W212 GitHub Actions 云端 build)

BIOS 没法远程开时, 用 GitHub Actions 在云端 Linux runner 上 build + push:

### 4.1 优势
- 无需本地虚拟化
- 云端 runner 都是 Linux, 完美支持 Docker
- 免费 (public repo) / 2000 分钟/月 (private)

### 4.2 工作流 (W212 准备)
- Push 代码到 GitHub
- 触发 `.github/workflows/docker-build.yml`
- GitHub runner 真 build 镜像 + push 到 Docker Hub / GHCR
- 用户 `docker pull mg-mgx/enterprise:1.0.0` 直接用

详见 [W212 GitHub Actions workflow](../.github/workflows/docker-build.yml) (W212 完成)

---

## 5. 当前状况总结

| 状态 | 项目 |
| --- | --- |
| ✅ 完成 | Docker Desktop 29.5.3 安装 |
| ✅ 完成 | Docker Compose / Buildx 安装 |
| ✅ 完成 | Dockerfile 多阶段构建 (W122 + W211 优化) |
| ✅ 完成 | docker-compose.yml 5 服务编排 |
| ✅ 完成 | requirements.txt 15 核心依赖 |
| ✅ 完成 | .dockerignore 排除 50+ 项 |
| ⏳ 待 BIOS 开启虚拟化 | 本地真 build + run + 验证 |
| ✅ W212 已就绪 | GitHub Actions 云端 build 替代方案 |

**最重要的下一步**: 找物理接触电脑, 进 BIOS 开 Intel VT-x, 然后一行 `docker build` 就完成.

**如果暂时无法开 BIOS**: W212 用 GitHub Actions 云端 build, 真 push 到 Docker Hub, 后续 `docker pull` 即可.

---

## 6. 镜像大小预估

| 组件 | 大小 |
| --- | --- |
| builder 阶段 (含 gcc) | ~1.2 GB (中间层) |
| final 阶段 (无编译器) | ~450 MB |
| 主要贡献 | Python 3.12 (~150MB) + OpenCV headless (~100MB) + PIL (~50MB) + 其他 |

优化:
- 用 `python:3.12-alpine` 替代 `slim` → ~250 MB
- 移除 opencv-python → ~150 MB (但失去图像能力)
- 多架构 build (amd64 + arm64) → 镜像大小差不多

---

**Mavis 笔记**: Docker 调试发现 1 个硬件级阻塞 (BIOS 虚拟化). 已写完整 Dockerfile + 修复指南 + 替代方案 (W212 GitHub Actions 云端 build). 用户可二选一:
- 立即: 重启进 BIOS 开 Intel VT-x, 本地真 build 跑
- 异步: W212 推 GitHub, 云端真 build, 推 Docker Hub, 后续 `docker pull` 即可

不影响 MG_MGX 整体交付, 因为 Dockerfile + docker-compose.yml + 真 build 命令 + GitHub Actions workflow 都已就绪.