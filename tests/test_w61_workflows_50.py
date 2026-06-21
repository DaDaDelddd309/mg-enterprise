"""单 workflow 快速测试 - 跳过网络/IO 调用, 只测 schema + define_steps.

不真跑, 因为大部分 workflow 要网络/硬件/真实数据.
本测试关注: 类构造 + 公共方法 + schema.
"""
from __future__ import annotations

import sys
import inspect

# 触发所有 workflow 注册
import mg.workflows  # noqa: F401
from mg.workflows.registry import WorkflowRegistry

reg = WorkflowRegistry()
ALL = reg.list_all()
print(f"discovered: {len(ALL)} workflows")


def main() -> int:
    print("=" * 60)
    print(f"MG W61 workflows 真方法级 (50 个 workflow, 跳过网络调用)")
    print("=" * 60)
    passed = 0
    failed = 0

    for name, cls in ALL.items():
        # 1. 公共方法存在
        for method in ["define_steps", "input_schema", "output_schema", "to_dict", "run"]:
            if not hasattr(cls, method):
                print(f"  [FAIL] {name}: missing {method}")
                failed += 1
                continue
        # 2. 实例化
        try:
            inst = cls()
        except Exception as e:
            print(f"  [FAIL] {name}: instantiate {e}")
            failed += 1
            continue
        # 3. define_steps 返回 list
        try:
            steps = inst.define_steps()
            if not isinstance(steps, list):
                print(f"  [FAIL] {name}: define_steps not list")
                failed += 1
                continue
        except Exception as e:
            print(f"  [FAIL] {name}: define_steps {e}")
            failed += 1
            continue
        # 4. to_dict 返回 dict
        try:
            d = inst.to_dict()
            if not isinstance(d, dict):
                print(f"  [FAIL] {name}: to_dict not dict")
                failed += 1
                continue
        except Exception as e:
            print(f"  [FAIL] {name}: to_dict {e}")
            failed += 1
            continue
        # 5. class attr name
        if not hasattr(cls, "name"):
            print(f"  [FAIL] {name}: missing cls.name")
            failed += 1
            continue
        if not hasattr(cls, "version"):
            print(f"  [FAIL] {name}: missing cls.version")
            failed += 1
            continue
        # OK
        passed += 1

    print(f"\nTotal: {len(ALL)} workflows")
    print(f"Passed: {passed}")
    if failed:
        print(f"Failed: {failed}")
        return 1
    print("[OK] All W61 workflow class methods validated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
