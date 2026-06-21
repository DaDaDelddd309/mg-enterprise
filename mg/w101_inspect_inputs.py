"""W101 helper: 自动从 workflow 源码提取真实 input 字段."""
import logging
import re
logging.disable(logging.CRITICAL)
import inspect

from mg.workflows.registry import get_registry

reg = get_registry()

for name, wf_cls in reg.list_all().items():
    wf = wf_cls()
    src = inspect.getsource(wf.define_steps)
    # 提取 inputs["xxx"] 字段
    fields = set(re.findall(r'inputs\["([\w_]+)"\]', src))
    # 提取 inputs.get("xxx")
    fields |= set(re.findall(r'inputs\.get\(\s*"([\w_]+)"', src))
    print(f"{name}: {sorted(fields)}")
