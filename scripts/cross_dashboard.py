"""
W16: 跨项目 CI Dashboard 渲染器.
聚合多项目 ci_gate.json, 写 HTML + 触发告警.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))

from mg.dashboard import (  # noqa: E402
    load_dashboard,
    discover_projects,
    render_html,
    render_cross_alert,
)


def render_dashboard(
    projects: list[tuple[str, Path]],
    out_html: Path,
    out_json: Path,
    title: str = "MG 跨项目 CI Dashboard",
) -> int:
    """渲染 dashboard HTML + JSON, 返回 alert count."""
    summary = load_dashboard(projects)
    summary.compute()
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(render_html(summary, title=title), encoding="utf-8")
    out_json.write_text(
        json.dumps(summary.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return len(render_cross_alert(summary))


def main() -> int:
    p = argparse.ArgumentParser(description="MG 跨项目 CI Dashboard")
    p.add_argument("--root", default=r"D:\MG_MGX\outputs\qa_r3",
                   help="扫这个目录下所有 ci_gate.json")
    p.add_argument("--explicit", nargs="+", default=None,
                   help="显式指定 name:path 列表 (替代 --root)")
    p.add_argument("--title", default="MG 跨项目 CI Dashboard")
    p.add_argument("--out-html", default=r"D:\MG_MGX\outputs\qa_r3\cross_dashboard.html")
    p.add_argument("--out-json", default=r"D:\MG_MGX\outputs\qa_r3\cross_dashboard.json")
    p.add_argument("--threshold", type=int, default=80)
    args = p.parse_args()

    if args.explicit:
        projects: list[tuple[str, Path]] = []
        for spec in args.explicit:
            if ":" in spec:
                name, path = spec.split(":", 1)
                projects.append((name, Path(path)))
            else:
                projects.append((Path(spec).parent.parent.parent.name, Path(spec)))
    else:
        # 自动扫 root
        discovered = discover_projects(Path(args.root))
        projects = [(p.name, p.path) for p in discovered]

    if not projects:
        print(f"[WARN] no projects found (root={args.root})")
        return 1
    print(f"Found {len(projects)} projects")
    for name, path in projects:
        print(f"  - {name}: {path}")
    alert_count = render_dashboard(
        projects,
        Path(args.out_html),
        Path(args.out_json),
        title=args.title,
    )
    print()
    print(f"HTML: {args.out_html}")
    print(f"JSON: {args.out_json}")
    print(f"Alerts (threshold={args.threshold}): {alert_count}")
    return 0 if alert_count == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
