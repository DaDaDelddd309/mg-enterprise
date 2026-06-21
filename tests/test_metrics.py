"""Metrics + Reporting 测试 (W3 D6)."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.metrics import (
    MetricsStore,
    ReportGenerator,
    get_metrics,
    get_report,
)
from mg.feedback import FeedbackStore, Feedback, FeedbackType


def _make() -> tuple[MetricsStore, FeedbackStore, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="metrics_test_"))
    m = MetricsStore(db_path=tmp / "m.sqlite")
    f = FeedbackStore(db_path=tmp / "f.sqlite")
    return m, f, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


# ============================================================
# MetricsStore
# ============================================================


def test_record_operator() -> bool:
    """记录 operator 调用."""
    m, f, tmp = _make()
    try:
        m.record_operator("shell", success=True, duration_ms=100.0)
        m.record_operator("file", success=False, duration_ms=200.0, error_code="FILE_NOT_FOUND")
        data = m.query()
        assert len(data["operator_calls"]) == 2
        assert data["operator_calls"][0]["operator"] == "shell"
        assert data["operator_calls"][1]["operator"] == "file"
        assert data["operator_calls"][1]["success"] is False
    finally:
        _clean(tmp)
    print("  [PASS] test_record_operator (2 calls)")
    return True


def test_record_workflow() -> bool:
    """记录 workflow."""
    m, f, tmp = _make()
    try:
        m.record_workflow("deploy", success=True, duration_ms=5000, step_count=5)
        m.record_workflow("backup", success=False, duration_ms=2000, step_count=3, failed_step=2)
        data = m.query()
        assert len(data["workflow_runs"]) == 2
        assert data["workflow_runs"][0]["step_count"] == 5
        assert data["workflow_runs"][1]["failed_step"] == 2
    finally:
        _clean(tmp)
    print("  [PASS] test_record_workflow (2 runs)")
    return True


def test_record_error() -> bool:
    """记录 error."""
    m, f, tmp = _make()
    try:
        m.record_error("TIMEOUT", operator="shell", message="timeout after 30s")
        data = m.query()
        assert len(data["errors"]) == 1
        assert data["errors"][0]["error_code"] == "TIMEOUT"
    finally:
        _clean(tmp)
    print("  [PASS] test_record_error")
    return True


def test_session_lifecycle() -> bool:
    """Session 生命周期."""
    m, f, tmp = _make()
    try:
        sid = m.record_session_start()
        assert sid > 0
        import time
        time.sleep(0.05)
        m.record_session_end(sid, command_count=5)
        # 查 (不通过 query API)
        import sqlite3
        with sqlite3.connect(str(m.db_path)) as conn:
            row = conn.execute("SELECT started_at, ended_at, duration_sec, command_count FROM sessions WHERE id = ?", (sid,)).fetchone()
        assert row[1] is not None
        assert row[2] >= 0.05
        assert row[3] == 5
    finally:
        _clean(tmp)
    print("  [PASS] test_session_lifecycle")
    return True


def test_query_filter() -> bool:
    """查询过滤 (operator)."""
    m, f, tmp = _make()
    try:
        m.record_operator("shell", True, 100.0)
        m.record_operator("file", True, 200.0)
        m.record_operator("shell", False, 300.0)
        data = m.query(operator="shell")
        assert len(data["operator_calls"]) == 2
        assert all(c["operator"] == "shell" for c in data["operator_calls"])
    finally:
        _clean(tmp)
    print("  [PASS] test_query_filter (operator=shell)")
    return True


# ============================================================
# ReportGenerator
# ============================================================


def test_report_summary_basic() -> bool:
    """基础 summary."""
    m, f, tmp = _make()
    try:
        for i in range(10):
            m.record_operator("shell", success=i < 8, duration_ms=100 + i * 10)
        m.record_operator("file", success=True, duration_ms=200)
        m.record_workflow("deploy", True, 5000, step_count=3)
        m.record_error("TIMEOUT", "shell", "test")
        for i in range(5):
            f.save(Feedback(operator="shell", fb_type=FeedbackType.THUMBS_UP, rating=5 if i < 3 else 3))
        f.save(Feedback(operator="shell", fb_type=FeedbackType.THUMBS_DOWN, rating=1))
        rg = ReportGenerator(metrics=m, feedback=f)
        out = rg.summary()
        assert "MG-MGX" in out
        assert "[Operators]" in out
        assert "shell" in out
        assert "file" in out
        assert "[Workflows]" in out
    finally:
        _clean(tmp)
    print("  [PASS] test_report_summary_basic")
    return True


def test_report_with_low_success_rate() -> bool:
    """低成功率应触发建议."""
    m, f, tmp = _make()
    try:
        # 10 次中只 1 次成功 -> 10%
        for i in range(10):
            m.record_operator("shell", success=(i == 0), duration_ms=100.0)
        rg = ReportGenerator(metrics=m, feedback=f)
        out = rg.summary()
        assert "成功率偏低" in out or "改进建议" in out
    finally:
        _clean(tmp)
    print("  [PASS] test_report_with_low_success_rate (suggestion shown)")
    return True


def test_report_export_json() -> bool:
    """导出 JSON."""
    m, f, tmp = _make()
    try:
        m.record_operator("shell", True, 100.0)
        f.save(Feedback(operator="shell", rating=5, fb_type=FeedbackType.RATING))
        rg = ReportGenerator(metrics=m, feedback=f)
        json_str = rg.export_json()
        data = json.loads(json_str)
        assert "operator_calls" in data
        assert "feedback" in data
    finally:
        _clean(tmp)
    print("  [PASS] test_report_export_json")
    return True


def test_report_export_csv() -> bool:
    """导出 CSV."""
    m, f, tmp = _make()
    try:
        m.record_operator("shell", True, 100.0)
        m.record_operator("file", False, 200.0)
        rg = ReportGenerator(metrics=m, feedback=f)
        csv_str = rg.export_csv()
        assert "operator,success,duration_ms,timestamp" in csv_str
        assert "shell" in csv_str
        assert "file" in csv_str
    finally:
        _clean(tmp)
    print("  [PASS] test_report_export_csv")
    return True


def test_report_with_no_data() -> bool:
    """无数据时也生成."""
    m, f, tmp = _make()
    try:
        rg = ReportGenerator(metrics=m, feedback=f)
        out = rg.summary()
        assert "MG-MGX" in out
    finally:
        _clean(tmp)
    print("  [PASS] test_report_with_no_data")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Metrics + Reporting 测试 (W3 D6)")
    print("=" * 60)
    tests = [
        test_record_operator,
        test_record_workflow,
        test_record_error,
        test_session_lifecycle,
        test_query_filter,
        test_report_summary_basic,
        test_report_with_low_success_rate,
        test_report_export_json,
        test_report_export_csv,
        test_report_with_no_data,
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
        print("[OK] All Metrics tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
