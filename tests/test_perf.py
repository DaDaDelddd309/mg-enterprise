"""Perf 基准 + 趋势 + CI 集成测试 (W13 D5)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))

from scripts.ci_gate import GateStage
from scripts.perf_bench import (
    PerfMetric,
    PerfReport,
    bench_cli_startup,
    bench_function_time,
    bench_import_time,
    bench_memory,
    run_benchmarks,
)
from scripts.perf_trend import (
    detect_regressions,
    load_history,
    save_snapshot,
    update_trend,
)


# ============== PerfMetric ==============

def test_perf_metric_to_dict() -> bool:
    """PerfMetric 序列化."""
    m = PerfMetric(name="t", value_ms=10.0, threshold_ms=20.0, category="import", passed=True)
    d = m.to_dict()
    assert d["name"] == "t"
    assert d["value_ms"] == 10.0
    assert d["passed"] is True
    print("  [PASS] test_perf_metric_to_dict")
    return True


def test_perf_metric_passed() -> bool:
    """PerfMetric 通过判定."""
    m1 = PerfMetric(name="t", value_ms=10, threshold_ms=20, category="x", passed=True)
    assert m1.passed
    m2 = PerfMetric(name="t", value_ms=30, threshold_ms=20, category="x", passed=False)
    assert not m2.passed
    print("  [PASS] test_perf_metric_passed")
    return True


# ============== Bench ==============

def test_bench_import_time() -> bool:
    """bench_import_time 跑通."""
    metrics = bench_import_time()
    assert len(metrics) >= 5
    for m in metrics:
        assert m.category == "import"
        assert m.value_ms >= 0
    print(f"  [PASS] test_bench_import_time ({len(metrics)} modules)")
    return True


def test_bench_function_time() -> bool:
    """bench_function_time 跑通."""
    metrics = bench_function_time()
    assert len(metrics) >= 3
    for m in metrics:
        assert m.category == "function"
    print(f"  [PASS] test_bench_function_time ({len(metrics)} fns)")
    return True


def test_bench_cli_startup() -> bool:
    """CLI 启动测试."""
    metrics = bench_cli_startup()
    assert len(metrics) >= 1
    assert metrics[0].category == "cli"
    print(f"  [PASS] test_bench_cli_startup (cli={metrics[0].value_ms:.0f}ms)")
    return True


def test_bench_memory() -> bool:
    """内存测试."""
    metrics = bench_memory()
    # 可能 0 个 (没 psutil) 或 1 个
    print(f"  [PASS] test_bench_memory ({len(metrics)} metric(s))")
    return True


def test_run_benchmarks() -> bool:
    """run_benchmarks 完整跑."""
    r = run_benchmarks()
    assert r.passed + r.failed == len(r.metrics)
    assert r.overall_score > 0
    print(f"  [PASS] test_run_benchmarks ({r.passed}/{len(r.metrics)} passed, score={r.overall_score})")
    return True


# ============== PerfReport ==============

def test_perf_report_to_dict() -> bool:
    """PerfReport 序列化."""
    r = PerfReport(
        metrics=[PerfMetric(name="t", value_ms=10, threshold_ms=20, category="x", passed=True)],
        timestamp_ms=12345,
        duration_ms=100,
        python_version="3.12",
        passed=1,
        failed=0,
    )
    d = r.to_dict()
    assert d["timestamp_ms"] == 12345
    assert d["passed"] == 1
    assert d["overall_score"] == 100
    assert len(d["metrics"]) == 1
    print("  [PASS] test_perf_report_to_dict")
    return True


def test_perf_report_overall_score() -> bool:
    """通过率 -> 评分."""
    r = PerfReport(
        metrics=[
            PerfMetric(name="a", value_ms=1, threshold_ms=10, category="x", passed=True),
            PerfMetric(name="b", value_ms=1, threshold_ms=10, category="x", passed=False),
        ],
        passed=1, failed=1,
    )
    assert r.overall_score == 50
    print(f"  [PASS] test_perf_report_overall_score (1/2 -> 50)")
    return True


# ============== Trend ==============

def test_load_history_empty() -> bool:
    """空历史."""
    history = load_history()
    assert isinstance(history, list)
    print(f"  [PASS] test_load_history_empty ({len(history)} snapshots)")
    return True


def test_save_snapshot() -> bool:
    """保存快照."""
    from scripts.perf_bench import run_benchmarks
    r = run_benchmarks()
    p = save_snapshot(r.to_dict())
    assert p.exists()
    assert p.name.startswith("perf_")
    print(f"  [PASS] test_save_snapshot ({p.name})")
    return True


def test_detect_regressions_none() -> bool:
    """无回归."""
    cur = {"metrics": [{"name": "x", "value_ms": 10}]}
    last = [{"metrics": [{"name": "x", "value_ms": 10}]}]
    regs = detect_regressions(cur, last)
    assert regs == []
    print("  [PASS] test_detect_regressions_none (same)")
    return True


def test_detect_regressions_real() -> bool:
    """真实回归."""
    cur = {"metrics": [{"name": "x", "value_ms": 100}]}
    last = [{"metrics": [{"name": "x", "value_ms": 50}]}]
    regs = detect_regressions(cur, last)
    assert len(regs) == 1
    assert regs[0]["pct_slower"] == 100.0  # 慢了 100%
    print(f"  [PASS] test_detect_regressions_real (+{regs[0]['pct_slower']}%)")
    return True


def test_update_trend() -> bool:
    """更新 trend.json."""
    from scripts.perf_bench import run_benchmarks
    r = run_benchmarks()
    update_trend(r.to_dict(), [])
    p = BASE / "outputs" / "qa_r3" / "perf_history" / "trend.json"
    assert p.exists()
    d = json.loads(p.read_text(encoding="utf-8"))
    assert "snapshots" in d
    assert len(d["snapshots"]) >= 1
    print(f"  [PASS] test_update_trend ({len(d['snapshots'])} snapshots)")
    return True


# ============== CI 集成 ==============

def test_ci_gate_5_stages() -> bool:
    """CI 网关 9 stage (W15 加 AUTOFIX, W42 加 cross_scan)."""
    from scripts.ci_gate import GateStage
    stages = list(GateStage)
    assert len(stages) == 9
    assert GateStage.LLM_REVIEW.value == "llm_review"
    assert GateStage.LLM_REVIEW in stages
    assert GateStage.BANDIT.value == "bandit"
    assert GateStage.TRIVY.value == "trivy"
    assert GateStage.AUTOFIX.value == "autofix"
    assert GateStage.CROSS_SCAN.value == "cross_scan"
    print(f"  [PASS] test_ci_gate_5_stages (9 stages)")
    return True


def test_ci_gate_skip_llm() -> bool:
    """CI 网关 skip llm_review + bandit + trivy + autofix."""
    from scripts.ci_gate import run_gate
    r = run_gate(
        skip_llm_review=True, skip_bandit=True, skip_trivy=True, skip_autofix=True,
        skip_tests=True, skip_aegis=True, skip_cross=True, skip_tianji=True,
    )
    assert any(s.stage == "llm_review" and s.details.get("skipped") for s in r.stages)
    print("  [PASS] test_ci_gate_skip_llm")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Perf 基准 + 趋势 + CI 测试 (W13 D5)")
    print("=" * 60)
    tests = [
        test_perf_metric_to_dict,
        test_perf_metric_passed,
        test_bench_import_time,
        test_bench_function_time,
        test_bench_cli_startup,
        test_bench_memory,
        test_run_benchmarks,
        test_perf_report_to_dict,
        test_perf_report_overall_score,
        test_load_history_empty,
        test_save_snapshot,
        test_detect_regressions_none,
        test_detect_regressions_real,
        test_update_trend,
        test_ci_gate_5_stages,
        test_ci_gate_skip_llm,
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
        print("[OK] All Perf tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
