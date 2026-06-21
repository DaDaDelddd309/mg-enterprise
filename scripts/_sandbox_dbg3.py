import sys
sys.path.insert(0, r'D:\MG_MGX')
import tempfile, os, json
from pathlib import Path
work = Path(tempfile.mkdtemp(prefix='mg_dd_'))
plugin = work / 'p.py'
plugin.write_text("def run(payload):\n    return {'x': 1}\n", encoding='utf-8')

# 直接模拟 runner
runner = work / '_mg_runner.py'
runner.write_text("""import json, os, sys
print("[runner] started", file=sys.stderr)
out = {"ok": True, "result": {"x": 1}}
with open(os.environ["MG_OUTPUT"], "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False)
print("[runner] done", file=sys.stderr)
""", encoding='utf-8')

import subprocess
env = {"MG_OUTPUT": str(work / "output.json"), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
proc = subprocess.Popen([sys.executable, "-X", "utf8", str(runner)], cwd=str(work),
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
out, err = proc.communicate(timeout=10)
print("returncode:", proc.returncode)
print("stdout:", out.decode('utf-8', errors='replace'))
print("stderr:", err.decode('utf-8', errors='replace'))
print("output.json exists:", (work / "output.json").exists())
if (work / "output.json").exists():
    print("content:", (work / "output.json").read_text(encoding='utf-8'))
