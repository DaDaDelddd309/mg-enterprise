"""MG Perf 趋势 + 回归检测 (W13 D3-D4).

跑 perf_bench.py + 写历史 + 对比上次 -> 回归检测.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

HISTORY_DIR = BASE / "outputs" / "qa_r3" / "perf_history"

# 回归阈值: 这次比上次慢 20% 算 fail
REGRESSION_THRESHOLD = 1.20


def load_history() -> list[dict]:
    """加载历史快照."""
    if not HISTORY_DIR.exists():
        return []
    files = sorted(HISTORY_DIR.glob("perf_*.json"))
    out: list[dict] = []
    for f in files:
        try:
            with open(f, "r", encoding="utf-8") as fp:
                out.append(json.load(fp))
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    return out


def save_snapshot(report_dict: dict) -> Path:
    """保存本次快照."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    p = HISTORY_DIR / f"perf_{ts}.json"
    with open(p, "w", encoding="utf-8") as f:
        json.dump(report_dict, f, indent=2, ensure_ascii=False)
    return p


def detect_regressions(current: dict, history: list[dict]) -> list[dict]:
    """对比上次 -> 检测回归."""
    if not history:
        return []
    last = history[-1]
    last_metrics = {m["name"]: m["value_ms"] for m in last.get("metrics", [])}
    regressions: list[dict] = []
    for m in current.get("metrics", []):
        name = m["name"]
        if name not in last_metrics:
            continue
        prev = last_metrics[name]
        cur = m["value_ms"]
        if prev == 0:
            continue
        ratio = cur / prev
        if ratio > REGRESSION_THRESHOLD:
            regressions.append({
                "name": name,
                "prev_ms": round(prev, 3),
                "cur_ms": round(cur, 3),
                "ratio": round(ratio, 3),
                "pct_slower": round((ratio - 1) * 100, 1),
            })
    return regressions


def update_trend(report: dict, regressions: list[dict]) -> None:
    """更新 trend.json."""
    trend_file = HISTORY_DIR / "trend.json"
    if trend_file.exists():
        try:
            with open(trend_file, "r", encoding="utf-8") as f:
                trend = json.load(f)
        except Exception:
            trend = {"snapshots": []}
    else:
        trend = {"snapshots": []}
    trend["snapshots"].append({
        "ts_ms": report["timestamp_ms"],
        "ts_iso": datetime.fromtimestamp(report["timestamp_ms"] / 1000).isoformat(),
        "score": report["overall_score"],
        "passed": report["passed"],
        "failed": report["failed"],
        "duration_ms": report["duration_ms"],
        "regressions": len(regressions),
    })
    trend["snapshots"] = trend["snapshots"][-30:]
    with open(trend_file, "w", encoding="utf-8") as f:
        json.dump(trend, f, indent=2, ensure_ascii=False)


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="MG 性能趋势 + 回归检测")
    parser.add_argument("--min-score", type=int, default=80)
    parser.add_argument("--no-regress-check", action="store_true")
    args = parser.parse_args()
    print("=" * 60)
    print("MG Perf Trend + Regression Detection")
    print("=" * 60)
    # 1. 跑 perf_bench
    from scripts.perf_bench import run_benchmarks
    r = run_benchmarks()
    report = r.to_dict()
    print(f"\nPerf: {r.passed}/{len(r.metrics)} passed, score={r.overall_score}/100")
    # 2. 写快照
    snap = save_snapshot(report)
    print(f"Snapshot: {snap.name}")
    # 3. 加载历史 + 检测回归
    history = load_history()
    print(f"History: {len(history)} snapshots")
    regressions: list[dict] = []
    if not args.no_regress_check:
        regressions = detect_regressions(report, history)
    if regressions:
        print(f"\n[REGRESS] {len(regressions)} regressions detected:")
        for r in regressions:
            print(f"  {r['name']}: {r['prev_ms']:.1f}ms -> {r['cur_ms']:.1f}ms (+{r['pct_slower']}%)")
    else:
        print("\n[OK] 无性能回归")
    # 4. 更新 trend
    update_trend(report, regressions)
    print(f"Trend: {HISTORY_DIR / 'trend.json'}")
    # 5. 退出码
    score_pass = r.overall_score >= args.min_score
    if not score_pass:
        print(f"\n[FAIL] score {r.overall_score} < {args.min_score}")
        return 1
    if regressions and not args.no_regress_check:
        print(f"\n[FAIL] 性能回归 -> 阻塞")
        return 1
    print(f"\n[PASS] {r.overall_score}/100")
    return 0


if __name__ == "__main__":
    sys.exit(main())
