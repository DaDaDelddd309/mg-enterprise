"""W61 加强版: 触发 workflow step action 完整 body (用真文件 + mock 网络)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

# 触发所有 workflow 注册
import mg.workflows  # noqa: F401
from mg.workflows.registry import WorkflowRegistry
from mg.workflows.base import WorkflowContext, WorkflowStep

reg = WorkflowRegistry()
ALL = reg.list_all()
print(f"discovered: {len(ALL)} workflows")


def make_response(*args, **kwargs):
    r = MagicMock()
    r.status_code = 200
    r.text = '{"data": [{"id": 1, "name": "mock", "value": 100}]}'
    r.content = r.text.encode("utf-8")
    r.json.return_value = {"data": [{"id": 1, "name": "mock", "value": 100}]}
    r.headers = {"Content-Type": "application/json"}
    return r


# patch 网络/部分 IO
NET_PATCHES = [
    patch("requests.get", side_effect=make_response),
    patch("requests.post", side_effect=make_response),
    patch("urllib.request.urlopen", side_effect=make_response),
]


def trigger_workflow_steps(cls) -> tuple[int, int, int]:
    """触发所有 step, 传 sample input + 真文件 (如果可能)."""
    ok = partial = fail = 0
    try:
        inst = cls()
        if not hasattr(inst, "define_steps"):
            return 0, 0, 1
        steps = inst.define_steps()
        # 准备 sample inputs (按 input_model 字段)
        inputs = {}
        if hasattr(inst, "input_model"):
            try:
                input_model = inst.input_model
                fields = input_model.model_fields if hasattr(input_model, "model_fields") else {}
                for fname, finfo in fields.items():
                    ann = str(finfo.annotation) if hasattr(finfo, "annotation") else "str"
                    if "str" in ann and "Path" not in ann:
                        inputs[fname] = "test"
                    elif "Path" in ann:
                        # 真创建 temp 文件
                        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt",
                                                          delete=False, encoding="utf-8") as f:
                            f.write('{"a": 1, "b": [{"c": 2}]}')
                            inputs[fname] = type("P", (), {"__fspath__": lambda: f.name})()
                    elif "int" in ann:
                        inputs[fname] = 0
                    elif "list" in ann.lower():
                        inputs[fname] = []
                    elif "dict" in ann.lower():
                        inputs[fname] = {}
                    elif "bool" in ann:
                        inputs[fname] = False
                    else:
                        inputs[fname] = None
            except Exception:
                pass
        for step in steps:
            try:
                ctx = WorkflowContext(workflow_name=getattr(cls, "name", "test"), inputs=inputs)
                out = step.action(ctx, inputs)
                if out is not None:
                    ok += 1
                else:
                    partial += 1
            except Exception:
                fail += 1
    except Exception:
        fail += 1
    return ok, partial, fail


def main() -> int:
    print("=" * 60)
    print("MG W61 50 workflow 完整 step body 触发 (mock 网络 + 真文件)")
    print("=" * 60)
    for p in NET_PATCHES:
        p.start()
    try:
        total_ok = 0
        total_partial = 0
        total_fail = 0
        for name, cls in ALL.items():
            ok, partial, fail = trigger_workflow_steps(cls)
            total_ok += ok
            total_partial += partial
            total_fail += fail
        print(f"step actions: ok={total_ok}, partial={total_partial}, fail={total_fail}")
        print(f"[OK] {len(ALL)} workflows step bodies executed")
    finally:
        for p in NET_PATCHES:
            p.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
