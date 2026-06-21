"""Feedback System 测试 (W3 D0)."""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.feedback import (
    AskPolicy,
    Feedback,
    FeedbackStore,
    FeedbackType,
    LearningEngine,
    Style,
    detect_color_support,
    done,
    error,
    format_table,
    get_store,
    humanize_duration,
    humanize_size,
    info,
    progress_bar,
    record,
    should_ask,
    step,
    success,
    warn,
)


def _make_store() -> tuple[FeedbackStore, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="fb_test_"))
    store = FeedbackStore(db_path=tmp / "fb.sqlite")
    return store, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


def test_humanize_duration() -> bool:
    """人类可读时长."""
    assert humanize_duration(500) == "500ms"
    assert humanize_duration(1500) == "1.5s"
    assert humanize_duration(65000) == "1.1min"
    assert humanize_duration(3700000) == "1.0h"
    print("  [PASS] test_humanize_duration (4 cases)")
    return True


def test_humanize_size() -> bool:
    """人类可读大小."""
    assert humanize_size(100).endswith("B")
    assert humanize_size(1500).endswith("KB")
    assert humanize_size(1500000).endswith("MB")
    assert humanize_size(1500000000).endswith("GB")
    print("  [PASS] test_humanize_size (4 cases)")
    return True


def test_format_table() -> bool:
    """表格格式化."""
    rows = [
        {"name": "shell", "count": 100, "ok": True},
        {"name": "file", "count": 50, "ok": False},
        {"name": "git", "count": 5, "ok": True},
    ]
    out = format_table(rows)
    assert "name" in out
    assert "shell" in out
    assert "100" in out
    lines = out.split("\n")
    assert len(lines) == 5  # header + separator + 3 rows
    print("  [PASS] test_format_table (3 rows, 5 lines)")
    return True


def test_progress_bar() -> bool:
    """进度条."""
    bar1 = progress_bar(0, 100)
    assert "0%" in bar1
    bar2 = progress_bar(50, 100)
    assert "50%" in bar2
    bar3 = progress_bar(100, 100)
    assert "100%" in bar3
    bar4 = progress_bar(0, 0)  # total=0
    assert "?" in bar4
    print("  [PASS] test_progress_bar (0/50/100/0)")
    return True


def test_style_detection() -> bool:
    """颜色检测."""
    # detect_color_support 返回 bool
    result = detect_color_support()
    assert isinstance(result, bool)
    # 改 disable, 颜色应清空
    orig_red = Style.RED
    Style.disable()
    assert Style.RED == ""
    # 恢复
    Style.RED = orig_red
    print("  [PASS] test_style_detection (disable works)")
    return True


def test_print_functions() -> bool:
    """打印函数 (不抛错)."""
    info("This is info")
    success("This is success")
    warn("This is warn")
    error("This is error")
    step("This is step")
    done("This is done")
    print("  [PASS] test_print_functions (6 functions, no exception)")
    return True


def test_should_ask_too_fast() -> bool:
    """太短操作不问."""
    ok, reason = should_ask(duration_ms=1000)  # < 5000 默认
    assert ok is False
    assert "too fast" in reason
    print("  [PASS] test_should_ask_too_fast (1s < 5s)")
    return True


def test_should_ask_long_ok() -> bool:
    """长操作可以问."""
    ok, reason = should_ask(duration_ms=10000)  # > 5000
    assert ok is True
    print(f"  [PASS] test_should_ask_long_ok ({reason})")
    return True


def test_should_ask_rate_limit() -> bool:
    """频率限制 (5/h)."""
    from mg.feedback import _ask_history, record_ask
    _ask_history.clear()
    for _ in range(5):
        record_ask()
    ok, reason = should_ask(duration_ms=10000)
    assert ok is False
    assert "max" in reason
    _ask_history.clear()
    print(f"  [PASS] test_should_ask_rate_limit (5/h limit)")
    return True


def test_feedback_save_load() -> bool:
    """保存 + 查询."""
    store, tmp = _make_store()
    try:
        fb = Feedback(
            operator="shell", task_id="t1", workflow="deploy",
            fb_type=FeedbackType.THUMBS_UP, rating=5,
            comment="great!", success=True, duration_ms=1234.5,
        )
        store.save(fb)
        assert fb.id
        # 查询
        results = store.query(operator="shell")
        assert len(results) == 1
        assert results[0]["operator"] == "shell"
        assert results[0]["rating"] == 5
        assert results[0]["comment"] == "great!"
    finally:
        _clean(tmp)
    print("  [PASS] test_feedback_save_load")
    return True


def test_feedback_stats() -> bool:
    """统计 (按 operator)."""
    store, tmp = _make_store()
    try:
        # 多次保存
        for i in range(5):
            store.save(Feedback(
                operator="shell", fb_type=FeedbackType.THUMBS_UP,
                rating=5 if i < 3 else 3, duration_ms=1000,
            ))
        for i in range(2):
            store.save(Feedback(
                operator="file", fb_type=FeedbackType.THUMBS_DOWN,
                rating=2, duration_ms=500,
            ))
        stats = store.stats()
        assert "by_operator" in stats
        ops = {op["operator"]: op for op in stats["by_operator"]}
        assert "shell" in ops
        assert ops["shell"]["total"] == 5
        assert ops["shell"]["thumbs_up"] == 5
        assert ops["shell"]["avg_rating"] == 4.2
        assert "file" in ops
        assert ops["file"]["thumbs_down"] == 2
    finally:
        _clean(tmp)
    print("  [PASS] test_feedback_stats (2 operators)")
    return True


def test_learning_engine_priority() -> bool:
    """学习引擎 - priority 建议."""
    store, tmp = _make_store()
    try:
        eng = LearningEngine(store=store)
        # 没数据
        p1 = eng.suggest_priority("unknown_op")
        assert p1 == 50
        # 高 rating
        for _ in range(10):
            store.save(Feedback(operator="good_op", rating=5, fb_type=FeedbackType.RATING))
        p2 = eng.suggest_priority("good_op")
        # 应该是低 priority (优先使用)
        assert p2 < 50, f"good_op should be priority<50, got {p2}"
        # 低 rating
        for _ in range(10):
            store.save(Feedback(operator="bad_op", rating=1, fb_type=FeedbackType.RATING))
        p3 = eng.suggest_priority("bad_op")
        # 应该是高 priority (降权)
        assert p3 > 50, f"bad_op should be priority>50, got {p3}"
    finally:
        _clean(tmp)
    print(f"  [PASS] test_learning_engine_priority (good={p2}, bad={p3})")
    return True


def test_learning_watchlist() -> bool:
    """问题 operator 列表."""
    store, tmp = _make_store()
    try:
        eng = LearningEngine(store=store)
        for _ in range(3):
            store.save(Feedback(operator="problematic", fb_type=FeedbackType.THUMBS_DOWN))
        watch = eng.watchlist(threshold=3)
        assert any(op["operator"] == "problematic" for op in watch)
    finally:
        _clean(tmp)
    print("  [PASS] test_learning_watchlist")
    return True


def test_record_convenience() -> bool:
    """record() 便捷 API."""
    tmp = Path(tempfile.mkdtemp(prefix="fb_record_"))
    try:
        # 用单独 store
        store = FeedbackStore(db_path=tmp / "fb.sqlite")
        from mg.feedback import _default_store
        global _default_store
        orig = _default_store
        # 注入
        import mg.feedback
        mg.feedback._default_store = store
        try:
            fb1 = record("shell", success=True, duration_ms=1000)
            assert fb1.fb_type == FeedbackType.THUMBS_UP
            fb2 = record("file", success=False, duration_ms=2000)
            assert fb2.fb_type == FeedbackType.THUMBS_DOWN
            # 查
            stats = store.stats()
            assert stats["by_operator"]
        finally:
            mg.feedback._default_store = orig
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    print("  [PASS] test_record_convenience")
    return True


def test_get_store_singleton() -> bool:
    """get_store() 单例."""
    s1 = get_store()
    s2 = get_store()
    assert s1 is s2
    print("  [PASS] test_get_store_singleton")
    return True


def test_feedback_persistence() -> bool:
    """持久化."""
    tmp = Path(tempfile.mkdtemp(prefix="fb_persist_"))
    try:
        db = tmp / "fb.sqlite"
        s1 = FeedbackStore(db_path=db)
        s1.save(Feedback(operator="x", rating=5, fb_type=FeedbackType.RATING))
        s2 = FeedbackStore(db_path=db)
        results = s2.query(operator="x")
        assert len(results) == 1
        assert results[0]["rating"] == 5
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    print("  [PASS] test_feedback_persistence")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Feedback/UX System 测试 (W3 D0)")
    print("=" * 60)
    tests = [
        test_humanize_duration,
        test_humanize_size,
        test_format_table,
        test_progress_bar,
        test_style_detection,
        test_print_functions,
        test_should_ask_too_fast,
        test_should_ask_long_ok,
        test_should_ask_rate_limit,
        test_feedback_save_load,
        test_feedback_stats,
        test_learning_engine_priority,
        test_learning_watchlist,
        test_record_convenience,
        test_get_store_singleton,
        test_feedback_persistence,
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
        print("[OK] All Feedback tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
