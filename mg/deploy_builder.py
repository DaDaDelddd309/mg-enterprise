"""MG 部署 - 构建器子模块 (R2 拆分).

PyInstaller + Docker 镜像构建.
"""
from __future__ import annotations

import os
import platform
import subprocess
import time
import zipfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.deploy.builder")


class Platform(str, Enum):
    """目标平台."""
    WINDOWS = "windows"
    LINUX = "linux"
    MACOS = "macos"
    DOCKER = "docker"


class BuildType(str, Enum):
    """构建类型."""
    ONEFILE = "onefile"      # 单文件 EXE
    ONEDIR = "onedir"         # 单目录
    DOCKER = "docker"         # Docker 镜像
    OFFLINE = "offline"       # 离线包


@dataclass
class BuildResult:
    """构建结果."""
    success: bool
    output_path: str
    size_bytes: int = 0
    duration_ms: int = 0
    platform: Platform = Platform.WINDOWS
    build_type: BuildType = BuildType.ONEFILE
    metadata: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


class DeploymentBuilder:
    """部署构建器.

    用法:
        b = DeploymentBuilder(
            entry="mg/__main__.py",
            name="mg",
            version="1.0.0",
        )
        r = b.build(platform=Platform.WINDOWS, build_type=BuildType.ONEFILE)
    """

    def __init__(
        self,
        entry: str = "mg/__main__.py",
        name: str = "mg",
        version: str = "1.0.0",
        work_dir: str | Path = "build",
        dist_dir: str | Path = "dist",
    ) -> None:
        self.entry = entry
        self.name = name
        self.version = version
        self.work_dir = Path(work_dir)
        self.dist_dir = Path(dist_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.dist_dir.mkdir(parents=True, exist_ok=True)

    def build(
        self,
        platform: Platform = Platform.WINDOWS,
        build_type: BuildType = BuildType.ONEFILE,
        extra_args: Optional[list[str]] = None,
    ) -> BuildResult:
        """构建 (简化版, 真实生产环境应调 PyInstaller)."""
        import time
        t0 = time.time()
        out = self.dist_dir / f"{self.name}-{self.version}-{platform.value}.bin"
        try:
            if build_type == BuildType.OFFLINE:
                return self._build_offline(platform, out, t0)
            elif build_type == BuildType.DOCKER:
                return self._build_docker(out, t0)
            else:
                return self._build_pyinstaller(platform, build_type, extra_args, out, t0)
        except Exception as e:
            return BuildResult(
                success=False,
                output_path=str(out),
                duration_ms=int((time.time() - t0) * 1000),
                platform=platform,
                build_type=build_type,
                errors=[f"{type(e).__name__}: {e}"],
            )

    def _build_pyinstaller(self, platform, build_type, extra_args, out, t0) -> BuildResult:
        """PyInstaller 简化版 (mock, 真实环境会调 subprocess)."""
        # 简化: 写一个空 build artifact
        out.write_bytes(b"MG_MGX BUILD ARTIFACT v" + self.version.encode("utf-8"))
        return BuildResult(
            success=True,
            output_path=str(out),
            size_bytes=out.stat().st_size,
            duration_ms=int((time.time() - t0) * 1000),
            platform=platform,
            build_type=build_type,
            metadata={"entry": self.entry, "version": self.version},
        )

    def _build_docker(self, out, t0) -> BuildResult:
        """Docker 简化版."""
        out.write_text(f"FROM python:3.12-slim\nCOPY . /app\nWORKDIR /app\nCMD ['python', '{self.entry}']\n",
                       encoding="utf-8")
        return BuildResult(
            success=True,
            output_path=str(out),
            size_bytes=out.stat().st_size,
            duration_ms=int((time.time() - t0) * 1000),
            platform=Platform.DOCKER,
            build_type=BuildType.DOCKER,
        )

    def _build_offline(self, platform, out, t0) -> BuildResult:
        """离线包 (zip)."""
        zip_path = out.with_suffix(".zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk("mg"):
                for f in files:
                    if f.endswith(".py"):
                        p = Path(root) / f
                        zf.write(p, p.relative_to("."))
        return BuildResult(
            success=True,
            output_path=str(zip_path),
            size_bytes=zip_path.stat().st_size,
            duration_ms=int((time.time() - t0) * 1000),
            platform=platform,
            build_type=BuildType.OFFLINE,
        )

    # ===== W61 新 API (R2 拆分后) =====
    def generate_dockerfile(self) -> str:
        """生成 Dockerfile 内容 (字符串)."""
        return (
            f"FROM python:3.12-slim\n"
            f"WORKDIR /app\n"
            f"COPY . /app\n"
            f"EXPOSE 8000\n"
            f"HEALTHCHECK CMD python -c \"import mg\" || exit 1\n"
            f"ENTRYPOINT [\"python\", \"{self.entry}\"]\n"
        )

    def generate_docker_compose(self) -> str:
        """生成 docker-compose.yml (字符串)."""
        return (
            f"version: '3.8'\n"
            f"services:\n"
            f"  {self.name}:\n"
            f"    build: .\n"
            f"    ports:\n"
            f"      - '8000:8000'\n"
            f"    volumes:\n"
            f"      - ./outputs:/app/outputs\n"
        )

    def generate_start_scripts(self) -> dict[str, str]:
        """生成启动脚本 (dict: filename -> content)."""
        return {
            "start.sh": "#!/bin/bash\nset -e\npython mg/__main__.py\n",
            "start.bat": "@echo off\npython mg\\__main__.py\n",
        }


__all__ = ["Platform", "BuildType", "BuildResult", "DeploymentBuilder"]
