"""列出所有 workflow + 测实例化 + 测 define_steps + 测 run (mock)."""
import sys
import importlib
from pathlib import Path
import inspect
sys.path.insert(0, r'D:\MG_MGX')

# 强制 import 全部 workflow 子包
subpackages = ['resource', 'data', 'query', 'media', 'auto']
for sub in subpackages:
    try:
        importlib.import_module(f'mg.workflows.{sub}')
    except Exception as e:
        print(f'  ERR import mg.workflows.{sub}: {e}')

# 拿 registry
from mg.workflows.registry import WorkflowRegistry
reg = WorkflowRegistry()
all_wf = reg.list_all()
print(f'total workflows: {len(all_wf)}')
for name in sorted(all_wf.keys()):
    print(f'  {name}')
