"""W9 回滚 + 重做 except pass 修复.

之前版本在 except 块内 'log = get_logger(...)' 赋值, 触发了 Python
UnboundLocalError (因为外层也有 log 变量).
新版本: 用 inline 'get_logger(__name__).debug(...)' 不污染 log 变量.
"""
from __future__ import annotations

import re
from pathlib import Path

LOGGER_IMPORT = "from mg.utils.logger import get_logger"


def fix_file(path: str) -> int:
    p = Path(path)
    src = p.read_text(encoding="utf-8", errors="ignore")
    orig = src
    # 1. 先回滚旧版本 (log = get_logger(__name__) + log.debug)
    old_pattern = re.compile(
        r"(\bexcept\s+(?:Exception|BaseException)(?:\s+as\s+\w+)?:\s*\n)"
        r"(\s+)log\s*=\s*get_logger\(__name__\)\s*\n"
        r"(\s+)log\.debug\(\"swallowed\", exc_info=True\)\s*\n",
        re.MULTILINE,
    )
    src = old_pattern.sub(lambda m: f"{m.group(1)}{m.group(2)}get_logger(__name__).debug(\"swallowed\", exc_info=True)\n", src)
    # 2. 再处理剩余的 except pass
    pattern = re.compile(
        r"(\bexcept\s+(?:Exception|BaseException)(?:\s+as\s+\w+)?:\s*\n)"
        r"(\s+)pass\s*\n",
        re.MULTILINE,
    )
    matches = list(pattern.finditer(src))
    if not matches and src == orig:
        return 0
    def repl(m: re.Match) -> str:
        indent = m.group(2)
        return f"{m.group(1)}{indent}get_logger(__name__).debug(\"swallowed\", exc_info=True)\n"
    new_src = pattern.sub(repl, src)
    if new_src == orig:
        return 0
    # 3. 加 import (如果没有)
    if "get_logger" not in new_src:
        m = re.search(r"^(from __future__ import annotations\s*\n)", new_src, re.MULTILINE)
        if m:
            new_src = new_src[:m.end()] + LOGGER_IMPORT + "\n\n" + new_src[m.end():]
        else:
            new_src = LOGGER_IMPORT + "\n\n" + new_src
    # 4. 写
    p.write_text(new_src, encoding="utf-8")
    return len(matches) + len(old_pattern.findall(orig))


def main() -> None:
    print("W9 重做 except pass 修复 (回滚 + 重新)")
    files: list[str] = []
    for base in [r"D:\MG_MGX\mg", r"D:\MG_MGX\scripts"]:
        p = Path(base)
        for f in p.rglob("*.py"):
            s = str(f)
            if "__pycache__" in s or "w9_" in s or "test_" in s:
                continue
            files.append(s)
    total = 0
    for f in files:
        n = fix_file(f)
        if n > 0:
            print(f"  {Path(f).name}: {n}")
            total += n
    print(f"\n修复/回滚: {total} 处")


if __name__ == "__main__":
    main()
