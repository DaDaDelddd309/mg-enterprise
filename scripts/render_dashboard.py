"""MG 审查报告 dashboard 生成 (W10 D5).

从 outputs/qa_r3/history/trend.json 读历史 + 当前 ci_gate.json,
生成 HTML dashboard (单文件, 自包含, 浏览器打开即可).

包含:
    - 总体得分卡片 (大字号)
    - 4 stage 趋势 (折线图, SVG)
    - 最近 10 个快照表格
    - 颜色: 绿 (>=90) 黄 (>=70) 红 (<70)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
HISTORY = BASE / "outputs" / "qa_r3" / "history"
OUT = BASE / "outputs" / "qa_r3" / "dashboard.html"


def color_for(score: int) -> str:
    if score >= 90:
        return "#2ECC71"
    if score >= 70:
        return "#F39C12"
    return "#E74C3C"


def load_data() -> tuple[dict, list[dict]]:
    """加载当前 + 历史."""
    current: dict = {}
    cg = HISTORY.parent / "ci_gate.json"
    if cg.exists():
        with open(cg, "r", encoding="utf-8") as f:
            current = json.load(f)
    trend: dict = {"snapshots": []}
    tf = HISTORY / "trend.json"
    if tf.exists():
        with open(tf, "r", encoding="utf-8") as f:
            trend = json.load(f)
    return current, trend["snapshots"]


def render_svg_chart(snapshots: list[dict]) -> str:
    """渲染 4 阶段折线图 (SVG)."""
    if not snapshots:
        return "<p>无历史数据</p>"
    # 取最近 20 个
    snapshots = snapshots[-20:]
    width = 800
    height = 200
    pad = 30
    n = len(snapshots)
    if n < 2:
        return "<p>至少 2 个快照才能画趋势</p>"
    x_step = (width - 2 * pad) / (n - 1)
    stages = [
        ("aegis_score", "AEGIS", "#3498DB"),
        ("cross_score", "Cross", "#E74C3C"),
        ("tianji_score", "Tianji", "#9B59B6"),
        ("regression_score", "Regression", "#2ECC71"),
    ]
    lines = []
    for field, label, color in stages:
        points = []
        for i, s in enumerate(snapshots):
            x = pad + i * x_step
            y = height - pad - (s.get(field, 0) / 100) * (height - 2 * pad)
            points.append(f"{x:.1f},{y:.1f}")
        lines.append(
            f'<polyline points="{" ".join(points)}" fill="none" stroke="{color}" stroke-width="2"/>'
        )
    # 坐标轴
    axes = (
        f'<line x1="{pad}" y1="{height - pad}" x2="{width - pad}" y2="{height - pad}" stroke="#999"/>'
        f'<line x1="{pad}" y1="{pad}" x2="{pad}" y2="{height - pad}" stroke="#999"/>'
    )
    # Y 轴标签
    y_labels = ""
    for v in [0, 50, 100]:
        y = height - pad - (v / 100) * (height - 2 * pad)
        y_labels += f'<text x="{pad - 5}" y="{y + 4}" text-anchor="end" font-size="10" fill="#999">{v}</text>'
    # 图例
    legend = ""
    for i, (_, label, color) in enumerate(stages):
        x = pad + i * 120
        legend += (
            f'<rect x="{x}" y="10" width="12" height="12" fill="{color}"/>'
            f'<text x="{x + 18}" y="20" font-size="12" fill="#333">{label}</text>'
        )
    return (
        f'<svg width="{width}" height="{height + 20}" style="background:#fafafa;border:1px solid #ddd">'
        f'{legend}{axes}{y_labels}{"".join(lines)}'
        f'</svg>'
    )


def render_html(current: dict, snapshots: list[dict]) -> str:
    """生成 HTML dashboard."""
    score = current.get("overall_score", 0)
    passed = current.get("overall_pass", False)
    status = "PASS" if passed else "FAIL"
    color = color_for(score)
    # 4 stage
    stages = current.get("stages", [])
    stage_html = ""
    for s in stages:
        sc = s.get("score", 0)
        st = s.get("passed", False)
        s_color = color_for(sc)
        stage_html += f"""<div class="stage">
            <div class="stage-name">{s['stage'].upper()}</div>
            <div class="stage-score" style="background:{s_color}">{sc}</div>
            <div class="stage-status">{('PASS' if st else 'FAIL')} ({s.get('duration_ms', 0)}ms)</div>
        </div>"""
    # 最近 10
    rows = ""
    for s in reversed(snapshots[-10:]):
        ts = s.get("ts_iso", "?")
        sc = s.get("overall_score", 0)
        c = color_for(sc)
        rows += f"""<tr>
            <td>{ts}</td>
            <td style="color:{c};font-weight:bold">{sc}/100</td>
            <td>{'PASS' if s.get('overall_pass') else 'FAIL'}</td>
            <td>{s.get('aegis_score', 0)}</td>
            <td>{s.get('cross_score', 0)}</td>
            <td>{s.get('tianji_score', 0)}</td>
            <td>{s.get('regression_score', 0)}</td>
            <td>{s.get('duration_ms', 0)}ms</td>
        </tr>"""
    # 趋势图
    chart = render_svg_chart(snapshots)
    # 统计
    total = len(snapshots)
    pass_count = sum(1 for s in snapshots if s.get("overall_pass"))
    pass_rate = (pass_count * 100 // total) if total else 0
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>MG CI Dashboard</title>
<style>
body {{ font-family: system-ui; background: #1a1a1a; color: #fff; margin: 0; padding: 20px; }}
h1 {{ color: #3498DB; margin-bottom: 20px; }}
.card {{ background: #2a2a2a; border-radius: 8px; padding: 20px; margin-bottom: 20px; }}
.big {{ font-size: 72px; font-weight: bold; color: {color}; text-align: center; }}
.status {{ text-align: center; font-size: 24px; margin-top: 10px; }}
.stages {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }}
.stage {{ background: #1a1a1a; border-radius: 6px; padding: 12px; text-align: center; }}
.stage-name {{ font-size: 14px; color: #999; margin-bottom: 6px; }}
.stage-score {{ font-size: 32px; font-weight: bold; color: #fff; border-radius: 4px; padding: 4px; }}
.stage-status {{ font-size: 11px; color: #999; margin-top: 4px; }}
table {{ width: 100%; border-collapse: collapse; color: #fff; }}
th, td {{ padding: 8px 12px; text-align: left; border-bottom: 1px solid #444; }}
th {{ background: #1a1a1a; }}
.stat {{ display: inline-block; margin-right: 30px; }}
.stat-val {{ font-size: 24px; font-weight: bold; color: #3498DB; }}
.stat-lbl {{ font-size: 12px; color: #999; }}
</style>
</head>
<body>
<h1>MG CI Gateway Dashboard</h1>
<div class="card">
    <div class="big">{score}/100</div>
    <div class="status">Status: {status}</div>
    <div style="text-align:center;margin-top:20px">
        <div class="stat"><div class="stat-val">{total}</div><div class="stat-lbl">总快照</div></div>
        <div class="stat"><div class="stat-val">{pass_count}</div><div class="stat-lbl">通过</div></div>
        <div class="stat"><div class="stat-val">{pass_rate}%</div><div class="stat-lbl">通过率</div></div>
    </div>
</div>
<div class="card">
    <h2>4 Stage</h2>
    <div class="stages">{stage_html}</div>
</div>
<div class="card">
    <h2>趋势 (最近 20 个)</h2>
    {chart}
</div>
<div class="card">
    <h2>最近 10 个快照</h2>
    <table>
        <tr><th>时间</th><th>Overall</th><th>Status</th><th>AEGIS</th><th>Cross</th><th>Tianji</th><th>Regression</th><th>耗时</th></tr>
        {rows}
    </table>
</div>
<div class="card" style="text-align:center;color:#666">
    MG CI Gateway v1.0 - {datetime.now().isoformat()}
</div>
</body>
</html>"""
    return html


def main() -> int:
    current, snapshots = load_data()
    if not current and not snapshots:
        print("无数据. 请先跑 ci_gate.py 或 cron_audit.py")
        return 1
    html = render_html(current, snapshots)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Dashboard: {OUT}")
    print(f"  快照: {len(snapshots)} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
