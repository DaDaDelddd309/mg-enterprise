"""W22 trend 测试."""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_run_record_to_dict() -> bool:
    """RunRecord.to_dict."""
    from mg.trend import RunRecord
    r = RunRecord(project="a", score=95, passed=True, timestamp_ms=1000, stages={"aegis": 100})
    d = r.to_dict()
    assert d["project"] == "a"
    assert d["score"] == 95
    assert d["stages"] == {"aegis": 100}
    print("  [PASS] test_run_record_to_dict")
    return True


def test_anomaly_to_dict() -> bool:
    """Anomaly.to_dict."""
    from mg.trend import Anomaly
    a = Anomaly(project="a", timestamp_ms=1000, old_score=90, new_score=70, drop=0.22, severity="critical")
    d = a.to_dict()
    assert d["project"] == "a"
    assert d["drop"] == 0.22
    assert d["severity"] == "critical"
    print("  [PASS] test_anomaly_to_dict")
    return True


def test_db_init() -> bool:
    """DB 自动 init."""
    from mg.trend import HistoryDB
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "h.db"
        db = HistoryDB(p)
        # 再 init 一次 (idempotent)
        HistoryDB(p)
    print("  [PASS] test_db_init")
    return True


def test_db_record_and_query() -> bool:
    """record + query."""
    from mg.trend import HistoryDB, RunRecord
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "h.db"
        db = HistoryDB(p)
        ts = int(time.time() * 1000)
        for i in range(5):
            rid = db.record(RunRecord(project="a", score=80 + i, passed=True, timestamp_ms=ts + i * 1000))
            assert rid > 0
        rs = db.query("a")
        assert len(rs) == 5
        assert rs[0].score == 80
        assert rs[-1].score == 84
    print("  [PASS] test_db_record_and_query")
    return True


def test_db_query_no_match() -> bool:
    """query 无 match."""
    from mg.trend import HistoryDB
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "h.db"
        db = HistoryDB(p)
        rs = db.query("nope")
        assert rs == []
    print("  [PASS] test_db_query_no_match")
    return True


def test_db_latest() -> bool:
    """latest 最新记录."""
    from mg.trend import HistoryDB, RunRecord
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "h.db"
        db = HistoryDB(p)
        ts = int(time.time() * 1000)
        db.record(RunRecord("a", 70, False, ts))
        db.record(RunRecord("a", 95, True, ts + 1000))
        r = db.latest("a")
        assert r is not None
        assert r.score == 95
        assert r.passed is True
        assert db.latest("nope") is None
    print("  [PASS] test_db_latest")
    return True


def test_db_prune() -> bool:
    """prune 清理 > 90 天."""
    from mg.trend import HistoryDB, RunRecord
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "h.db"
        db = HistoryDB(p)
        old_ts = int(time.time() * 1000) - 100 * 86400 * 1000
        db.record(RunRecord("a", 80, True, old_ts))
        now_ts = int(time.time() * 1000)
        db.record(RunRecord("a", 90, True, now_ts))
        n = db.prune(days=90)
        assert n >= 1
        assert db.count() == 1
    print("  [PASS] test_db_prune")
    return True


def test_db_count() -> bool:
    """count 按 project."""
    from mg.trend import HistoryDB, RunRecord
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "h.db"
        db = HistoryDB(p)
        ts = int(time.time() * 1000)
        for _ in range(3):
            db.record(RunRecord("a", 90, True, ts))
        for _ in range(2):
            db.record(RunRecord("b", 80, True, ts))
        assert db.count() == 5
        assert db.count("a") == 3
        assert db.count("b") == 2
    print("  [PASS] test_db_count")
    return True


def test_detect_anomaly_drop_warning() -> bool:
    """drop 12% -> warning."""
    from mg.trend import detect_anomaly, RunRecord
    rs = [
        RunRecord("a", 100, True, 1000),
        RunRecord("a", 88, True, 2000),  # drop 12%
    ]
    ans = detect_anomaly(rs)
    assert len(ans) == 1
    assert ans[0].severity == "warning"
    assert ans[0].old_score == 100
    assert ans[0].new_score == 88
    print("  [PASS] test_detect_anomaly_drop_warning")
    return True


def test_detect_anomaly_drop_critical() -> bool:
    """drop 25% -> critical."""
    from mg.trend import detect_anomaly, RunRecord
    rs = [
        RunRecord("a", 100, True, 1000),
        RunRecord("a", 75, False, 2000),  # drop 25%
    ]
    ans = detect_anomaly(rs)
    assert len(ans) == 1
    assert ans[0].severity == "critical"
    print("  [PASS] test_detect_anomaly_drop_critical")
    return True


def test_detect_anomaly_no_drop() -> bool:
    """稳定无 drop."""
    from mg.trend import detect_anomaly, RunRecord
    rs = [
        RunRecord("a", 90, True, 1000),
        RunRecord("a", 91, True, 2000),
    ]
    assert detect_anomaly(rs) == []
    print("  [PASS] test_detect_anomaly_no_drop")
    return True


def test_detect_anomaly_empty() -> bool:
    """空 / 单条."""
    from mg.trend import detect_anomaly, RunRecord
    assert detect_anomaly([]) == []
    rs = [RunRecord("a", 90, True, 1000)]
    assert detect_anomaly(rs) == []
    print("  [PASS] test_detect_anomaly_empty")
    return True


def test_detect_anomaly_multi_project() -> bool:
    """多项目独立检测."""
    from mg.trend import detect_anomaly, RunRecord
    rs = [
        RunRecord("a", 100, True, 1000),
        RunRecord("a", 70, False, 2000),  # drop
        RunRecord("b", 90, True, 1500),
        RunRecord("b", 91, True, 2500),  # 稳定
    ]
    ans = detect_anomaly(rs)
    assert len(ans) == 1
    assert ans[0].project == "a"
    print("  [PASS] test_detect_anomaly_multi_project")
    return True


def test_render_svg_empty() -> bool:
    """空数据 SVG."""
    from mg.trend import render_trend_svg
    s = render_trend_svg([])
    assert "no data" in s
    assert "<svg" in s
    print("  [PASS] test_render_svg_empty")
    return True


def test_render_svg_one_line() -> bool:
    """单条记录."""
    from mg.trend import render_trend_svg, RunRecord
    rs = [RunRecord("a", 90, True, 1000)]
    s = render_trend_svg(rs)
    assert "<polyline" in s
    assert "a" in s  # legend
    print("  [PASS] test_render_svg_one_line")
    return True


def test_render_svg_multi() -> bool:
    """多项目多条."""
    from mg.trend import render_trend_svg, RunRecord
    rs = [
        RunRecord("a", 90, True, 1000),
        RunRecord("a", 95, True, 2000),
        RunRecord("b", 80, True, 1500),
        RunRecord("b", 85, True, 2500),
    ]
    s = render_trend_svg(rs)
    assert s.count("<polyline") >= 2
    assert s.count("circle") >= 4
    print("  [PASS] test_render_svg_multi")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W22 Trend Tests")
    print("=" * 60)
    tests = [
        test_run_record_to_dict,
        test_anomaly_to_dict,
        test_db_init,
        test_db_record_and_query,
        test_db_query_no_match,
        test_db_latest,
        test_db_prune,
        test_db_count,
        test_detect_anomaly_drop_warning,
        test_detect_anomaly_drop_critical,
        test_detect_anomaly_no_drop,
        test_detect_anomaly_empty,
        test_detect_anomaly_multi_project,
        test_render_svg_empty,
        test_render_svg_one_line,
        test_render_svg_multi,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
            else:
                failed += 1
                print(f"  [FAIL] {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"  [ERROR] {t.__name__}: {e}")
    print()
    if failed == 0:
        print(f"Total: {passed} tests")
        print("[OK] All Trend tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
