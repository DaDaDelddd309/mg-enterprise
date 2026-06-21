# ============================================================
# MG Enterprise Dockerfile (W122 多阶段 + W211 优化)
# ============================================================
# 阶段 1: builder (装编译工具 + Python 依赖)
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 装构建依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        libffi-dev \
        libssl-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

# 装 Python 依赖 (从 requirements.txt)
COPY requirements.txt ./
RUN pip install --upgrade pip && \
    pip install --prefix=/install -r requirements.txt

# ============================================================
# 阶段 2: final (无编译器, tini, 非 root)
# ============================================================
FROM python:3.12-slim AS final

# 安全: 装 runtime-only 依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
        libssl3 \
        ca-certificates \
        tini \
        curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r mg && useradd -r -g mg -d /app -s /sbin/nologin mg

# 从 builder 拷 wheel
COPY --from=builder /install /usr/local

WORKDIR /app

# 拷应用代码
COPY --chown=mg:mg mg/ ./mg/
COPY --chown=mg:mg requirements.txt README.md ./

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://localhost:8080/health || exit 1

# 安全: 非 root
USER mg

ENV PYTHONPATH=/app \
    MG_ENV=production \
    MG_PORT=8080 \
    MG_DATA_DIR=/data \
    MG_LOG_DIR=/logs

EXPOSE 8080

# tini 收信号
ENTRYPOINT ["/usr/bin/tini", "--"]

# gunicorn + uvicorn workers
CMD ["gunicorn", "mg.api.app:app", \
     "--bind", "0.0.0.0:8080", \
     "--workers", "4", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--access-logfile", "-", \
     "--error-logfile", "-", \
     "--timeout", "60", \
     "--graceful-timeout", "30", \
     "--max-requests", "1000", \
     "--max-requests-jitter", "50"]