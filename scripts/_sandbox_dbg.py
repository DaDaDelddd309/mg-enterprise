import tempfile
import os
import sys
sys.path.insert(0, r'D:\MG_MGX')
work = tempfile.mkdtemp(prefix='mg_xx_')
p1 = os.path.join(work, 'net_plugin.py')
with open(p1, 'w', encoding='utf-8') as f:
    f.write("import socket\ndef run(payload):\n    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n    return {'connected': True}\n")
p2 = os.path.join(work, 'path_plugin.py')
with open(p2, 'w', encoding='utf-8') as f:
    f.write("def run(payload):\n    with open('C:/Windows/system.ini', 'r') as f:\n        return {'content': f.read()[:100]}\n")
print("Plugin paths:", p1, p2)
from mg.plugin_sandbox import PluginManifest, PluginSandbox
m = PluginManifest(name='np', version='1', entry=p1, allowed_paths=[work], network=False)
r = PluginSandbox(m, work_dir=work).run({}, timeout=5)
print("NET:", r)
m2 = PluginManifest(name='pp', version='1', entry=p2, allowed_paths=[work], network=False)
r2 = PluginSandbox(m2, work_dir=work).run({}, timeout=5)
print("PATH:", r2)
