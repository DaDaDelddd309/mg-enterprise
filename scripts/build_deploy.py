"""生成所有部署文件 (D5 实战)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.deploy import DeploymentBuilder


def main() -> None:
    builder = DeploymentBuilder()
    print("=" * 60)
    print("MG-MGX 私有化部署 - 生成所有部署文件")
    print("=" * 60)
    result = builder.build_all()
    print()
    print("[生成的文件]")
    for key, value in result.items():
        if isinstance(value, list):
            for v in value:
                print(f"  - [{key}] {v}")
        else:
            print(f"  - [{key}] {value}")
    print()
    # 列出所有文件
    print("[实际文件列表]")
    for f in sorted(builder.build_dir.rglob("*")):
        if f.is_file():
            size = f.stat().st_size
            print(f"  - {f.relative_to(builder.build_dir)} ({size} bytes)")
    print()
    print("=" * 60)
    print("DONE! 用户可:")
    print("  - Windows: build\\install.ps1 一键安装")
    print("  - Linux/macOS: bash build/install.sh 一键安装")
    print("  - Docker: docker-compose -f build/docker-compose.yml up -d")
    print("  - 单文件 EXE: pyinstaller build/mg-mgx.spec")
    print("=" * 60)


if __name__ == "__main__":
    main()
