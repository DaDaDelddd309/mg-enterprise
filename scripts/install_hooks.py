"""安装 MG git hooks.

把 pre_commit.py 复制到 .git/hooks/.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SOURCE = BASE / "scripts" / "pre_commit.py"
GIT_DIR = BASE / ".git"
HOOKS_DIR_NAME = "hooks"
GIT_HOOKS = GIT_DIR / HOOKS_DIR_NAME
TARGET = GIT_HOOKS / "pre-commit"


def main() -> int:
    if not (BASE / ".git").exists():
        print("错误: .git/ 不存在, 不是 git 仓库")
        return 1
    if not SOURCE.exists():
        print(f"错误: {SOURCE} 不存在")
        return 1
    GIT_HOOKS.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE, TARGET)
    # 保留可执行
    try:
        TARGET.chmod(0o755)
    except Exception:
        get_logger(__name__).debug("swallowed", exc_info=True)
    print(f"安装: {TARGET}")
    print("pre-commit hook 已启用, 每次 git commit 时自动跑 AEGIS + Cross 检查")
    return 0


if __name__ == "__main__":
    sys.exit(main())
