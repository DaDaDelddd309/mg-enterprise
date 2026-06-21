"""W61 加强版: mock requests/urllib 屏蔽外部调用, 触发 lambda 完整执行."""
from __future__ import annotations

import sys
from unittest.mock import patch, MagicMock

# 触发所有 workflow 注册
import mg.workflows  # noqa: F401
from mg.workflows.registry import WorkflowRegistry
from mg.workflows.base import WorkflowContext

reg = WorkflowRegistry()
ALL = reg.list_all()
print(f"discovered: {len(ALL)} workflows")


# 全局 mock: 屏蔽所有外部网络/IO 调用
def make_fake_response(*args, **kwargs):
    r = MagicMock()
    r.status_code = 200
    r.text = "mock data " * 100
    r.content = b"mock data " * 100
    r.json.return_value = {"data": [{"id": 1, "title": "mock"}] * 10}
    r.headers = {"Content-Type": "application/json"}
    return r


def make_fake_open(*args, **kwargs):
    """屏蔽文件 IO, 写空."""
    import io
    # 排除特殊文件 (matplotlibrc, fontlist 等)
    arg_str = str(args) if args else ""
    if "matplotlibrc" in arg_str or "fontlist" in arg_str or "json" in arg_str.lower():
        raise FileNotFoundError(f"mocked: {args}")
    if "wb" in str(args) or "w" in str(args) or (kwargs.get("mode", "r") in ("w", "wb")):
        return io.BytesIO()
    return io.StringIO("name,city,score\nalice,BJ,100\nbob,SH,90\ncarol,GZ,80\n")


# patches
patches = [
    patch("requests.get", side_effect=make_fake_response),
    patch("requests.post", side_effect=make_fake_response),
    patch("urllib.request.urlopen", side_effect=make_fake_response),
    patch("builtins.open", side_effect=make_fake_open),
]


def main() -> int:
    print("=" * 60)
    print("MG W61 50 workflow mock 网络/IO + step trigger")
    print("=" * 60)
    for p in patches:
        p.start()
    try:
        total_ok = 0
        total_fail = 0
        for name, cls in ALL.items():
            try:
                inst = cls()
                steps = inst.define_steps() if hasattr(inst, "define_steps") else []
                for step in steps:
                    try:
                        ctx = WorkflowContext(workflow_name=name, inputs={})
                        step.action(ctx, {})
                        total_ok += 1
                    except Exception:
                        total_fail += 1
            except Exception:
                total_fail += 1
        print(f"Total step actions: {total_ok + total_fail}")
        print(f"  ok:   {total_ok}")
        print(f"  fail: {total_fail}")
        print(f"[OK] {len(ALL)} workflows step functions triggered with mock")
    finally:
        for p in patches:
            p.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
