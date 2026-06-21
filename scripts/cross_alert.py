"""
W16 D4: 跨项目告警 -> IM 推送.
复用 W11 的 notify.py 5 平台, 把跨项目告警转 IM 消息.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))

from mg.dashboard import render_cross_alert, load_dashboard, discover_projects  # noqa: E402


def format_alert_message(alerts: list[dict], threshold: int) -> str:
    """格式化告警为 IM 消息."""
    if not alerts:
        return f"[MG 跨项目 CI] 全部项目正常 (threshold={threshold})"
    lines = [f"[MG 跨项目 CI 告警] threshold={threshold}"]
    by_level: dict[str, list[dict]] = {}
    for a in alerts:
        by_level.setdefault(a["level"], []).append(a)
    level_emoji = {"critical": "[CRIT]", "error": "[ERR]", "warning": "[WARN]"}
    for level in ("critical", "error", "warning"):
        if level not in by_level:
            continue
        lines.append(f"\n{level_emoji.get(level, level)} ({len(by_level[level])}):")
        for a in by_level[level]:
            lines.append(f"  - {a['msg']}")
    return "\n".join(lines)


def push_to_im(message: str, platforms: list[str]) -> dict[str, bool]:
    """推送到 IM 平台 (W11 notify 复用)."""
    results: dict[str, bool] = {}
    # 动态 import notify (避免强制依赖)
    try:
        sys.path.insert(0, str(BASE / "scripts"))
        from notify import Notifier  # type: ignore
    except Exception as e:
        return {"error": f"notify import failed: {e}"}
    n = Notifier(platforms=platforms)
    return n.send(message)


def main() -> int:
    p = argparse.ArgumentParser(description="MG 跨项目 CI 告警")
    p.add_argument("--root", default=r"D:\MG_MGX\outputs\qa_r3")
    p.add_argument("--threshold", type=int, default=80)
    p.add_argument("--platforms", nargs="+", default=["cli"],
                   help="IM 平台: cli slack lark dingtalk wecom telegram discord")
    p.add_argument("--dry-run", action="store_true",
                   help="只打印消息, 不真发 IM")
    args = p.parse_args()

    discovered = discover_projects(Path(args.root))
    if not discovered:
        print(f"[WARN] no projects in {args.root}")
        return 1
    projects = [(p.name, p.path) for p in discovered]
    summary = load_dashboard(projects)
    summary.compute()
    alerts = render_cross_alert(summary, threshold=args.threshold)
    msg = format_alert_message(alerts, args.threshold)
    print(msg)
    print()
    if not alerts:
        print(f"All {summary.total_projects} projects OK (avg={summary.avg_score:.1f})")
        return 0
    if args.dry_run:
        print(f"[DRY-RUN] would push to: {args.platforms}")
        return 2
    results = push_to_im(msg, args.platforms)
    for k, v in results.items():
        print(f"  {k}: {'OK' if v else 'FAIL'}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
