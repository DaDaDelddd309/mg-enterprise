"""UndoOperator 测试 (W2 D2)."""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.undo import Snapshot, SnapshotMode, UndoOperator


def _make_op(auto: bool = True, max_stack: int = 50) -> tuple[UndoOperator, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="undo_test_"))
    op = UndoOperator(snapshot_dir=tmp / "snaps", max_stack=max_stack, auto_use_git=auto)
    return op, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


def test_snapshot_basic() -> bool:
    """基础 snapshot + undo."""
    op, tmp = _make_op(auto=False)  # 强制 file mode
    try:
        target = tmp / "work"
        target.mkdir()
        (target / "a.txt").write_text("v1", encoding="utf-8")
        # snapshot
        r = op.snapshot([str(target / "a.txt")], description="v1")
        assert r.success, f"snapshot failed: {r.error}"
        assert r.data["mode"] == "file"
        assert r.data["file_count"] == 1
        # 改文件
        (target / "a.txt").write_text("v2", encoding="utf-8")
        # undo
        r2 = op.undo()
        assert r2.success
        assert r2.data["count"] == 1
        # 验证
        assert (target / "a.txt").read_text(encoding="utf-8") == "v1"
    finally:
        _clean(tmp)
    print("  [PASS] test_snapshot_basic")
    return True


def test_snapshot_multiple_files() -> bool:
    """多文件 snapshot."""
    op, tmp = _make_op(auto=False)
    try:
        target = tmp / "work"
        target.mkdir()
        (target / "a.txt").write_text("a", encoding="utf-8")
        (target / "b.txt").write_text("b", encoding="utf-8")
        (target / "c.txt").write_text("c", encoding="utf-8")
        r = op.snapshot([str(target)], description="all")
        assert r.success
        assert r.data["file_count"] == 3
        # 改 2 个
        (target / "a.txt").write_text("a2", encoding="utf-8")
        (target / "b.txt").write_text("b2", encoding="utf-8")
        op.undo()
        assert (target / "a.txt").read_text(encoding="utf-8") == "a"
        assert (target / "b.txt").read_text(encoding="utf-8") == "b"
        assert (target / "c.txt").read_text(encoding="utf-8") == "c"
    finally:
        _clean(tmp)
    print("  [PASS] test_snapshot_multiple_files (3 files)")
    return True


def test_lifo_stack() -> bool:
    """LIFO stack (后入先出)."""
    op, tmp = _make_op(auto=False)
    try:
        target = tmp / "f.txt"
        target.write_text("v1", encoding="utf-8")
        op.snapshot([str(target)], description="v1")  # snap v1
        target.write_text("v2", encoding="utf-8")
        op.snapshot([str(target)], description="v2")  # snap v2
        target.write_text("v3", encoding="utf-8")
        op.snapshot([str(target)], description="v3")  # snap v3
        # undo 应当还原到 v3 (LIFO, 最新一个 snapshot 当时是 v3)
        r = op.peek(5)
        assert r.data["total"] == 3
        op.undo()
        actual = target.read_text(encoding="utf-8")
        assert actual == "v3", f"expected v3 (snapshot 当时是 v3), got {actual}"
        op.undo()
        actual = target.read_text(encoding="utf-8")
        assert actual == "v2", f"expected v2, got {actual}"
        op.undo()
        actual = target.read_text(encoding="utf-8")
        assert actual == "v1", f"expected v1, got {actual}"
    finally:
        _clean(tmp)
    print("  [PASS] test_lifo_stack (3 layers)")
    return True


def test_undo_multiple_count() -> bool:
    """count 一次撤销多层."""
    op, tmp = _make_op(auto=False)
    try:
        target = tmp / "f.txt"
        target.write_text("v1", encoding="utf-8")
        op.snapshot([str(target)], description="v1")
        target.write_text("v2", encoding="utf-8")
        op.snapshot([str(target)], description="v2")
        target.write_text("v3", encoding="utf-8")
        op.snapshot([str(target)], description="v3")
        # count=2 -> 还原 v3 和 v2 (LIFO), 第二次 v2 覆盖 v3 -> 最后状态是 v2
        r = op.undo(count=2)
        assert r.success
        assert r.data["count"] == 2
        assert target.read_text(encoding="utf-8") == "v2", f"expected v2, got {target.read_text(encoding='utf-8')}"
    finally:
        _clean(tmp)
    print("  [PASS] test_undo_multiple_count (count=2)")
    return True


def test_undo_empty_stack() -> bool:
    """空 stack undo 报错."""
    op, tmp = _make_op(auto=False)
    try:
        r = op.undo()
        assert not r.success
        assert "empty" in r.error.lower() or "stack" in r.error.lower()
    finally:
        _clean(tmp)
    print("  [PASS] test_undo_empty_stack")
    return True


def test_max_stack_limit() -> bool:
    """max_stack 限制 (溢出弹最老)."""
    op, tmp = _make_op(auto=False, max_stack=3)
    try:
        target = tmp / "f.txt"
        for i in range(5):
            target.write_text(f"v{i}", encoding="utf-8")
            op.snapshot([str(target)], description=f"v{i}")
        r = op.peek(10)
        assert r.data["total"] == 3, f"expected 3, got {r.data['total']}"
        # 最老的 v0/v1 已被弹出
        # undo 三次, 应回到 v2/v3/v4
        target.write_text("v4-after", encoding="utf-8")
        op.undo()  # -> v4
        assert target.read_text(encoding="utf-8") == "v4"
    finally:
        _clean(tmp)
    print("  [PASS] test_max_stack_limit (max=3, 5 pushes)")
    return True


def test_diff_preview() -> bool:
    """diff preview."""
    op, tmp = _make_op(auto=False)
    try:
        target = tmp / "f.txt"
        target.write_text("original", encoding="utf-8")
        op.snapshot([str(target)], description="original")
        target.write_text("modified", encoding="utf-8")
        r = op.diff()
        assert r.success
        assert r.data["files"][0]["backup_size"] == len("original")
        assert r.data["files"][0]["orig_size"] == len("modified")
        assert r.data["files"][0]["orig_exists"] is True
        assert r.data["files"][0]["backup_exists"] is True
    finally:
        _clean(tmp)
    print("  [PASS] test_diff_preview")
    return True


def test_skip_patterns() -> bool:
    """skip_patterns 生效."""
    op, tmp = _make_op(auto=False)
    try:
        target = tmp / "work"
        target.mkdir()
        (target / "ok.txt").write_text("ok", encoding="utf-8")
        (target / "bad.pyc").write_text("bad", encoding="utf-8")
        r = op.snapshot([str(target)], description="with skip")
        # 应当只 snapshot ok.txt
        if r.data["file_count"] != 1:
            print(f"    [DEBUG] file_count={r.data['file_count']}, paths={r.data['paths']}")
        assert r.data["file_count"] == 1
    finally:
        _clean(tmp)
    print("  [PASS] test_skip_patterns (pyc skipped)")
    return True


def test_size_limit() -> bool:
    """大文件跳过 (mock small limit)."""
    op, tmp = _make_op(auto=False)
    op.max_file_size_mb = 0  # 0 MB = 全部跳过
    try:
        target = tmp / "work"
        target.mkdir()
        (target / "small.txt").write_text("x", encoding="utf-8")
        r = op.snapshot([str(target / "small.txt")], description="tiny limit")
        # 0 MB 限制 -> 1 byte 也会跳过, 无 valid paths -> fail
        assert not r.success
        # 不带 dir, 显式单文件
    finally:
        _clean(tmp)
    print("  [PASS] test_size_limit (max=0 MB)")
    return True


def test_clear() -> bool:
    """clear 清空 stack."""
    op, tmp = _make_op(auto=False)
    try:
        target = tmp / "f.txt"
        for i in range(3):
            target.write_text(f"v{i}", encoding="utf-8")
            op.snapshot([str(target)], description=f"v{i}")
        r = op.clear()
        assert r.success
        assert r.data["cleared"] == 3
        r2 = op.peek()
        assert r2.data["total"] == 0
    finally:
        _clean(tmp)
    print("  [PASS] test_clear (3 cleared)")
    return True


def test_persistence() -> bool:
    """持久化: 重启后 stack 仍在."""
    tmp = Path(tempfile.mkdtemp(prefix="undo_persist_"))
    try:
        # 第一轮
        op1 = UndoOperator(snapshot_dir=tmp / "snaps", auto_use_git=False)
        target = tmp / "f.txt"
        target.write_text("v1", encoding="utf-8")
        op1.snapshot([str(target)], description="v1")
        op1.snapshot([str(target)], description="v2")
        del op1
        # 第二轮: 重新实例化
        op2 = UndoOperator(snapshot_dir=tmp / "snaps", auto_use_git=False)
        r = op2.peek(5)
        assert r.data["total"] == 2
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    print("  [PASS] test_persistence (2 snapshots survived)")
    return True


def test_glob_pattern() -> bool:
    """glob 模式."""
    op, tmp = _make_op(auto=False)
    try:
        target = tmp / "work"
        target.mkdir()
        for i in range(3):
            (target / f"file_{i}.txt").write_text(str(i), encoding="utf-8")
        r = op.snapshot([str(target / "file_*.txt")], description="glob")
        assert r.success
        assert r.data["file_count"] == 3
    finally:
        _clean(tmp)
    print("  [PASS] test_glob_pattern (3 files matched)")
    return True


def test_git_mode() -> bool:
    """Git 模式 (有 git 仓库时)."""
    op, tmp = _make_op(auto=True)
    try:
        target = tmp / "repo"
        target.mkdir()
        (target / "a.txt").write_text("v1", encoding="utf-8")
        # 先 init git
        from git import Repo
        Repo.init(str(target))
        # snapshot
        r = op.snapshot([str(target / "a.txt")], description="git mode test")
        assert r.success
        # 模式应是 git
        assert r.data["mode"] == "git"
        # 改文件
        (target / "a.txt").write_text("v2", encoding="utf-8")
        # undo
        r2 = op.undo()
        assert r2.success
        # 还原成功
        assert (target / "a.txt").read_text(encoding="utf-8") == "v1"
    finally:
        _clean(tmp)
    print("  [PASS] test_git_mode (auto-detect)")
    return True


def test_register_all_includes_undo() -> bool:
    """16 个 operator 全注册."""
    from mg.operators import register_all
    reg_dict = register_all()
    assert "undo" in reg_dict
    assert "cron" in reg_dict
    assert len(reg_dict) >= 15
    print(f"  [PASS] test_register_all_includes_undo ({len(reg_dict)} operators)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("UndoOperator 测试 (W2 D2)")
    print("=" * 60)
    tests = [
        test_snapshot_basic,
        test_snapshot_multiple_files,
        test_lifo_stack,
        test_undo_multiple_count,
        test_undo_empty_stack,
        test_max_stack_limit,
        test_diff_preview,
        test_skip_patterns,
        test_size_limit,
        test_clear,
        test_persistence,
        test_glob_pattern,
        test_git_mode,
        test_register_all_includes_undo,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All UndoOperator tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
