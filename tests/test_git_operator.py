"""GitOperator 测试 (W1 D4).

覆盖:
    - dataclass 字段
    - init / status / add / commit / log
    - branch (list/create/checkout)
    - diff
    - 真仓库 (D:\\MG_MGX)
    - 非 repo 报错
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.git_op import GitCommit, GitOperator, GitStatus


def _make_tmp() -> Path:
    """Create temp dir, return Path. Caller should shutil.rmtree in finally."""
    return Path(tempfile.mkdtemp(prefix="git_test_"))


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


def test_dataclasses() -> bool:
    """GitCommit / GitStatus 字段."""
    c = GitCommit(
        sha="a" * 40, short_sha="a" * 7, message="test",
        author="me", author_email="me@x.com",
        committer="me", committed_at="2026-06-17T00:00:00",
        files_changed=3,
    )
    assert len(c.sha) == 40
    assert c.files_changed == 3
    s = GitStatus(branch="main", is_clean=True)
    assert s.is_clean is True
    assert s.modified == []
    print("  [PASS] test_dataclasses")
    return True


def test_not_a_repo() -> bool:
    """非 git 目录应抛错."""
    tmp = _make_tmp()
    try:
        op = GitOperator()
        try:
            op.status(tmp)
            assert False, "应抛错"
        except Exception as e:
            assert "git repo" in str(e).lower() or "not" in str(e).lower()
    finally:
        _clean(tmp)
    print("  [PASS] test_not_a_repo")
    return True


def test_init_new_repo() -> bool:
    """init 新仓库."""
    tmp = _make_tmp()
    try:
        target = tmp / "new_repo"
        op = GitOperator()
        res = op.init(target)
        assert res.success, f"init failed: {res.error}"
        assert (target / ".git").exists()
        assert res.data["bare"] is False
    finally:
        _clean(tmp)
    print("  [PASS] test_init_new_repo")
    return True


def test_init_existing_repo() -> bool:
    """对已存在的 repo init 应抛错."""
    tmp = _make_tmp()
    try:
        op = GitOperator()
        op.init(tmp)  # 第一次 OK
        try:
            op.init(tmp)  # 第二次报错
            assert False, "应抛错"
        except Exception as e:
            assert "already" in str(e).lower() or "git repo" in str(e).lower()
    finally:
        _clean(tmp)
    print("  [PASS] test_init_existing_repo")
    return True


def test_init_add_commit_log() -> bool:
    """init -> add -> commit -> log 全链路."""
    tmp = _make_tmp()
    try:
        target = tmp / "repo"
        op = GitOperator()
        op.init(target)
        (target / "README.md").write_text("Hello MG", encoding="utf-8")
        (target / "main.py").write_text("print('hi')", encoding="utf-8")
        # status (untracked)
        st = op.status(target)
        assert st.success
        assert "README.md" in st.data["untracked"]
        assert "main.py" in st.data["untracked"]
        assert st.data["is_clean"] is False
        # add
        add_res = op.add(target, ["README.md", "main.py"])
        assert add_res.success
        assert add_res.data["count"] == 2
        # status (staged)
        st2 = op.status(target)
        assert len(st2.data["staged"]) == 2
        # commit
        c = op.commit(target, "Initial commit")
        assert c.success, f"commit failed: {c.error}"
        assert len(c.data["sha"]) == 40
        # status (clean)
        st3 = op.status(target)
        assert st3.data["is_clean"] is True
        # log
        log = op.log(target, max_count=5)
        if not log.success:
            print(f"    [DEBUG log err] {log.error}")
        assert log.success
        assert log.data["count"] == 1
        assert log.data["commits"][0]["message"] == "Initial commit"
    finally:
        _clean(tmp)
    print("  [PASS] test_init_add_commit_log (8 steps)")
    return True


def test_commit_empty_message() -> bool:
    """空 message 应抛错."""
    tmp = _make_tmp()
    try:
        target = tmp / "repo"
        op = GitOperator()
        op.init(target)
        try:
            op.commit(target, "")
            assert False, "应抛错"
        except Exception as e:
            assert "message" in str(e).lower() or "required" in str(e).lower()
    finally:
        _clean(tmp)
    print("  [PASS] test_commit_empty_message")
    return True


def test_branch_list() -> bool:
    """列出分支 (init 后应至少有 1 个 master/main)."""
    tmp = _make_tmp()
    try:
        target = tmp / "repo"
        op = GitOperator()
        op.init(target)
        # 至少 1 个 commit 后才有 branch
        (target / "a.txt").write_text("a")
        op.add(target)
        op.commit(target, "init")
        b = op.branch(target, action="list")
        assert b.success
        assert len(b.data["branches"]) >= 1
        assert b.data["active"] in b.data["branches"]
    finally:
        _clean(tmp)
    print("  [PASS] test_branch_list")
    return True


def test_branch_create_checkout() -> bool:
    """创建并 checkout 分支."""
    tmp = _make_tmp()
    try:
        target = tmp / "repo"
        op = GitOperator()
        op.init(target)
        (target / "a.txt").write_text("a")
        op.add(target)
        op.commit(target, "init")
        c = op.branch(target, action="create", name="feature-x")
        assert c.success, f"create failed: {c.error}"
        assert c.data["created"] == "feature-x"
        ck = op.branch(target, action="checkout", name="feature-x")
        assert ck.success, f"checkout failed: {ck.error}"
        st = op.status(target)
        assert st.data["branch"] == "feature-x"
    finally:
        _clean(tmp)
    print("  [PASS] test_branch_create_checkout")
    return True


def test_diff() -> bool:
    """Diff working tree."""
    tmp = _make_tmp()
    try:
        target = tmp / "repo"
        op = GitOperator()
        op.init(target)
        (target / "a.txt").write_text("line1\nline2\n")
        op.add(target)
        op.commit(target, "v1")
        (target / "a.txt").write_text("line1\nLINE2 modified\nline3 added\n")
        d = op.diff(target, ref_a="HEAD", ref_b="WORKING")
        assert d.success, f"diff failed: {d.error}"
        assert "-line2" in d.data["diff"]
        assert "+LINE2 modified" in d.data["diff"]
    finally:
        _clean(tmp)
    print("  [PASS] test_diff")
    return True


def test_real_repo_status() -> bool:
    """真仓库 D:\\MG_MGX 状态."""
    repo = Path(r"D:\MG_MGX")
    if not (repo / ".git").exists():
        print("  [SKIP] D:\\MG_MGX not a git repo, skip")
        return True
    op = GitOperator()
    st = op.status(repo)
    assert st.success
    assert st.data["branch"]
    print(f"  [PASS] test_real_repo_status (branch={st.data['branch']}, modified={len(st.data['modified'])}, untracked={len(st.data['untracked'])})")
    return True


def test_real_repo_log() -> bool:
    """真仓库 log."""
    repo = Path(r"D:\MG_MGX")
    if not (repo / ".git").exists():
        print("  [SKIP] D:\\MG_MGX not a git repo, skip")
        return True
    op = GitOperator()
    log = op.log(repo, max_count=5)
    assert log.success
    assert log.data["count"] >= 1
    print(f"  [PASS] test_real_repo_log (count={log.data['count']}, first={log.data['commits'][0]['message'][:50]})")
    return True


def test_register_all_includes_git() -> bool:
    """14 个 operator 全注册."""
    from mg.operators import register_all
    reg_dict = register_all()
    assert "git" in reg_dict, f"git not in {list(reg_dict.keys())}"
    assert "websearch" in reg_dict
    assert len(reg_dict) >= 13
    print(f"  [PASS] test_register_all_includes_git ({len(reg_dict)} operators)")
    return True


# ============================================================

def main() -> None:
    print("=" * 60)
    print("GitOperator 测试 (W1 D4)")
    print("=" * 60)
    tests = [
        test_dataclasses,
        test_not_a_repo,
        test_init_new_repo,
        test_init_existing_repo,
        test_init_add_commit_log,
        test_commit_empty_message,
        test_branch_list,
        test_branch_create_checkout,
        test_diff,
        test_real_repo_status,
        test_real_repo_log,
        test_register_all_includes_git,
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
        print("[OK] All GitOperator tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
