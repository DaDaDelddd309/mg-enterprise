"""MG Metrics + Reporting (W3 D6).

体验性指标收集 + 报表生成.

设计原则 (人类用户习惯):
    - 4 类指标: 使用 / 性能 / 错误 / 反馈
    - 时序数据: SQLite (append-only, 简单)
    - 报表: 7 天 / 30 天 / 总览
    - 导出: JSON / CSV / HTML
    - 隐私: 默认本地, opt-in 远程

指标源:
    - operator: 调用次数 / 成功率 / 耗时
    - workflow: 跑通次数 / 平均步骤
    - feedback: thumbs_up / down / rating
    - error: 错误码 / 频率
    - session: session 数 / 时长

报表内容:
    - Summary (1 行总览)
    - Top operators (最常用)
    - Slowest operators (最慢)
    - Failure rate (失败率)
    - Feedback satisfaction (用户满意度)
    - Improvement suggestions (改进建议)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from mg.feedback import FeedbackStore, get_store, format_table, humanize_duration
from mg.ux import p_info, time_ago


# ============================================================
# Metrics
# ============================================================


@dataclass
class MetricsStore:
    """指标存储 (append-only)."""

    db_path: Optional[Path] = None

    def __post_init__(self) -> None:
        if self.db_path is None:
            from mg import OUTPUTS_DIR
            self.db_path = OUTPUTS_DIR / "metrics.sqlite"
        self.db_path = Path(self.db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS operator_calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    operator TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    duration_ms REAL NOT NULL,
                    error_code TEXT,
                    task_id TEXT,
                    timestamp TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_op_ts ON operator_calls(operator, timestamp)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS workflow_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workflow TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    duration_ms REAL NOT NULL,
                    step_count INTEGER,
                    failed_step INTEGER,
                    timestamp TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS errors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    error_code TEXT NOT NULL,
                    operator TEXT,
                    message TEXT,
                    timestamp TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    duration_sec REAL,
                    command_count INTEGER DEFAULT 0
                )
            """)
            conn.commit()

    def record_operator(
        self,
        operator: str,
        success: bool,
        duration_ms: float,
        error_code: Optional[str] = None,
        task_id: str = "",
    ) -> None:
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                conn.execute(
                    "INSERT INTO operator_calls (operator, success, duration_ms, error_code, task_id, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                    (operator, 1 if success else 0, duration_ms, error_code, task_id, datetime.now().isoformat()),
                )
                conn.commit()
        except Exception as e:
            import logging
            logging.getLogger("mg.metrics").warning(f"record_operator failed: {e}")

    def record_workflow(
        self,
        workflow: str,
        success: bool,
        duration_ms: float,
        step_count: int = 0,
        failed_step: int = -1,
    ) -> None:
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                conn.execute(
                    "INSERT INTO workflow_runs (workflow, success, duration_ms, step_count, failed_step, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                    (workflow, 1 if success else 0, duration_ms, step_count, failed_step, datetime.now().isoformat()),
                )
                conn.commit()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    def record_error(
        self,
        error_code: str,
        operator: str = "",
        message: str = "",
    ) -> None:
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                conn.execute(
                    "INSERT INTO errors (error_code, operator, message, timestamp) VALUES (?, ?, ?, ?)",
                    (error_code, operator, message, datetime.now().isoformat()),
                )
                conn.commit()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    def record_session_start(self) -> int:
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                cur = conn.execute(
                    "INSERT INTO sessions (started_at) VALUES (?)",
                    (datetime.now().isoformat(),),
                )
                conn.commit()
                return cur.lastrowid or 0
        except Exception:
            return 0

    def record_session_end(self, session_id: int, command_count: int = 0) -> None:
        if session_id <= 0:
            return
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                row = conn.execute("SELECT started_at FROM sessions WHERE id = ?", (session_id,)).fetchone()
                if row is None:
                    return
                start = datetime.fromisoformat(row[0])
                now = datetime.now()
                duration = (now - start).total_seconds()
                conn.execute(
                    "UPDATE sessions SET ended_at = ?, duration_sec = ?, command_count = ? WHERE id = ?",
                    (now.isoformat(), duration, command_count, session_id),
                )
                conn.commit()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    def query(
        self,
        since: Optional[datetime] = None,
        operator: Optional[str] = None,
    ) -> dict[str, Any]:
        """查指标 (since 默认 7 天前)."""
        since = since or (datetime.now() - timedelta(days=7))
        since_str = since.isoformat()
        result: dict[str, Any] = {"since": since_str, "operator_calls": [], "workflow_runs": [], "errors": []}
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                # operator calls
                if operator:
                    rows = conn.execute(
                        "SELECT operator, success, duration_ms, timestamp FROM operator_calls WHERE timestamp > ? AND operator = ?",
                        (since_str, operator),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT operator, success, duration_ms, timestamp FROM operator_calls WHERE timestamp > ?",
                        (since_str,),
                    ).fetchall()
                for r in rows:
                    result["operator_calls"].append({
                        "operator": r[0], "success": bool(r[1]), "duration_ms": r[2], "timestamp": r[3],
                    })
                # workflows
                wf_rows = conn.execute(
                    "SELECT workflow, success, duration_ms, step_count, failed_step FROM workflow_runs WHERE timestamp > ?",
                    (since_str,),
                ).fetchall()
                for r in wf_rows:
                    result["workflow_runs"].append({
                        "workflow": r[0], "success": bool(r[1]), "duration_ms": r[2],
                        "step_count": r[3], "failed_step": r[4],
                    })
                # errors
                err_rows = conn.execute(
                    "SELECT error_code, operator, message, timestamp FROM errors WHERE timestamp > ?",
                    (since_str,),
                ).fetchall()
                for r in err_rows:
                    result["errors"].append({
                        "error_code": r[0], "operator": r[1] or "", "message": r[2] or "", "timestamp": r[3],
                    })
        except Exception as e:
            result["error"] = str(e)
        return result


# ============================================================
# Report
# ============================================================


@dataclass
class ReportGenerator:
    """报表生成器."""

    metrics: MetricsStore
    feedback: FeedbackStore

    def summary(self, since: Optional[datetime] = None) -> str:
        """生成总览报表 (人类可读)."""
        data = self.metrics.query(since=since)
        out: list[str] = []
        out.append("=" * 70)
        out.append(f"MG-MGX 使用报表 (since: {data.get('since', '?')[:19]})")
        out.append("=" * 70)
        # Operator 统计
        op_calls = data.get("operator_calls", [])
        if op_calls:
            total = len(op_calls)
            ok = sum(1 for c in op_calls if c["success"])
            avg_dur = sum(c["duration_ms"] for c in op_calls) / total if total else 0
            out.append("")
            out.append(f"[Operators] 共 {total} 次调用, 成功率 {ok / total * 100:.1f}%, 平均 {humanize_duration(avg_dur)}")
            # Top 5
            op_counter: Counter = Counter()
            op_success: Counter = Counter()
            for c in op_calls:
                op_counter[c["operator"]] += 1
                if c["success"]:
                    op_success[c["operator"]] += 1
            out.append("  Top 5:")
            for op, count in op_counter.most_common(5):
                success_rate = op_success[op] / count * 100
                out.append(f"    - {op:20s} {count:5d} 次  成功率 {success_rate:.0f}%")
            # Slowest
            op_durs: dict[str, list[float]] = {}
            for c in op_calls:
                op_durs.setdefault(c["operator"], []).append(c["duration_ms"])
            slowest = sorted(
                ((op, sum(ds) / len(ds)) for op, ds in op_durs.items()),
                key=lambda x: x[1], reverse=True,
            )[:3]
            if slowest:
                out.append("  Slowest 3 (avg):")
                for op, dur in slowest:
                    out.append(f"    - {op:20s} {humanize_duration(dur)}")
        # Workflow 统计
        wf_runs = data.get("workflow_runs", [])
        if wf_runs:
            total = len(wf_runs)
            ok = sum(1 for r in wf_runs if r["success"])
            out.append("")
            out.append(f"[Workflows] 共 {total} 次执行, 成功率 {ok / total * 100:.1f}%")
        # Errors
        errs = data.get("errors", [])
        if errs:
            out.append("")
            out.append(f"[Errors] 共 {len(errs)} 个错误")
            err_codes: Counter = Counter()
            for e in errs:
                err_codes[e["error_code"]] += 1
            for code, n in err_codes.most_common(5):
                out.append(f"    - {code}: {n} 次")
        # Feedback
        try:
            fb_stats = self.feedback.stats()
            ops_stats = fb_stats.get("by_operator", [])
            if ops_stats:
                total_fb = sum(op["total"] for op in ops_stats)
                up = sum(op["thumbs_up"] for op in ops_stats)
                down = sum(op["thumbs_down"] for op in ops_stats)
                avg_rating = sum(op["avg_rating"] * op["total"] for op in ops_stats) / total_fb
                out.append("")
                out.append(f"[Feedback] 共 {total_fb} 条, 满意率 {up / total_fb * 100:.0f}%, 平均评分 {avg_rating:.1f}/5")
                if down > 0:
                    out.append("  警告: 有 thumbs_down, 见 watchlist")
                    eng_learner = self._learner()
                    watch = eng_learner.watchlist(threshold=2)
                    for op in watch:
                        out.append(f"    - {op['operator']}: {op['thumbs_down']} 个 down")
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        # 改进建议
        out.append("")
        out.append("[改进建议]")
        suggestions = self._suggestions(data)
        if suggestions:
            for s in suggestions:
                out.append(f"  - {s}")
        else:
            out.append("  - 一切正常, 继续保持!")
        out.append("")
        out.append("=" * 70)
        return "\n".join(out)

    def _learner(self) -> Any:
        from mg.feedback import LearningEngine
        return LearningEngine(store=self.feedback)

    def _suggestions(self, data: dict[str, Any]) -> list[str]:
        """生成改进建议."""
        out: list[str] = []
        op_calls = data.get("operator_calls", [])
        if op_calls:
            total = len(op_calls)
            ok = sum(1 for c in op_calls if c["success"])
            success_rate = ok / total * 100
            if success_rate < 80:
                out.append(f"成功率偏低 ({success_rate:.0f}%), 考虑查看 Plan Mode + AEGIS 集成")
            # 找最常失败的
            fail_counter: Counter = Counter()
            for c in op_calls:
                if not c["success"]:
                    fail_counter[c["operator"]] += 1
            if fail_counter:
                worst = fail_counter.most_common(1)[0]
                out.append(f"{worst[0]} 失败最多 ({worst[1]} 次), 建议检查 hook 配置")
        errs = data.get("errors", [])
        if len(errs) > 10:
            out.append(f"错误数较多 ({len(errs)}), 建议查看 logs/audit/")
        return out

    def export_json(self, since: Optional[datetime] = None) -> str:
        """导出 JSON."""
        data = self.metrics.query(since=since)
        # 加 feedback
        try:
            data["feedback"] = self.feedback.query()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        return json.dumps(data, ensure_ascii=False, indent=2, default=str)

    def export_csv(self, since: Optional[datetime] = None) -> str:
        """导出 CSV (operator_calls)."""
        import csv
        import io
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["operator", "success", "duration_ms", "timestamp"])
        for c in self.metrics.query(since=since).get("operator_calls", []):
            writer.writerow([c["operator"], c["success"], c["duration_ms"], c["timestamp"]])
        return output.getvalue()


# ============================================================
# Convenience
# ============================================================

_default_metrics: Optional[MetricsStore] = None


def get_metrics() -> MetricsStore:
    global _default_metrics
    if _default_metrics is None:
        _default_metrics = MetricsStore()
    return _default_metrics


def get_report() -> ReportGenerator:
    return ReportGenerator(metrics=get_metrics(), feedback=get_store())


__all__ = [
    "MetricsStore",
    "ReportGenerator",
    "get_metrics",
    "get_report",
]
