"""
W16: 跨项目 CI Dashboard.
聚合多项目 ci_gate.json, 渲染统一 dashboard (HTML+SVG trend + 跨项目告警).
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from .autofix import LGTMDecision  # noqa: E402


class HealthStatus(str, Enum):
    """项目健康度 (跨项目 dashboard 用)."""
    GREEN = "green"        # >= 90
    YELLOW = "yellow"      # 80-89
    RED = "red"            # < 80
    UNKNOWN = "unknown"    # 无数据


@dataclass
class ProjectCI:
    """单项目 CI 状态."""
    name: str
    path: Path
    overall_score: int = 0
    overall_pass: bool = False
    stage_count: int = 0
    stage_results: list[dict] = field(default_factory=list)
    timestamp_ms: int = 0
    health: HealthStatus = HealthStatus.UNKNOWN
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": str(self.path),
            "overall_score": self.overall_score,
            "overall_pass": self.overall_pass,
            "stage_count": self.stage_count,
            "stage_results": self.stage_results,
            "timestamp_ms": self.timestamp_ms,
            "health": self.health.value,
            "error": self.error,
        }

    def compute_health(self) -> None:
        if self.error:
            self.health = HealthStatus.UNKNOWN
            return
        if self.overall_score >= 90:
            self.health = HealthStatus.GREEN
        elif self.overall_score >= 80:
            self.health = HealthStatus.YELLOW
        else:
            self.health = HealthStatus.RED


@dataclass
class DashboardSummary:
    """dashboard 汇总."""
    projects: list[ProjectCI] = field(default_factory=list)
    total_projects: int = 0
    green_count: int = 0
    yellow_count: int = 0
    red_count: int = 0
    unknown_count: int = 0
    avg_score: float = 0.0
    min_score: int = 0
    max_score: int = 0
    timestamp_ms: int = 0

    def compute(self) -> None:
        self.total_projects = len(self.projects)
        self.green_count = sum(1 for p in self.projects if p.health == HealthStatus.GREEN)
        self.yellow_count = sum(1 for p in self.projects if p.health == HealthStatus.YELLOW)
        self.red_count = sum(1 for p in self.projects if p.health == HealthStatus.RED)
        self.unknown_count = sum(1 for p in self.projects if p.health == HealthStatus.UNKNOWN)
        scores = [p.overall_score for p in self.projects if not p.error]
        if scores:
            self.avg_score = sum(scores) / len(scores)
            self.min_score = min(scores)
            self.max_score = max(scores)
        self.timestamp_ms = int(time.time() * 1000)

    def to_dict(self) -> dict[str, Any]:
        return {
            "projects": [p.to_dict() for p in self.projects],
            "total_projects": self.total_projects,
            "green_count": self.green_count,
            "yellow_count": self.yellow_count,
            "red_count": self.red_count,
            "unknown_count": self.unknown_count,
            "avg_score": round(self.avg_score, 1),
            "min_score": self.min_score,
            "max_score": self.max_score,
            "timestamp_ms": self.timestamp_ms,
        }


def load_project(name: str, ci_json_path: Path) -> ProjectCI:
    """加载一个项目的 ci_gate.json."""
    p = ProjectCI(name=name, path=ci_json_path)
    if not ci_json_path.exists():
        p.error = f"not found: {ci_json_path}"
        p.compute_health()
        return p
    try:
        data = json.loads(ci_json_path.read_text(encoding="utf-8"))
        p.overall_score = int(data.get("overall_score", 0))
        p.overall_pass = bool(data.get("overall_pass", False))
        p.stage_count = len(data.get("stages", []))
        p.stage_results = data.get("stages", [])
        p.timestamp_ms = int(data.get("timestamp_ms", 0))
    except Exception as e:
        p.error = str(e)
    p.compute_health()
    return p


def discover_projects(root: Path, name: str = "ci_gate.json") -> list[ProjectCI]:
    """扫 root 下所有 **/ci_gate.json 自动发现项目."""
    out: list[ProjectCI] = []
    if not root.exists():
        return out
    for p in root.rglob(name):
        # 用父目录的父目录当 project name (ci_gate.json 在 outputs/qa_r3/)
        try:
            proj_dir = p.parent.parent.parent.name
            if not proj_dir:
                proj_dir = p.parent.parent.name or p.parent.name
        except Exception:
            proj_dir = p.parent.name
        out.append(load_project(proj_dir, p))
    return out


def load_dashboard(ci_json_paths: list[tuple[str, Path]]) -> DashboardSummary:
    """加载 dashboard (显式传 [name, path] 列表)."""
    summary = DashboardSummary()
    for name, path in ci_json_paths:
        summary.projects.append(load_project(name, path))
    summary.compute()
    return summary


def render_html(summary: DashboardSummary, title: str = "MG 跨项目 CI Dashboard") -> str:
    """渲染 HTML dashboard (内嵌 SVG trend)."""
    # 颜色
    color_map = {
        HealthStatus.GREEN: "#10b981",
        HealthStatus.YELLOW: "#f59e0b",
        HealthStatus.RED: "#ef4444",
        HealthStatus.UNKNOWN: "#6b7280",
    }
    rows: list[str] = []
    for p in summary.projects:
        color = color_map[p.health]
        stages_html = ""
        for s in p.stage_results:
            sc = color_map.get(
                HealthStatus.GREEN if s.get("passed") else HealthStatus.RED, "#6b7280"
            )
            stages_html += (
                f'<span class="stage" style="background:{sc}20;border-color:{sc};'
                f'color:{sc}" title="{s.get("stage","")}">{s.get("stage","")[:6]}'
                f' {s.get("score",0)}</span>'
            )
        err = f'<span class="err">{p.error}</span>' if p.error else ""
        rows.append(
            f'<tr>'
            f'<td><span class="dot" style="background:{color}"></span>{p.name}</td>'
            f'<td class="num">{p.overall_score}</td>'
            f'<td>{"PASS" if p.overall_pass else "FAIL"}</td>'
            f'<td>{p.stage_count}</td>'
            f'<td class="stages">{stages_html}</td>'
            f'<td>{err}</td>'
            f'</tr>'
        )
    rows_html = "\n".join(rows) if rows else '<tr><td colspan="6">no projects</td></tr>'

    # SVG trend (柱状图, 每项目一个柱子)
    chart_w = 600
    chart_h = 200
    bar_w = 40
    gap = 20
    n = max(len(summary.projects), 1)
    bars_svg: list[str] = []
    for i, p in enumerate(summary.projects):
        x = 40 + i * (bar_w + gap)
        h = (p.overall_score / 100) * (chart_h - 40)
        y = chart_h - 20 - h
        color = color_map[p.health]
        bars_svg.append(
            f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" '
            f'fill="{color}" rx="3"/>'
            f'<text x="{x + bar_w/2}" y="{y - 4}" text-anchor="middle" '
            f'font-size="11" fill="#0f172a">{p.overall_score}</text>'
            f'<text x="{x + bar_w/2}" y="{chart_h - 4}" text-anchor="middle" '
            f'font-size="10" fill="#475569">{p.name[:8]}</text>'
        )
    bars = "\n".join(bars_svg)

    # y 轴标签
    yaxis = (
        f'<line x1="40" y1="20" x2="40" y2="{chart_h-20}" stroke="#cbd5e1"/>'
        f'<text x="34" y="24" text-anchor="end" font-size="10" fill="#94a3b8">100</text>'
        f'<text x="34" y="{(chart_h-20)/2+4}" text-anchor="end" font-size="10" fill="#94a3b8">50</text>'
        f'<text x="34" y="{chart_h-16}" text-anchor="end" font-size="10" fill="#94a3b8">0</text>'
    )
    threshold_line = (
        f'<line x1="40" y1="{chart_h-20-(80/100)*(chart_h-40)}" '
        f'x2="{chart_w-20}" y2="{chart_h-20-(80/100)*(chart_h-40)}" '
        f'stroke="#ef4444" stroke-dasharray="4,4" opacity="0.5"/>'
        f'<text x="{chart_w-24}" y="{chart_h-22-(80/100)*(chart_h-40)}" '
        f'text-anchor="end" font-size="9" fill="#ef4444">80 threshold</text>'
    )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{title}</title>
<style>
* {{ box-sizing: border-box; }}
body {{ font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif;
       margin: 0; background: #f8fafc; color: #0f172a; }}
header {{ background: linear-gradient(135deg, #1e293b, #0f172a); color: white;
          padding: 20px 32px; }}
header h1 {{ margin: 0 0 4px 0; font-size: 20px; }}
header .meta {{ font-size: 12px; color: #94a3b8; }}
.summary {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px;
           padding: 16px 32px; background: white; border-bottom: 1px solid #e2e8f0; }}
.card {{ padding: 12px 16px; border-radius: 8px; background: #f1f5f9; }}
.card .label {{ font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: 0.05em; }}
.card .value {{ font-size: 24px; font-weight: 600; margin-top: 4px; }}
.card.green .value {{ color: #10b981; }}
.card.yellow .value {{ color: #f59e0b; }}
.card.red .value {{ color: #ef4444; }}
.charts {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; padding: 16px 32px; }}
.panel {{ background: white; border-radius: 8px; padding: 16px;
          box-shadow: 0 1px 3px rgba(0,0,0,0.05); }}
.panel h2 {{ margin: 0 0 12px 0; font-size: 14px; color: #475569; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ padding: 8px 10px; text-align: left; border-bottom: 1px solid #e2e8f0; font-size: 13px; }}
th {{ background: #f1f5f9; font-weight: 600; color: #475569; font-size: 11px;
      text-transform: uppercase; }}
.dot {{ display: inline-block; width: 10px; height: 10px; border-radius: 50%;
        margin-right: 6px; vertical-align: middle; }}
.num {{ font-variant-numeric: tabular-nums; font-weight: 600; }}
.stages {{ display: flex; flex-wrap: wrap; gap: 4px; }}
.stage {{ display: inline-block; padding: 2px 6px; border: 1px solid;
          border-radius: 4px; font-size: 10px; font-weight: 500; }}
.err {{ color: #ef4444; font-size: 11px; }}
</style>
</head>
<body>
<header>
  <h1>{title}</h1>
  <div class="meta">Generated: {time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(summary.timestamp_ms/1000))} UTC+8</div>
</header>
<div class="summary">
  <div class="card"><div class="label">Total Projects</div><div class="value">{summary.total_projects}</div></div>
  <div class="card green"><div class="label">Green</div><div class="value">{summary.green_count}</div></div>
  <div class="card yellow"><div class="label">Yellow</div><div class="value">{summary.yellow_count}</div></div>
  <div class="card red"><div class="label">Red</div><div class="value">{summary.red_count}</div></div>
  <div class="card"><div class="label">Avg Score</div><div class="value">{summary.avg_score:.1f}</div></div>
</div>
<div class="charts">
  <div class="panel">
    <h2>Score Distribution</h2>
    <svg viewBox="0 0 {chart_w} {chart_h}" width="100%" height="200">
      {yaxis}
      {bars}
      {threshold_line}
    </svg>
  </div>
  <div class="panel">
    <h2>Project Status</h2>
    <table>
      <thead><tr>
        <th>Project</th><th>Score</th><th>Pass</th><th>Stages</th>
        <th>Stage Details</th><th>Error</th>
      </tr></thead>
      <tbody>
        {rows_html}
      </tbody>
    </table>
  </div>
</div>
</body>
</html>"""
    return html


def render_cross_alert(summary: DashboardSummary, threshold: int = 80) -> list[dict]:
    """生成跨项目告警 (任何项目 < threshold 或有 error)."""
    alerts: list[dict] = []
    for p in summary.projects:
        if p.error:
            alerts.append({
                "level": "critical",
                "project": p.name,
                "msg": f"{p.name} CI data error: {p.error}",
            })
        elif not p.overall_pass or p.overall_score < threshold:
            alerts.append({
                "level": "error" if p.overall_score < 70 else "warning",
                "project": p.name,
                "msg": f"{p.name} score={p.overall_score} < {threshold} threshold (PASS={p.overall_pass})",
            })
    return alerts
