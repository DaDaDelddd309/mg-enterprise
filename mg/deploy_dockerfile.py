"""MG Dockerfile 生成器 (W39).

特性:
    - 单阶段 / 多阶段
    - 离线包嵌入
    - 非 root 用户
    - 健康检查
    - 多平台 (linux/amd64, linux/arm64)
"""
from __future__ import annotations

import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.deploy.dockerfile")


@dataclass
class DockerfileGenerator:
    """Dockerfile 生成器.

    用法:
        g = DockerfileGenerator(
            base_image="python:3.12-slim",
            app_name="mg",
            entrypoint=["python", "-m", "mg"],
        )
        df = g.generate()
        g.save("Dockerfile")
    """

    base_image: str = "python:3.12-slim"
    app_name: str = "mg"
    entrypoint: list[str] = field(default_factory=lambda: ["python", "-m", "mg"])
    workdir: str = "/app"
    multistage: bool = False
    offline_package: Optional[str] = None
    user: str = "mg"
    uid: int = 1000
    port: int = 8000
    healthcheck: bool = True
    env: dict[str, str] = field(default_factory=dict)
    extra_packages: list[str] = field(default_factory=list)

    def generate(self) -> str:
        """生成 Dockerfile 内容."""
        lines: list[str] = []
        if self.multistage:
            lines.extend(self._stage_builder())
        lines.extend(self._stage_runtime())
        return "\n".join(lines) + "\n"

    def _stage_builder(self) -> list[str]:
        """Builder 阶段 - 安装依赖."""
        return [
            "# ============ Stage 1: Builder ============",
            f"FROM {self.base_image} AS builder",
            f"WORKDIR {self.workdir}",
            "RUN apt-get update && apt-get install -y --no-install-recommends \\",
            "    build-essential gcc \\",
            "    && rm -rf /var/lib/apt/lists/*",
            "COPY requirements.txt ./",
            "RUN pip install --no-cache-dir --user -r requirements.txt",
        ]

    def _stage_runtime(self) -> list[str]:
        """Runtime 阶段 - 精简镜像."""
        lines = []
        if self.multistage:
            lines.append("# ============ Stage 2: Runtime ============")
            lines.append(f"FROM {self.base_image}")
        else:
            lines.append(f"FROM {self.base_image}")
        lines.append(f"WORKDIR {self.workdir}")
        if self.multistage:
            lines.append("COPY --from=builder /root/.local /root/.local")
            lines.append("ENV PATH=/root/.local/bin:$PATH")
        if self.extra_packages:
            lines.append("RUN apt-get update && apt-get install -y --no-install-recommends \\")
            for pkg in self.extra_packages:
                lines.append(f"    {pkg} \\")
            lines.append("    && rm -rf /var/lib/apt/lists/*")
        # 离线包
        if self.offline_package:
            pkg_name = Path(self.offline_package).name
            lines.append(f"COPY {self.offline_package} /tmp/{pkg_name}")
            lines.append(f"RUN pip install --no-cache-dir /tmp/{pkg_name} || true")
        else:
            lines.append("COPY . .")
        # 环境变量
        for k, v in self.env.items():
            lines.append(f"ENV {k}={v}")
        # 非 root
        if self.user:
            lines.append(f"RUN groupadd -g {self.uid} {self.user} || true \\")
            lines.append(f"    && useradd -m -u {self.uid} -g {self.user} {self.user} || true")
            lines.append(f"USER {self.user}")
        # 端口
        if self.port:
            lines.append(f"EXPOSE {self.port}")
        # 健康检查
        if self.healthcheck:
            lines.append(f"HEALTHCHECK --interval=30s --timeout=5s --retries=3 \\")
            lines.append(f"    CMD python -c \"import mg; print('ok')\" || exit 1")
        # EntryPoint
        if self.entrypoint:
            entry_str = '["' + '", "'.join(self.entrypoint) + '"]'
            lines.append(f"ENTRYPOINT {entry_str}")
        return lines

    def save(self, path: str | Path) -> None:
        """保存到文件."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.generate(), encoding="utf-8")
        log.info(f"Dockerfile saved: {p}")


__all__ = ["DockerfileGenerator"]
