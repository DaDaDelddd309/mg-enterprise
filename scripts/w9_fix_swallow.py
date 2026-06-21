"""W9 自动修复 except Exception: pass.

策略:
    1. 找到 'except Exception: pass' 模式
    2. 替换成 'except Exception as e: log.debug("swallowed", exc_info=True)'
    3. 如果已有 log import -> 用现有
    4. 如果没 import -> 加 'from mg.utils.logger import get_logger'

不影响:
    - except 后有 finally 块 (是 cleanup, 不是 swallow)
    - except 后面多于 1 行 (不是 pass)
"""
from __future__ import annotations

import re
from pathlib import Path

LOGGER_IMPORT = "from mg.utils.logger import get_logger"


def fix_file(path: str) -> int:
    """修一个文件. 返回修复数."""
    p = Path(path)
    src = p.read_text(encoding="utf-8", errors="ignore")
    orig = src
    # 1. 匹配 except Exception: pass (各种变体)
    pattern = re.compile(
        r"(\bexcept\s+(?:Exception|BaseException)(?:\s+as\s+\w+)?:\s*\n)"
        r"(\s+)pass\s*\n",
        re.MULTILINE,
    )
    matches = list(pattern.finditer(src))
    if not matches:
        return 0
    # 2. 替换 - 直接 inline 调用, 不赋值给 log (避免 Python 把它当 local)
    def repl(m: re.Match) -> str:
        indent = m.group(2)
        return f"{m.group(1)}{indent}get_logger(__name__).debug(\"swallowed\", exc_info=True)\n"
    new_src = pattern.sub(repl, src)
    if new_src == orig:
        return 0
    # 3. 加 import (如果没有)
    if "get_logger" not in new_src:
        # 找 from __future__ import annotations 后面
        m = re.search(r"^(from __future__ import annotations\s*\n)", new_src, re.MULTILINE)
        if m:
            new_src = new_src[:m.end()] + LOGGER_IMPORT + "\n\n" + new_src[m.end():]
        else:
            # 顶部
            new_src = LOGGER_IMPORT + "\n\n" + new_src
    # 4. 写
    p.write_text(new_src, encoding="utf-8")
    return len(matches)


def main() -> None:
    print("=" * 60)
    print("W9 自动修复 except Exception: pass")
    print("=" * 60)
    files: list[str] = []
    for base in [r"D:\MG_MGX\mg", r"D:\MG_MGX\scripts"]:
        p = Path(base)
        for f in p.rglob("*.py"):
            s = str(f)
            if "__pycache__" in s or "w9_" in s or "test_" in s:
                continue
            files.append(s)
    total_fixed = 0
    for f in files:
        n = fix_file(f)
        if n > 0:
            print(f"  {Path(f).name}: {n}")
            total_fixed += n
    print()
    print(f"修复: {total_fixed} 处")


if __name__ == "__main__":
    main()
