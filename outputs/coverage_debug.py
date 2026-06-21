"""Debug: 看 coverage 为什么 0/0."""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MG_MGX")
env = {"PYTHONPATH": str(ROOT), "NO_COLOR": "1", "PYTHONIOENCODING": "utf-8", "PYTHONWARNINGS": "ignore"}

# 先删旧 .coverage
coverage_data = ROOT / ".coverage"
if coverage_data.exists():
    coverage_data.unlink()
    print("removed .coverage")

test_files = sorted(ROOT.glob("tests/test_*.py"))
print(f"test files: {len(test_files)}")

# 跑 5 个
sample = test_files[:5]
for tf in sample:
    print(f"run {tf.name} ...")
    r = subprocess.run(
        [sys.executable, "-m", "coverage", "run", "--source=mg", str(tf)],
        cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120
    )
    print(f"  rc={r.returncode}, stdout last: {r.stdout.strip().split(chr(10))[-1] if r.stdout.strip() else 'EMPTY'}")

# 报告
r = subprocess.run(
    [sys.executable, "-m", "coverage", "report"],
    cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
)
print("REPORT:")
print(r.stdout[:2000])
print("---STDERR---")
print(r.stderr[:500])
