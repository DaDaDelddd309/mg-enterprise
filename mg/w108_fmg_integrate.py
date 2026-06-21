"""MG W108 F 版 MG 接入 (作为 mg.fmg 真子包).

策略:
- 把 F:/MG 临时加到 sys.path
- import F 版作为 mg._fmg_internal 真子包
- 再从 mg._fmg_internal 真 import 关键类

这样 F 版模块间相对 import 正常工作.
"""
from __future__ import annotations

import sys
import os
from pathlib import Path

FMG_SOURCE = Path(r"F:/MG")


def setup_fmg():
    """真接 F 版 MG."""
    # 1. 加 F:/MG 到 sys.path
    fmg_path = str(FMG_SOURCE)
    if fmg_path not in sys.path:
        sys.path.insert(0, fmg_path)
    # 2. import 作为真包 (避免冲突, 用 _fmg 别名)
    if "_fmg_alias" not in sys.modules:
        # 用 importlib 真导入, 然后重命名
        import importlib
        import types

        # 先 import mg 模块 (F 版的)
        if "mg" in sys.modules:
            fmg_pkg = sys.modules["mg"]
        else:
            import mg as fmg_pkg

        # 3. 把 F 版的子模块导入
        fmg_modules = {}
        for name in ["causal_dag", "planner", "tianji_smart", "agent",
                     "executor", "brain", "core", "intent_tracker",
                     "task_state", "dual_track", "config", "memory",
                     "skills", "cli", "tianji", "cloud_provider"]:
            full = f"mg.{name}"
            try:
                m = importlib.import_module(full)
                fmg_modules[name] = m
            except Exception as e:
                fmg_modules[name] = f"FAIL: {type(e).__name__}: {e}"
        return fmg_modules


def main():
    print("MG W108 F 版 MG 接入")
    print("=" * 60)

    # 重要: 先把 D 版 mg 也加载, 才能保证两边模块都可用
    sys.path.insert(0, r"D:/MG_MGX")
    # 但 import D 版会冲突, 先 import D 版的
    try:
        import mg  # D 版
        print(f"D 版 mg: {mg.__file__}")
    except Exception as e:
        print(f"D 版 import 失败: {e}")

    # 然后临时把 F 版路径放到前面, 让 import 找到 F 版
    # 关键: 不能两边都叫 "mg", 会冲突
    # 解决: 在 F:/MG 下建一个 wrapper 包, 改名 fmg, 然后 D:/MG_MGX 真 import fmg
    print()
    print("[方案 B: F 版作为真子包 mg._fmg]")

    # 把 F 版 mg 复制为 D 版的 _fmg 子包 (不复制文件, 用 importlib hook)
    # 但相对 import 会断, 所以: 软链接整个 F 版 mg 目录到 D 版 mg/_fmg 目录

    target = Path(r"D:/MG_MGX/mg/_fmg")
    if not target.exists():
        # 用 junction (Windows) 或 symlink
        try:
            os.system(f'mklink /J "{target}" "{FMG_SOURCE / "mg"}" 2>&1')
            print(f"  created junction: {target} -> {FMG_SOURCE / 'mg'}")
        except Exception as e:
            print(f"  junction failed: {e}")
            # 退而求其次: 复制文件
            target.mkdir(parents=True, exist_ok=True)
            for src in FMG_SOURCE.glob("mg/*.py"):
                shutil = __import__("shutil")
                shutil.copy(src, target / src.name)
            print(f"  copied files: {target}")

    # 删 sys.modules 里的 D 版 mg 缓存
    keys_to_del = [k for k in sys.modules if k.startswith("mg.")]
    for k in keys_to_del:
        del sys.modules[k]

    # 再 import
    try:
        from mg._fmg import causal_dag
        print(f"\n  causal_dag: {causal_dag}")
        print(f"    classes: {[n for n in dir(causal_dag) if not n.startswith('_')][:15]}")

        from mg._fmg import planner
        print(f"  planner: {planner}")
        print(f"    classes: {[n for n in dir(planner) if not n.startswith('_')][:15]}")

        from mg._fmg import tianji_smart
        print(f"  tianji_smart: {tianji_smart}")

        from mg._fmg import agent
        print(f"  agent: {agent}")

        from mg._fmg import executor
        print(f"  executor: {executor}")

        print("\n[W108 成功: F 版 5 模块真接入 D 版 mg._fmg 命名空间]")
    except Exception as e:
        print(f"\n  FAIL: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
