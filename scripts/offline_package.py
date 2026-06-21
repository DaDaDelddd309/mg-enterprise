"""
W26 D3: 离线包生成.
把项目打成 zip + 计算 SHA256 + 写 manifest.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(r"D:\MG_MGX")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def make_offline_package(
    src: Path = ROOT,
    out: Path = ROOT / "build" / "MG_MGX_offline.zip",
) -> dict[str, Any]:
    """打 zip 包 + manifest."""
    out.parent.mkdir(parents=True, exist_ok=True)
    files_meta: list[dict[str, Any]] = []
    skip_dirs = {".git", "__pycache__", ".mypy_cache", "node_modules", ".venv", "venv", "outputs"}
    skip_exts = {".pyc", ".pyd", ".so"}
    t0 = time.time()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in src.rglob("*"):
            if not p.is_file():
                continue
            # 跳过目录
            rel = p.relative_to(src)
            if any(part in skip_dirs for part in rel.parts):
                continue
            # 跳过扩展名
            if p.suffix in skip_exts:
                continue
            # 跳过 outputs 太大
            if "outputs" in rel.parts and p.stat().st_size > 5_000_000:
                continue
            try:
                h = sha256_file(p)
                zf.write(p, arcname=str(rel))
                files_meta.append({
                    "path": str(rel),
                    "size": p.stat().st_size,
                    "sha256": h,
                })
            except Exception:
                pass
    elapsed = int((time.time() - t0) * 1000)
    total_size = sum(m["size"] for m in files_meta)
    manifest = {
        "version": "1.0.0",
        "package": "MG_MGX_offline",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "zip_path": str(out),
        "zip_size": out.stat().st_size,
        "files": len(files_meta),
        "total_uncompressed": total_size,
        "compression_ratio": round(out.stat().st_size / max(total_size, 1), 3),
        "elapsed_ms": elapsed,
        "files_meta_sample": files_meta[:10],
    }
    manifest_path = out.with_suffix(".manifest.json")
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return manifest


def main() -> int:
    print("=" * 60)
    print("MG W26 D3 Offline Package Generator")
    print("=" * 60)
    m = make_offline_package()
    print(f"  Zip:       {m['zip_path']}")
    print(f"  Size:      {m['zip_size'] / 1024 / 1024:.1f} MB")
    print(f"  Files:     {m['files']}")
    print(f"  Uncompressed: {m['total_uncompressed'] / 1024 / 1024:.1f} MB")
    print(f"  Compression: {m['compression_ratio']}")
    print(f"  Time:      {m['elapsed_ms']}ms")
    print(f"  Manifest:  {m['zip_path'].replace('.zip', '.manifest.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
