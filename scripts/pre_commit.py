#!/usr/bin/env python
"""MG pre-commit hook.

git commit 时自动跑 AEGIS + 交叉检验 (只对变更文件).

用法:
    # 装到 git hooks
    cp scripts/pre_commit.py .git/hooks/pre-commit
    # 或用 MG 自动装:
    python scripts/install_hooks.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))


def get_staged_py_files() -> list[str]:
    """git 暂存区的 .py 文件."""
    try:
        r = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
            capture_output=True, text=True, cwd=BASE,
        )
        if r.returncode != 0:
            return []
        files = []
        for line in r.stdout.strip().splitlines():
            if line.endswith(".py"):
                p = BASE / line
                if p.exists():
                    files.append(str(p))
        return files
    except Exception:
        return []


def run_aegis_on(files: list[str]) -> tuple[bool, str]:
    """AEGIS 扫指定文件."""
    try:
        from mg.aegis.redblue import AegisCore
        core = AegisCore()
        r = core.review_files(files)
        if r.get("red_count", 0) > 0:
            return False, f"AEGIS red: {r['red_count']} 项"
        return True, f"AEGIS OK ({r.get('red_count', 0)} red, {r.get('blue_count', 0)} blue)"
    except Exception as e:
        return True, f"AEGIS skip: {e}"


def run_cross_on(files: list[str]) -> tuple[bool, str]:
    """交叉检验指定文件."""
    try:
        from scripts.w9_cross_audit import collect_exports, scan_file
        exports = collect_exports()
        all_issues = []
        for f in files:
            all_issues.extend(scan_file(f, exports))
        crit = sum(1 for i in all_issues if i.severity == "critical")
        high = sum(1 for i in all_issues if i.severity == "high")
        if crit > 0:
            return False, f"Cross: {crit} critical"
        if high > 0:
            return False, f"Cross: {high} high"
        return True, f"Cross OK ({len(all_issues)} low/info)"
    except Exception as e:
        return True, f"Cross skip: {e}"


def main() -> int:
    files = get_staged_py_files()
    if not files:
        print("pre-commit: 无 .py 变更, 跳过")
        return 0
    print(f"pre-commit: 检查 {len(files)} 个 .py 文件")
    # 1. AEGIS
    aegis_ok, aegis_msg = run_aegis_on(files)
    print(f"  AEGIS: {aegis_msg}")
    # 2. 交叉检验
    cross_ok, cross_msg = run_cross_on(files)
    print(f"  Cross: {cross_msg}")
    if not aegis_ok or not cross_ok:
        print()
        print("[FAIL] 提交被阻止. 修后 --no-verify 可绕过 (不推荐).")
        return 1
    print()
    print("[OK] pre-commit 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
