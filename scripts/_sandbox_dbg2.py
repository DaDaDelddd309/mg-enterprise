import sys
sys.path.insert(0, r'D:\MG_MGX')
import tempfile, os
from pathlib import Path
work = Path(tempfile.mkdtemp(prefix='mg_dd_'))
plugin = work / 'p.py'
plugin.write_text("def run(payload):\n    return {'x': 1}\n", encoding='utf-8')
print("plugin:", plugin)
print("exists:", plugin.exists())
from mg.plugin_sandbox import PluginManifest, PluginSandbox
m = PluginManifest(name='p', version='1', entry=str(plugin), allowed_paths=[str(work)], network=False)
sb = PluginSandbox(m, work_dir=work)
r = sb.run({}, timeout=5)
print("result:", r)
# 看 runner 内容
runner = work / '_mg_runner.py'
if runner.exists():
    print("runner exists")
    print("content head:")
    print(runner.read_text(encoding='utf-8')[:500])
