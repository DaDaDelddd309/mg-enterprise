r"""MG 定时全量审查 (W10 D4).

跑 CI 网关 + 写历史, 用于趋势分析.
配合 cron 使用:

    # 每天凌晨 3 点跑
    0 3 * * * cd /d D:\MG_MGX && python scripts/cron_audit.py

输出:
    outputs/qa_r3/history/ci_gate_YYYYMMDD_HHMMSS.json  (历史快照)
    outputs/qa_r3/history/trend.json                     (趋势汇总)
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from scripts.ci_gate import run_gate  # noqa: E402

HISTORY_DIR = BASE / "outputs" / "qa_r3" / "history"


def save_snapshot(result_dict: dict) -> Path:
    """保存快照."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    p = HISTORY_DIR / f"ci_gate_{ts}.json"
    with open(p, "w", encoding="utf-8") as f:
        json.dump(result_dict, f, indent=2, ensure_ascii=False)
    return p


def update_trend(result_dict: dict) -> None:
    """更新趋势汇总."""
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
        "ts_ms": result_dict["timestamp_ms"],
        "ts_iso": datetime.fromtimestamp(result_dict["timestamp_ms"] / 1000).isoformat(),
        "overall_pass": result_dict["overall_pass"],
        "overall_score": result_dict["overall_score"],
        "aegis_score": next((s["score"] for s in result_dict["stages"] if s["stage"] == "aegis"), 0),
        "cross_score": next((s["score"] for s in result_dict["stages"] if s["stage"] == "cross"), 0),
        "tianji_score": next((s["score"] for s in result_dict["stages"] if s["stage"] == "tianji"), 0),
        "regression_score": next((s["score"] for s in result_dict["stages"] if s["stage"] == "regression"), 0),
        "duration_ms": result_dict["total_duration_ms"],
    })
    # 保留最近 30 个
    trend["snapshots"] = trend["snapshots"][-30:]
    with open(trend_file, "w", encoding="utf-8") as f:
        json.dump(trend, f, indent=2, ensure_ascii=False)


def main() -> int:
    print("=" * 60)
    print(f"MG 定时全量审查 - {datetime.now().isoformat()}")
    print("=" * 60)
    # 跑 CI 网关 (跳过慢的 Tianji 完整调度, 保持 < 2 min)
    r = run_gate(skip_tianji=False, min_score=80)
    result_dict = r.to_dict()
    snapshot = save_snapshot(result_dict)
    update_trend(result_dict)
    print(f"\nSnapshot: {snapshot}")
    print(f"Trend: {HISTORY_DIR / 'trend.json'}")
    return 0 if r.overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
