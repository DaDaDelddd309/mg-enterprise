"""自动修复测试 (W15)."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))

from mg.autofix import (
    LGTMBot, LGTMDecision, Patch, PatchApplier, PatchGenerator, PatchSet, PatchStatus,
    autofix, generate_patches,
)


# ============== Patch ==============

def test_patch_to_dict() -> bool:
    """Patch 序列化."""
    p = Patch(
        id="p001", file="x.py", line=10,
        finding_id="B110", description="fix",
        before="pass", after="log",
    )
    d = p.to_dict()
    assert d["id"] == "p001"
    assert d["finding_id"] == "B110"
    assert d["status"] == "pending"
    print("  [PASS] test_patch_to_dict")
    return True


def test_patch_to_diff() -> bool:
    """Patch -> unified diff."""
    p = Patch(
        id="p001", file="x.py", line=10,
        finding_id="B324", description="md5->sha256",
        before="h = hashlib.md5()",
        after="h = hashlib.sha256()",
    )
    diff = p.to_diff()
    assert "--- a/x.py" in diff
    assert "+++ b/x.py" in diff
    assert "-h = hashlib.md5()" in diff
    assert "+h = hashlib.sha256()" in diff
    print("  [PASS] test_patch_to_diff")
    return True


def test_patch_pr_message() -> bool:
    """PR 消息."""
    p = Patch(id="p001", file="x.py", line=1, finding_id="B110",
              description="fix pass", before="", after="")
    # to_dict 自动补 pr_message
    assert "B110" in p.to_dict()["pr_message"]
    print("  [PASS] test_patch_pr_message")
    return True


# ============== PatchSet ==============

def test_patchset_stats() -> bool:
    """PatchSet 统计."""
    ps = PatchSet(patches=[
        Patch("1", "x.py", 1, "B110", "d", before="", after="", status=PatchStatus.APPLIED),
        Patch("2", "x.py", 2, "B324", "d", before="", after="", status=PatchStatus.FAILED),
        Patch("3", "x.py", 3, "B608", "d", before="", after="", status=PatchStatus.NEEDS_REVIEW),
        Patch("4", "x.py", 4, "B324", "d", before="", after="", status=PatchStatus.PENDING),
    ])
    assert ps.applied_count == 1
    assert ps.failed_count == 1
    assert ps.needs_review_count == 1
    print(f"  [PASS] test_patchset_stats (applied={ps.applied_count})")
    return True


def test_patchset_auto_applyable() -> bool:
    """可自动应用列表."""
    ps = PatchSet(patches=[
        Patch("1", "x.py", 1, "B110", "d", before="", after=""),
        Patch("2", "x.py", 2, "B608", "d", before="", after=""),
        Patch("3", "x.py", 3, "B324", "d", before="", after=""),
    ])
    auto = ps.auto_applyable
    # B110 + B324 应该可自动
    fids = {p.finding_id for p in auto}
    assert "B110" in fids
    assert "B324" in fids
    assert "B608" not in fids  # 需要手改
    print(f"  [PASS] test_patchset_auto_applyable ({len(auto)} auto)")
    return True


# ============== Generator ==============

def test_generator_b110() -> bool:
    """B110: except pass -> log."""
    src = "try:\n    x = 1\nexcept Exception:\n    pass\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B110", path, 4)
        assert p is not None
        assert "get_logger" in p.after or "log" in p.after.lower()
    finally:
        os.unlink(path)
    print("  [PASS] test_generator_b110 (except pass)")
    return True


def test_generator_b324() -> bool:
    """B324: md5 -> sha256."""
    src = "import hashlib\nh = hashlib.md5()\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B324", path, 2)
        assert p is not None
        assert "sha256" in p.after
        assert "md5" not in p.after
    finally:
        os.unlink(path)
    print("  [PASS] test_generator_b324 (md5->sha256)")
    return True


def test_generator_b506() -> bool:
    """B506: yaml.load -> safe_load."""
    src = "import yaml\nd = yaml.load(f)\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B506", path, 2)
        assert p is not None
        assert "safe_load" in p.after
    finally:
        os.unlink(path)
    print("  [PASS] test_generator_b506 (yaml.safe_load)")
    return True


def test_generator_b301() -> bool:
    """B301: pickle.loads -> json.loads."""
    src = "import pickle\nx = pickle.loads(data)\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B301", path, 2)
        assert p is not None
        assert "json.loads" in p.after
    finally:
        os.unlink(path)
    print("  [PASS] test_generator_b301 (pickle->json)")
    return True


def test_generator_b105() -> bool:
    """B105: 硬编码 -> os.environ."""
    src = "import os\npassword = 'secret123'\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B105", path, 2)
        assert p is not None
        assert "os.environ" in p.after
    finally:
        os.unlink(path)
    print("  [PASS] test_generator_b105 (os.environ)")
    return True


def test_generator_b105_no_os() -> bool:
    """B105: 没 import os -> 自动加."""
    src = "password = 'secret123'\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B105", path, 1)
        assert p is not None
        assert "import os" in p.after
        assert "os.environ" in p.after
    finally:
        os.unlink(path)
    print("  [PASS] test_generator_b105_no_os (auto import)")
    return True


def test_generator_unknown() -> bool:
    """未知 finding ID -> None."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write("x = 1\n")
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B999_unknown", path, 1)
        assert p is None
    finally:
        os.unlink(path)
    print("  [PASS] test_generator_unknown (None)")
    return True


def test_generator_no_file() -> bool:
    """文件不存在."""
    g = PatchGenerator()
    p = g.generate_for_finding("B110", "/nonexistent.py", 1)
    assert p is None
    print("  [PASS] test_generator_no_file")
    return True


# ============== Applier ==============

def test_applier_success() -> bool:
    """成功应用."""
    src = "try:\n    x = 1\nexcept Exception:\n    pass\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B110", path, 4)
        assert p is not None
        a = PatchApplier()
        ok = a.apply(p)
        assert ok
        assert p.status == PatchStatus.APPLIED
        # 验证文件改了
        new_src = Path(path).read_text(encoding="utf-8")
        assert "pass" not in new_src.split("\nexcept")[1] if "except" in new_src else True
    finally:
        os.unlink(path)
    print("  [PASS] test_applier_success")
    return True


def test_applier_mismatch() -> bool:
    """行内容不匹配 -> needs_review."""
    src = "try:\n    x = 1\nexcept Exception:\n    pass\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        g = PatchGenerator()
        p = g.generate_for_finding("B110", path, 4)
        assert p is not None
        # 改文件让 line 4 不匹配
        Path(path).write_text("x = 99\ny = 100\nz = 101\nw = 102\n", encoding="utf-8")
        a = PatchApplier()
        ok = a.apply(p)
        assert not ok
        assert p.status == PatchStatus.NEEDS_REVIEW
    finally:
        os.unlink(path)
    print("  [PASS] test_applier_mismatch")
    return True


def test_applier_set_skips_review() -> bool:
    """apply_set 跳过 B608 (需要手改)."""
    src = "import yaml\nd = yaml.load(f)\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        ps = PatchSet(patches=[
            Patch("1", path, 2, "B608", "sql", before="d = yaml.load(f)", after="d = yaml.safe_load(f)"),
            Patch("2", path, 2, "B506", "yaml", before="d = yaml.load(f)", after="d = yaml.safe_load(f)"),
        ])
        a = PatchApplier()
        a.apply_set(ps)
        # B608 -> needs_review, B506 -> applied
        assert ps.patches[0].status == PatchStatus.NEEDS_REVIEW
        assert ps.patches[1].status == PatchStatus.APPLIED
    finally:
        os.unlink(path)
    print("  [PASS] test_applier_set_skips_review")
    return True


# ============== LGTM Bot ==============

def test_lgtm_approve() -> bool:
    """0 critical + 0 high + 95 -> APPROVE."""
    bot = LGTMBot(critical_count=0, high_count=0, score=95)
    assert bot.decide() == LGTMDecision.APPROVE
    msg = bot.message(LGTMDecision.APPROVE, applied=3)
    assert "LGTM" in msg
    print(f"  [PASS] test_lgtm_approve")
    return True


def test_lgtm_request_changes() -> bool:
    """有 critical -> REQUEST_CHANGES."""
    bot = LGTMBot(critical_count=1, high_count=0, score=90)
    assert bot.decide() == LGTMDecision.REQUEST_CHANGES
    print("  [PASS] test_lgtm_request_changes")
    return True


def test_lgtm_many_high() -> bool:
    """3+ high -> REQUEST_CHANGES."""
    bot = LGTMBot(critical_count=0, high_count=3, score=85)
    assert bot.decide() == LGTMDecision.REQUEST_CHANGES
    print("  [PASS] test_lgtm_many_high (3+ high)")
    return True


def test_lgtm_comment() -> bool:
    """< 80 + 仅 medium -> COMMENT."""
    bot = LGTMBot(critical_count=0, high_count=0, score=70)
    assert bot.decide() == LGTMDecision.COMMENT
    print("  [PASS] test_lgtm_comment (70 < 80)")
    return True


# ============== Top API ==============

def test_generate_patches_top() -> bool:
    """generate_patches 顶层."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write("try:\n    x = 1\nexcept Exception:\n    pass\n")
        path = f.name
    try:
        findings = [
            {"file": path, "line": 4, "title": "B110: swallow", "test_id": "B110"},
            {"file": path, "line": 1, "title": "B999 unknown"},
        ]
        ps = generate_patches(findings)
        # 1 patch (B110), 1 跳过 (B999)
        assert len(ps.patches) == 1
        assert ps.patches[0].finding_id == "B110"
    finally:
        os.unlink(path)
    print(f"  [PASS] test_generate_patches_top (1 patch)")
    return True


def test_autofix_with_apply() -> bool:
    """autofix 自动应用."""
    src = "import hashlib\nh = hashlib.md5()\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        findings = [
            {"file": path, "line": 2, "test_id": "B324"},
        ]
        ps = autofix(findings, auto_apply=True)
        assert ps.applied_count == 1
        new_src = Path(path).read_text(encoding="utf-8")
        assert "sha256" in new_src
    finally:
        os.unlink(path)
    print(f"  [PASS] test_autofix_with_apply (md5->sha256 applied)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("自动修复测试 (W15)")
    print("=" * 60)
    tests = [
        test_patch_to_dict,
        test_patch_to_diff,
        test_patch_pr_message,
        test_patchset_stats,
        test_patchset_auto_applyable,
        test_generator_b110,
        test_generator_b324,
        test_generator_b506,
        test_generator_b301,
        test_generator_b105,
        test_generator_b105_no_os,
        test_generator_unknown,
        test_generator_no_file,
        test_applier_success,
        test_applier_mismatch,
        test_applier_set_skips_review,
        test_lgtm_approve,
        test_lgtm_request_changes,
        test_lgtm_many_high,
        test_lgtm_comment,
        test_generate_patches_top,
        test_autofix_with_apply,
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
        print("[OK] All Autofix tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
