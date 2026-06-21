"""UX Polish 测试 (W3 D4)."""
from __future__ import annotations

import datetime
import os
import sys
from io import StringIO

sys.path.insert(0, r"D:\MG_MGX")

from mg.ux import (
    ProgressBar,
    Spinner,
    StatusLine,
    StepIndicator,
    box,
    confirm,
    diff_highlight,
    p_done,
    p_error,
    p_info,
    p_step,
    p_success,
    p_warn,
    prompt,
    spinner,
    time_ago,
    tree_view,
)


# ============================================================
# Spinner / ProgressBar
# ============================================================


def test_spinner_disabled() -> bool:
    """Spinner 非 tty 直接打印."""
    s = Spinner("test", enabled=False)
    s.start()  # 应直接 print
    s.stop()  # 不报错
    print("  [PASS] test_spinner_disabled (no tty)")
    return True


def test_spinner_context() -> bool:
    """with spinner() 上下文."""
    with spinner("Loading...") as s:
        import time as _time
        _time.sleep(0.05)
    print("  [PASS] test_spinner_context (with)")
    return True


def test_progress_bar() -> bool:
    """ProgressBar."""
    pb = ProgressBar(total=100, desc="Downloading", enabled=False)
    pb.update(50)
    pb.update(50)
    pb.finish()
    print("  [PASS] test_progress_bar (50+50=100)")
    return True


# ============================================================
# Pretty print
# ============================================================


def test_p_functions() -> bool:
    """5 个 print 函数."""
    # capture stdout
    old = sys.stdout
    captured = StringIO()
    sys.stdout = captured
    p_success("test ok")
    p_error("test err")
    p_warn("test warn")
    p_info("test info")
    p_step(1, 5, "test step")
    p_done("test done")
    sys.stdout = old
    out = captured.getvalue()
    assert "[OK]" in out
    assert "[FAIL]" in out
    assert "[WARN]" in out
    assert "[INFO]" in out
    assert "[1/5]" in out
    assert "[DONE]" in out
    print("  [PASS] test_p_functions (6 functions)")
    return True


# ============================================================
# Tree / Box
# ============================================================


def test_tree_view() -> bool:
    """树状显示."""
    items = [
        {"name": "root", "children": [
            {"name": "child1", "children": [
                {"name": "leaf1"},
            ]},
            {"name": "child2"},
        ]},
        {"name": "root2"},
    ]
    out = tree_view(items)
    assert "root" in out
    assert "child1" in out
    assert "leaf1" in out
    assert "├──" in out or "└──" in out
    print("  [PASS] test_tree_view (4 nodes)")
    return True


def test_box() -> bool:
    """Box / Panel."""
    out = box("TITLE", "Hello\nWorld", width=20, color="cyan")
    assert "TITLE" in out
    assert "Hello" in out
    assert "+" in out  # 边框
    lines = out.split("\n")
    assert len(lines) == 6  # top + title + sep + 2 content + bottom
    print("  [PASS] test_box (5-line box)")
    return True


# ============================================================
# Time / Diff
# ============================================================


def test_time_ago() -> bool:
    """Time ago."""
    now = datetime.datetime.now()
    assert "秒" in time_ago(now) or "刚刚" in time_ago(now)
    # 5 分钟前
    past = now - datetime.timedelta(minutes=5)
    assert "5 分钟前" in time_ago(past)
    # 2 小时前
    past = now - datetime.timedelta(hours=2)
    assert "2 小时前" in time_ago(past)
    # 3 天前
    past = now - datetime.timedelta(days=3)
    assert "3 天前" in time_ago(past)
    print("  [PASS] test_time_ago (3 cases)")
    return True


def test_diff_highlight() -> bool:
    """Diff 高亮."""
    diff = """diff --git a/x.py b/x.py
index abc..def 100644
--- a/x.py
+++ b/x.py
@@ -1,3 +1,3 @@
 line1
-line2
+LINE2 changed
 line3
"""
    out = diff_highlight(diff, max_lines=20)
    # 应有 ANSI 颜色 (因 NO_COLOR 可能 disable, 检查 content)
    assert "line2" in out
    assert "LINE2 changed" in out
    print("  [PASS] test_diff_highlight")
    return True


# ============================================================
# Confirm / Prompt
# ============================================================


def test_confirm_default_yes() -> bool:
    """confirm default=True (Enter=Yes)."""
    old = sys.stdin
    sys.stdin = StringIO("\n")  # 空输入 -> default
    result = confirm("Continue?", default=True)
    sys.stdin = old
    assert result is True
    print("  [PASS] test_confirm_default_yes")
    return True


def test_confirm_yes_explicit() -> bool:
    """confirm 'y'."""
    old = sys.stdin
    sys.stdin = StringIO("y\n")
    result = confirm("Continue?", default=False)
    sys.stdin = old
    assert result is True
    print("  [PASS] test_confirm_yes_explicit")
    return True


def test_confirm_chinese() -> bool:
    """confirm '是' (中文)."""
    old = sys.stdin
    sys.stdin = StringIO("是\n")
    result = confirm("继续?")
    sys.stdin = old
    assert result is True
    print("  [PASS] test_confirm_chinese (是)")
    return True


def test_confirm_no() -> bool:
    """confirm 'n'."""
    old = sys.stdin
    sys.stdin = StringIO("n\n")
    result = confirm("Continue?", default=True)
    sys.stdin = old
    assert result is False
    print("  [PASS] test_confirm_no")
    return True


def test_prompt_default() -> bool:
    """prompt default."""
    old_stdin = sys.stdin
    old_stdout = sys.stdout
    sys.stdin = StringIO("\n")  # Enter
    sys.stdout = StringIO()
    result = prompt("Name", default="anonymous")
    sys.stdin = old_stdin
    sys.stdout = old_stdout
    assert result == "anonymous"
    print("  [PASS] test_prompt_default")
    return True


def test_prompt_user_input() -> bool:
    """prompt 用户输入."""
    old_stdin = sys.stdin
    old_stdout = sys.stdout
    sys.stdin = StringIO("hezong\n")
    sys.stdout = StringIO()
    result = prompt("Name", default="anonymous")
    sys.stdin = old_stdin
    sys.stdout = old_stdout
    assert result == "hezong"
    print("  [PASS] test_prompt_user_input")
    return True


# ============================================================
# Step indicator
# ============================================================


def test_step_indicator() -> bool:
    """Step indicator."""
    old = sys.stdout
    captured = StringIO()
    sys.stdout = captured
    si = StepIndicator(total=3, title="Deploy")
    si.next("Build")
    si.next("Test")
    si.next("Push")
    si.finish()
    sys.stdout = old
    out = captured.getvalue()
    assert "[1/3]" in out
    assert "[2/3]" in out
    assert "[3/3]" in out
    assert "Build" in out
    assert "Push" in out
    print("  [PASS] test_step_indicator (3 steps)")
    return True


# ============================================================
# StatusLine
# ============================================================


def test_status_line() -> bool:
    """Status line."""
    old = sys.stdout
    captured = StringIO()
    sys.stdout = captured
    s = StatusLine("Starting...")
    s.update("Running 50%")
    s.finish("Done!")
    sys.stdout = old
    out = captured.getvalue()
    assert "Running 50%" in out
    assert "Done!" in out
    print("  [PASS] test_status_line")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("UX Polish 测试 (W3 D4)")
    print("=" * 60)
    tests = [
        test_spinner_disabled,
        test_spinner_context,
        test_progress_bar,
        test_p_functions,
        test_tree_view,
        test_box,
        test_time_ago,
        test_diff_highlight,
        test_confirm_default_yes,
        test_confirm_yes_explicit,
        test_confirm_chinese,
        test_confirm_no,
        test_prompt_default,
        test_prompt_user_input,
        test_step_indicator,
        test_status_line,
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
        print("[OK] All UX tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
