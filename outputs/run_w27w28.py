import subprocess, re, sys, os
from pathlib import Path
tests = ["test_plugin.py", "test_audit.py", "test_report.py", "test_adapter.py", "test_judge.py", "test_plugin_examples.py"]
total = 0
passed = 0
env = os.environ.copy()
env["PYTHONPATH"] = "D:\\MG_MGX"
env["NO_COLOR"] = "1"
env["PYTHONWARNINGS"] = "ignore"
for f in tests:
    p = Path("D:/MG_MGX/tests") / f
    r = subprocess.run([sys.executable, str(p)], capture_output=True, text=True, env=env, timeout=60)
    out = r.stdout + r.stderr
    m = re.search(r"Total:\s*(\d+)/(\d+)\s*tests? passed", out)
    if m:
        p_, t_ = int(m.group(1)), int(m.group(2))
        passed += p_; total += t_
        print(f"  {f} :: {p_}/{t_}")
        continue
    m = re.search(r"Total:\s*(\d+)\s*tests\s*$", out, re.MULTILINE)
    if m:
        t_ = int(m.group(1))
        passed += t_; total += t_
        print(f"  {f} :: {t_}/{t_} (legacy format)")
        continue
    m = re.search(r"All \w+ tests? passed", out)
    if m:
        pc = len(re.findall(r"\[PASS\]", out))
        passed += pc; total += pc
        print(f"  {f} :: {pc}/{pc} (counted by [PASS])")
        continue
    print(f"  {f} :: NO MATCH (returncode={r.returncode})")
print(f"=== {passed}/{total} ===")
