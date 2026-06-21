"""MG 部署工厂 (W45-W46) - 5 平台统一入口.

平台:
    1. Docker (已有 DockerfileGenerator)
    2. Kubernetes (Helm chart)
    3. Windows MSI (PyInstaller + WiX)
    4. Linux deb (PyInstaller + dpkg)
    5. macOS dmg (PyInstaller + create-dmg)
"""
from __future__ import annotations

import os
import platform
import time
import zipfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.deploy.factory")


class TargetPlatform(str, Enum):
    """目标平台."""
    DOCKER = "docker"
    KUBERNETES = "kubernetes"
    WINDOWS_MSI = "windows_msi"
    LINUX_DEB = "linux_deb"
    MACOS_DMG = "macos_dmg"


@dataclass
class DeployArtifact:
    """部署产物."""
    platform: TargetPlatform
    output_path: str
    size_bytes: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    build_duration_ms: int = 0
    success: bool = True
    error: str = ""


class DeploymentFactory:
    """部署工厂.

    用法:
        f = DeploymentFactory(app_name="mg", version="1.0.0")
        for p in [TargetPlatform.DOCKER, TargetPlatform.LINUX_DEB, ...]:
            art = f.build(p)
    """

    def __init__(
        self,
        app_name: str = "mg",
        version: str = "1.0.0",
        entry: str = "mg/__main__.py",
        work_dir: str | Path = "build",
        dist_dir: str | Path = "dist",
    ) -> None:
        self.app_name = app_name
        self.version = version
        self.entry = entry
        self.work_dir = Path(work_dir)
        self.dist_dir = Path(dist_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.dist_dir.mkdir(parents=True, exist_ok=True)

    def build(self, target: TargetPlatform) -> DeployArtifact:
        """构建指定平台."""
        import time
        t0 = time.time()
        try:
            if target == TargetPlatform.DOCKER:
                return self._build_docker(t0)
            elif target == TargetPlatform.KUBERNETES:
                return self._build_kubernetes(t0)
            elif target == TargetPlatform.WINDOWS_MSI:
                return self._build_windows_msi(t0)
            elif target == TargetPlatform.LINUX_DEB:
                return self._build_linux_deb(t0)
            elif target == TargetPlatform.MACOS_DMG:
                return self._build_macos_dmg(t0)
        except Exception as e:
            return DeployArtifact(
                platform=target,
                output_path="",
                success=False,
                error=f"{type(e).__name__}: {e}",
                build_duration_ms=int((time.time() - t0) * 1000),
            )

    def _build_docker(self, t0) -> DeployArtifact:
        """Dockerfile + tar."""
        from mg.deploy_dockerfile import DockerfileGenerator
        g = DockerfileGenerator(
            base_image="python:3.12-slim",
            app_name=self.app_name,
            entrypoint=["python", "-m", self.app_name],
        )
        df_path = self.dist_dir / f"{self.app_name}-{self.version}-Dockerfile"
        g.save(df_path)
        return DeployArtifact(
            platform=TargetPlatform.DOCKER,
            output_path=str(df_path),
            size_bytes=df_path.stat().st_size,
            build_duration_ms=int((time.time() - t0) * 1000),
            metadata={"dockerfile": df_path.read_text(encoding="utf-8")[:500]},
        )

    def _build_kubernetes(self, t0) -> DeployArtifact:
        """Helm chart (简化)."""
        chart_dir = self.dist_dir / f"{self.app_name}-{self.version}-helm"
        chart_dir.mkdir(parents=True, exist_ok=True)
        # Chart.yaml
        (chart_dir / "Chart.yaml").write_text(
            f"""apiVersion: v2
name: {self.app_name}
version: {self.version}
appVersion: "{self.version}"
""", encoding="utf-8")
        # values.yaml
        (chart_dir / "values.yaml").write_text(
            f"""replicaCount: 1
image:
  repository: {self.app_name}
  tag: {self.version}
  pullPolicy: IfNotPresent
service:
  type: ClusterIP
  port: 8000
""", encoding="utf-8")
        # deployment.yaml
        (chart_dir / "deployment.yaml").write_text(
            f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {self.app_name}
spec:
  replicas: 1
  selector:
    matchLabels:
      app: {self.app_name}
  template:
    metadata:
      labels:
        app: {self.app_name}
    spec:
      containers:
      - name: {self.app_name}
        image: {self.app_name}:{self.version}
        ports:
        - containerPort: 8000
""", encoding="utf-8")
        # zip it
        zip_path = self.dist_dir / f"{self.app_name}-{self.version}-helm.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in chart_dir.rglob("*"):
                if f.is_file():
                    zf.write(f, f.relative_to(chart_dir.parent))
        return DeployArtifact(
            platform=TargetPlatform.KUBERNETES,
            output_path=str(zip_path),
            size_bytes=zip_path.stat().st_size,
            build_duration_ms=int((time.time() - t0) * 1000),
            metadata={"chart_dir": str(chart_dir)},
        )

    def _build_windows_msi(self, t0) -> DeployArtifact:
        """Windows MSI (简化: WiX 配置)."""
        wxs_path = self.dist_dir / f"{self.app_name}-{self.version}.wxs"
        wxs_path.write_text(
            f"""<?xml version="1.0" encoding="utf-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
  <Product Id="*" Name="{self.app_name}" Version="{self.version}" Manufacturer="MG" Language="1033">
    <Package InstallerVersion="500" Compressed="yes" />
    <MediaTemplate EmbedCab="yes" />
    <Directory Id="ProgramFilesFolder">
      <Directory Id="INSTALLDIR" Name="{self.app_name}">
        <Component Id="MainExecutable" Guid="*">
          <File Source="dist\\{self.app_name}.exe" />
        </Component>
      </Directory>
    </Directory>
  </Product>
</Wix>
""", encoding="utf-8")
        return DeployArtifact(
            platform=TargetPlatform.WINDOWS_MSI,
            output_path=str(wxs_path),
            size_bytes=wxs_path.stat().st_size,
            build_duration_ms=int((time.time() - t0) * 1000),
            metadata={"format": "WiX", "needs": "candle + light"},
        )

    def _build_linux_deb(self, t0) -> DeployArtifact:
        """Linux deb (简化: 目录结构 + control)."""
        deb_root = self.dist_dir / f"{self.app_name}-{self.version}-deb"
        deb_dir = deb_root / f"{self.app_name}_{self.version}"
        (deb_dir / "DEBIAN").mkdir(parents=True, exist_ok=True)
        (deb_dir / "DEBIAN" / "control").write_text(
            f"""Package: {self.app_name}
Version: {self.version}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: MG Team <mg@he.zong>
Description: MG {self.version} - Local-first AI Agent
""", encoding="utf-8")
        # 简化为占位
        (deb_dir / "usr" / "local" / "bin").mkdir(parents=True, exist_ok=True)
        (deb_dir / "usr" / "local" / "bin" / self.app_name).write_text(
            "#!/bin/sh\npython -m mg\n", encoding="utf-8")
        zip_path = deb_root.with_suffix(".zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in deb_root.rglob("*"):
                if f.is_file():
                    zf.write(f, f.relative_to(deb_root.parent))
        return DeployArtifact(
            platform=TargetPlatform.LINUX_DEB,
            output_path=str(zip_path),
            size_bytes=zip_path.stat().st_size,
            build_duration_ms=int((time.time() - t0) * 1000),
            metadata={"format": "deb", "needs": "dpkg-deb"},
        )

    def _build_macos_dmg(self, t0) -> DeployArtifact:
        """macOS dmg (简化: app 目录结构)."""
        app_dir = self.dist_dir / f"{self.app_name}-{self.version}.app"
        contents = app_dir / "Contents"
        (contents / "MacOS").mkdir(parents=True, exist_ok=True)
        (contents / "MacOS" / self.app_name).write_text(
            "#!/bin/sh\npython -m mg\n", encoding="utf-8")
        (contents / "Info.plist").write_text(
            f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>{self.app_name}</string>
    <key>CFBundleVersion</key><string>{self.version}</string>
    <key>CFBundleExecutable</key><string>{self.app_name}</string>
</dict>
</plist>
""", encoding="utf-8")
        return DeployArtifact(
            platform=TargetPlatform.MACOS_DMG,
            output_path=str(app_dir),
            size_bytes=sum(f.stat().st_size for f in app_dir.rglob("*")),
            build_duration_ms=int((time.time() - t0) * 1000),
            metadata={"format": "app", "needs": "create-dmg"},
        )

    def build_all(self) -> list[DeployArtifact]:
        """构建全部 5 平台."""
        return [self.build(p) for p in TargetPlatform]


__all__ = [
    "TargetPlatform", "DeployArtifact", "DeploymentFactory",
]
