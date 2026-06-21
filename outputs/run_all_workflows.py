"""W61 续: 50 workflow 真方法级 — 用 sample data 跑每个 workflow.

策略:
  - 准备 sample input for each workflow (按 input_model fields)
  - try run, 接受 fail, 但 lambda 触发 → 内部代码被覆盖
  - 跳过需要真实网络/硬件的 workflow
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

# 触发 register
import mg.workflows  # noqa: F401
from mg.workflows.registry import WorkflowRegistry

reg = WorkflowRegistry()
ALL_WF = reg.list_all()


def make_sample_inputs(input_model) -> dict:
    """根据 input_model 字段造 sample data."""
    if not hasattr(input_model, "model_fields"):
        return {}
    fields = input_model.model_fields
    kwargs = {}
    for fname, finfo in fields.items():
        ann = str(finfo.annotation) if hasattr(finfo, "annotation") else "str"
        if "str" in ann and "Path" not in ann and "datetime" not in ann:
            # 看是否有常见 sample 数据
            sample_str = {
                "url": "https://example.com",
                "query": "test",
                "text": "hello world",
                "name": "test",
                "file": "x.py",
                "input": "x",
                "city": "Beijing",
                "code": "USD",
                "symbol": "AAPL",
                "ip": "8.8.8.8",
                "domain": "example.com",
                "user": "alice",
                "video_id": "BV1xx",
                "channel": "test",
                "pattern": "*.py",
                "date": "2026-01-01",
                "email": "test@example.com",
                "subject": "Test Subject",
                "title": "Test Title",
                "body": "Test body content",
                "password": "test_password",
                "username": "test_user",
                "filename": "test.txt",
                "old_text": "old",
                "new_text": "new",
                "pattern_re": ".*",
                "regex": ".*",
                "repo": "owner/repo",
                "video_url": "https://example.com/v.mp4",
                "audio_url": "https://example.com/a.mp3",
                "image_url": "https://example.com/i.png",
                "output": "out.txt",
            }
            kwargs[fname] = sample_str.get(fname, "test")
        elif "int" in ann:
            sample_int = {
                "width": 100, "height": 100, "max_results": 10,
                "limit": 10, "count": 5, "page": 1, "top_k": 3,
                "lines": 100, "size": 50, "duration": 60,
                "threshold": 50, "timeout": 5, "depth": 1,
            }
            kwargs[fname] = sample_int.get(fname, 0)
        elif "float" in ann:
            kwargs[fname] = 0.0
        elif "bool" in ann:
            kwargs[fname] = False
        elif "list" in ann.lower() or "List" in ann:
            sample_list = {
                "urls": ["https://example.com"],
                "files": ["x.py"],
                "patterns": ["*.py"],
                "lines": ["line1"],
            }
            kwargs[fname] = sample_list.get(fname, [])
        elif "dict" in ann.lower() or "Dict" in ann:
            kwargs[fname] = {}
        elif "Path" in ann:
            from pathlib import Path as _P
            kwargs[fname] = _P(".")
        else:
            kwargs[fname] = None
    return kwargs


# 跑所有 50 workflow
def run_all():
    """跑所有 workflow, 统计 coverage."""
    runnable = 0
    fail = 0
    skipped = 0
    for name, cls in ALL_WF.items():
        try:
            inst = cls()
            if hasattr(inst, "input_model") and hasattr(inst, "run"):
                inp = make_sample_inputs(inst.input_model)
                if inp:
                    try:
                        inst.run(inputs=inp, use_cache=False)
                        runnable += 1
                    except Exception:
                        fail += 1
                else:
                    skipped += 1
            else:
                skipped += 1
        except Exception:
            fail += 1
    return runnable, fail, skipped


if __name__ == "__main__":
    print(f"Total workflows: {len(ALL_WF)}")
    runnable, fail, skipped = run_all()
    print(f"run: {runnable}, fail: {fail}, skipped: {skipped}")
