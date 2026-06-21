"""W13 修新 except pass."""
import re
from pathlib import Path

LOGGER_IMPORT = "from mg.utils.logger import get_logger"

files = [
    r"D:\MG_MGX\mg\llm_review.py",
    r"D:\MG_MGX\scripts\ci_gate.py",
    r"D:\MG_MGX\scripts\install_hooks.py",
    r"D:\MG_MGX\scripts\perf_trend.py",
]

pattern = re.compile(
    r"(\bexcept\s+(?:Exception|BaseException)(?:\s+as\s+\w+)?:\s*\n)"
    r"(\s+)pass\s*\n",
    re.MULTILINE,
)

DEBUG_CALL = 'get_logger(__name__).debug("swallowed", exc_info=True)\n'

total = 0
for fp in files:
    p = Path(fp)
    if not p.exists():
        print(f"MISSING: {fp}")
        continue
    src = p.read_text(encoding="utf-8")
    orig = src
    matches = list(pattern.finditer(src))
    if not matches:
        print(f"{p.name}: no changes")
        continue
    def repl(m):
        return m.group(1) + m.group(2) + DEBUG_CALL
    new_src = pattern.sub(repl, src)
    if "get_logger" not in new_src:
        m = re.search(r"^(from __future__ import annotations\s*\n)", new_src, re.MULTILINE)
        if m:
            new_src = new_src[:m.end()] + LOGGER_IMPORT + "\n\n" + new_src[m.end():]
        else:
            new_src = LOGGER_IMPORT + "\n\n" + new_src
    p.write_text(new_src, encoding="utf-8")
    print(f"{p.name}: {len(matches)} fixed")
    total += len(matches)
print(f"Total: {total}")
