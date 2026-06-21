"""
W22: 90 天趋势持久化 (SQLite).
- History DB: ci_run 表 (project, score, pass, ts, stages)
- Anomaly detection: 突降 > 10% 告警
- Trend 渲染: 折线图 SVG
- 90 天 retention (自动 prune)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

RETENTION_DAYS = 90
ANOMALY_DROP_THRESHOLD = 0.10  # 10%


@dataclass
class RunRecord:
    """单次 CI 记录."""
    project: str
    score: int
    passed: bool
    timestamp_ms: int
    stages: dict[str, int] = field(default_factory=dict)  # stage -> score

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "score": self.score,
            "passed": self.passed,
            "timestamp_ms": self.timestamp_ms,
            "stages": self.stages,
        }


@dataclass
class Anomaly:
    """异常事件."""
    project: str
    timestamp_ms: int
    old_score: int
    new_score: int
    drop: float
    severity: str  # "warning" / "critical"

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "timestamp_ms": self.timestamp_ms,
            "old_score": self.old_score,
            "new_score": self.new_score,
            "drop": round(self.drop, 4),
            "severity": self.severity,
        }


class HistoryDB:
    """SQLite 历史数据库."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _init(self) -> None:
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS ci_run (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    passed INTEGER NOT NULL,
                    timestamp_ms INTEGER NOT NULL,
                    stages_json TEXT DEFAULT '{}'
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_project_ts
                ON ci_run(project, timestamp_ms)
            """)
            conn.commit()
        finally:
            conn.close()

    def record(self, rec: RunRecord) -> int:
        """记录一次 CI run."""
        import json
        conn = sqlite3.connect(str(self.db_path))
        try:
            cur = conn.execute(
                "INSERT INTO ci_run (project, score, passed, timestamp_ms, stages_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (rec.project, rec.score, int(rec.passed), rec.timestamp_ms,
                 json.dumps(rec.stages, ensure_ascii=False)),
            )
            conn.commit()
            return int(cur.lastrowid or 0)
        finally:
            conn.close()

    def query(self, project: str | None = None, days: int = 90) -> list[RunRecord]:
        """查询历史 (默认 90 天)."""
        import json
        cutoff = int(time.time() * 1000) - days * 86400 * 1000
        conn = sqlite3.connect(str(self.db_path))
        try:
            if project:
                rows = conn.execute(
                    "SELECT project, score, passed, timestamp_ms, stages_json "
                    "FROM ci_run WHERE project = ? AND timestamp_ms >= ? "
                    "ORDER BY timestamp_ms ASC",
                    (project, cutoff),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT project, score, passed, timestamp_ms, stages_json "
                    "FROM ci_run WHERE timestamp_ms >= ? "
                    "ORDER BY timestamp_ms ASC",
                    (cutoff,),
                ).fetchall()
        finally:
            conn.close()
        return [
            RunRecord(
                project=r[0], score=r[1], passed=bool(r[2]),
                timestamp_ms=r[3], stages=json.loads(r[4] or "{}"),
            )
            for r in rows
        ]

    def latest(self, project: str) -> RunRecord | None:
        """最新一次."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            row = conn.execute(
                "SELECT project, score, passed, timestamp_ms, stages_json "
                "FROM ci_run WHERE project = ? ORDER BY timestamp_ms DESC LIMIT 1",
                (project,),
            ).fetchone()
        finally:
            conn.close()
        if not row:
            return None
        import json
        return RunRecord(
            project=row[0], score=row[1], passed=bool(row[2]),
            timestamp_ms=row[3], stages=json.loads(row[4] or "{}"),
        )

    def prune(self, days: int = RETENTION_DAYS) -> int:
        """清理 > N 天的记录."""
        cutoff = int(time.time() * 1000) - days * 86400 * 1000
        conn = sqlite3.connect(str(self.db_path))
        try:
            cur = conn.execute(
                "DELETE FROM ci_run WHERE timestamp_ms < ?", (cutoff,),
            )
            conn.commit()
            return cur.rowcount
        finally:
            conn.close()

    def count(self, project: str | None = None) -> int:
        conn = sqlite3.connect(str(self.db_path))
        try:
            if project:
                return int(conn.execute(
                    "SELECT COUNT(*) FROM ci_run WHERE project = ?", (project,),
                ).fetchone()[0])
            return int(conn.execute("SELECT COUNT(*) FROM ci_run").fetchone()[0])
        finally:
            conn.close()


def detect_anomaly(records: list[RunRecord]) -> list[Anomaly]:
    """检测 score 突降 (与上一次比 > 10%)."""
    if len(records) < 2:
        return []
    out: list[Anomaly] = []
    by_proj: dict[str, list[RunRecord]] = {}
    for r in records:
        by_proj.setdefault(r.project, []).append(r)
    for proj, rs in by_proj.items():
        for i in range(1, len(rs)):
            prev, cur = rs[i - 1], rs[i]
            if prev.score == 0:
                continue
            drop = (prev.score - cur.score) / prev.score
            if drop > ANOMALY_DROP_THRESHOLD:
                sev = "critical" if drop > 0.20 else "warning"
                out.append(Anomaly(
                    project=proj, timestamp_ms=cur.timestamp_ms,
                    old_score=prev.score, new_score=cur.score,
                    drop=drop, severity=sev,
                ))
    return out


def render_trend_svg(records: list[RunRecord], width: int = 600, height: int = 200) -> str:
    """折线图 SVG."""
    if not records:
        return f'<svg width="{width}" height="{height}"><text x="10" y="20">no data</text></svg>'
    # 按 project 分
    by_proj: dict[str, list[RunRecord]] = {}
    for r in records:
        by_proj.setdefault(r.project, []).append(r)
    # 取时间范围
    all_ts = [r.timestamp_ms for r in records]
    t_min, t_max = min(all_ts), max(all_ts)
    if t_max == t_min:
        t_max = t_min + 1
    margin_l, margin_r, margin_t, margin_b = 50, 20, 20, 30
    chart_w = width - margin_l - margin_r
    chart_h = height - margin_t - margin_b
    colors = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899"]
    paths: list[str] = []
    legends: list[str] = []
    for i, (proj, rs) in enumerate(by_proj.items()):
        rs = sorted(rs, key=lambda r: r.timestamp_ms)
        color = colors[i % len(colors)]
        pts: list[str] = []
        for r in rs:
            x = margin_l + (r.timestamp_ms - t_min) / (t_max - t_min) * chart_w
            y = margin_t + (100 - r.score) / 100 * chart_h
            pts.append(f"{x:.1f},{y:.1f}")
        paths.append(
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" '
            f'stroke-width="2"/>'
        )
        for r in rs:
            x = margin_l + (r.timestamp_ms - t_min) / (t_max - t_min) * chart_w
            y = margin_t + (100 - r.score) / 100 * chart_h
            paths.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"/>'
            )
        legends.append(
            f'<text x="{10 + i * 80}" y="14" font-size="10" fill="{color}">'
            f'{proj}</text>'
        )
    # y 轴
    yaxis = (
        f'<line x1="{margin_l}" y1="{margin_t}" x2="{margin_l}" y2="{margin_t+chart_h}" stroke="#cbd5e1"/>'
        f'<text x="{margin_l-6}" y="{margin_t+4}" text-anchor="end" font-size="10" fill="#94a3b8">100</text>'
        f'<text x="{margin_l-6}" y="{margin_t+chart_h/2+4}" text-anchor="end" font-size="10" fill="#94a3b8">50</text>'
        f'<text x="{margin_l-6}" y="{margin_t+chart_h}" text-anchor="end" font-size="10" fill="#94a3b8">0</text>'
    )
    # 80 阈值虚线
    threshold_y = margin_t + (100 - 80) / 100 * chart_h
    threshold = (
        f'<line x1="{margin_l}" y1="{threshold_y}" x2="{margin_l+chart_w}" y2="{threshold_y}" '
        f'stroke="#ef4444" stroke-dasharray="4,4" opacity="0.5"/>'
    )
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}">'
        + "".join(legends)
        + yaxis
        + threshold
        + "".join(paths)
        + "</svg>"
    )
