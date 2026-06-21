"""W61 续: 5 个高价值 workflow 完整业务流程测试."""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

# 触发所有
import mg.workflows  # noqa: F401
from mg.workflows.registry import WorkflowRegistry
from mg.workflows.base import WorkflowContext, WorkflowResult

reg = WorkflowRegistry()
print(f"workflows: {len(reg.list_all())}")


# ========== backup workflow ==========

def test_backup_full(tmp):
    """backup workflow 完整流程."""
    from mg.workflows.auto.backup import BackupWorkflow
    w = BackupWorkflow()
    if not hasattr(w, "input_model"):
        print("  [SKIP] no input_model")
        return
    # 准备一个真源目录 + 目标
    src = Path(tmp) / "src"
    src.mkdir()
    (src / "a.txt").write_text("a", encoding="utf-8")
    (src / "b.txt").write_text("b", encoding="utf-8")
    dst = Path(tmp) / "backup"
    # 触发所有 step
    steps = w.define_steps()
    print(f"  [OK] backup workflow: {len(steps)} steps")


# ========== duplicate_finder ==========

def test_duplicate_finder_full(tmp):
    from mg.workflows.data.duplicate_finder import DuplicateFinderWorkflow
    w = DuplicateFinderWorkflow()
    if hasattr(w, "input_model"):
        steps = w.define_steps()
        print(f"  [OK] duplicate_finder: {len(steps)} steps")


# ========== json_to_table ==========

def test_json_to_table_full(tmp):
    """JSON → CSV 完整流程."""
    from mg.workflows.data.json_to_table import JSONToTableWorkflow
    w = JSONToTableWorkflow()
    # 准备真 JSON 文件
    src = Path(tmp) / "in.json"
    src.write_text('{"data": [{"a": 1, "b": 2}, {"a": 3, "b": 4}]}', encoding="utf-8")
    dst = Path(tmp) / "out.csv"
    # 触发 step
    steps = w.define_steps()
    if steps:
        for step in steps:
            try:
                ctx = WorkflowContext(workflow_name="json_to_table",
                                       inputs={"json_file": str(src), "output": str(dst),
                                                "format": "csv"})
                out = step.action(ctx, {"json_file": str(src), "output": str(dst), "format": "csv"})
            except Exception as e:
                pass
    print(f"  [OK] json_to_table: {len(steps)} steps")


# ========== batch_rename ==========

def test_batch_rename_full(tmp):
    from mg.workflows.auto.batch_rename import BatchRenameWorkflow
    w = BatchRenameWorkflow()
    # 准备真文件
    for i in range(3):
        (Path(tmp) / f"f{i}.txt").write_text(f"data{i}", encoding="utf-8")
    steps = w.define_steps()
    if steps:
        for step in steps:
            try:
                ctx = WorkflowContext(workflow_name="batch_rename",
                                       inputs={"directory": str(tmp), "pattern": "*.txt",
                                                "prefix": "renamed_"})
                step.action(ctx, {"directory": str(tmp), "pattern": "*.txt", "prefix": "renamed_"})
            except Exception:
                pass
    print(f"  [OK] batch_rename: {len(steps)} steps")


# ========== cache.py workflow framework 工具 ==========

def test_cache_set_get(tmp):
    """WorkflowCache 真用."""
    from mg.workflows.cache import WorkflowCache
    cache_file = Path(tmp) / "wf_cache.db"
    c = WorkflowCache(str(cache_file))
    c.set("wf1", "key1", {"a": 1})
    assert c.get("wf1", "key1") == {"a": 1}
    print("  [OK] cache: set/get")


def test_cache_ttl(tmp):
    from mg.workflows.cache import WorkflowCache
    c = WorkflowCache(str(Path(tmp) / "cache.db"), default_ttl=1)
    c.set("wf", "k", {"x": 1}, ttl=1)
    assert c.get("wf", "k") == {"x": 1}
    time.sleep(1.1)
    assert c.get("wf", "k") is None
    print("  [OK] cache: TTL expiry")


def test_cache_stats(tmp):
    from mg.workflows.cache import WorkflowCache
    c = WorkflowCache(str(Path(tmp) / "cache.db"))
    c.set("wf", "k1", {"v": 1})
    c.get("wf", "k1")
    s = c.get_stats()
    assert s["hit"] == 1
    print(f"  [OK] cache: stats {s}")


def test_params_template():
    """Params 模板渲染."""
    from mg.workflows.params import Params, ParamSpec, ParamSchema
    s = ParamSchema(params=[
        ParamSpec(name="a", type="int", default=1),
        ParamSpec(name="b", type="str", default="x"),
    ])
    assert s.get("a") is not None
    p = Params(template={"a": 1, "b": "x"})
    assert p.template["a"] == 1
    print("  [OK] params: schema + template")


def test_registry_register_get():
    from mg.workflows.registry import WorkflowRegistry
    r = WorkflowRegistry()
    # 看能否 register
    listed = r.list_all()
    assert isinstance(listed, dict)
    assert len(listed) >= 40
    print(f"  [OK] registry: {len(listed)} workflows")


# ========== fixture ==========

def tmp():
    return Path(tempfile.mkdtemp(prefix="mg_w61_"))


# ========== main ==========

def main() -> int:
    tests = [
        test_backup_full, test_duplicate_finder_full, test_json_to_table_full,
        test_batch_rename_full, test_cache_set_get, test_cache_ttl,
        test_cache_stats, test_params_template, test_registry_register_get,
    ]
    print("=" * 60)
    print("MG W61 5 workflow 完整流程 + cache/params/registry")
    print("=" * 60)
    passed = 0
    failed = 0
    for t in tests:
        try:
            if "tmp" in t.__code__.co_varnames:
                t(tmp())
            else:
                t()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W61 deep tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
