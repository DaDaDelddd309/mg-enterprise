"""
R-FINAL: Adobe 级多角色联调 - 20 角色对真实 MG 项目审计.
输出一份综合报告 (Markdown + JSON).
"""
from __future__ import annotations

import ast
import json
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any

ROOT = Path(r"D:\MG_MGX")
sys.path.insert(0, str(ROOT))

from mg.review import review_paths  # noqa: E402
from mg.architect import analyze as arch_analyze  # noqa: E402
from mg.role_audit import (  # noqa: E402
    check_thread_safety, check_blocking_io, check_missing_timeout,
    check_console_log, check_no_loading_state, check_emoji_heavy,
    check_no_healthcheck,
    check_hardcoded_secret, check_sql_injection, check_path_traversal,
    check_no_pyproject, check_no_readme, check_no_changelog, check_no_lockfile,
    check_index_speed,
    check_mcp_schema,
    check_heavy_imports, check_offline_compat,
    check_image_alt, check_button_label,
    check_no_migration, check_db_no_backup,
    check_n_plus_one, check_string_concat_in_loop,
    check_unicode_in_user_string,
    check_no_examples, check_no_faq,
    check_no_assertions,
    check_no_license, check_pii_collection,
    check_vague_error, check_no_issue_template,
    check_no_metrics, check_no_user_journey,
)

ROLES = [
    ("R1", "Senior Code Reviewer", "review_paths", "code quality"),
    ("R2", "Software Architect", "arch_analyze", "scalability/maintainability"),
    ("R3", "Senior Backend", "backend", "API/concurrency/performance"),
    ("R4", "Frontend/UX", "frontend", "visibility/interaction/usability"),
    ("R5", "SRE", "sre", "failure injection/recovery/chaos"),
    ("R6", "Incident Response", "incident", "golden signals/runbook"),
    ("R7", "Security", "security", "pentest/identity/supply chain"),
    ("R8", "DevEx", "devex", "DX flow/toolchain/deps"),
    ("R9", "LSP/Index", "lsp", "lookup speed/intelligence"),
    ("R10", "MCP Specialist", "mcp", "protocol compliance/server/client"),
    ("R11", "Embedded/FW", "embedded", "resource constrained/offline"),
    ("R12", "A11y", "a11y", "WCAG/i18n/non-discriminatory"),
    ("R13", "Data Eng", "data", "migration/schema/backup"),
    ("R14", "Performance", "perf", "stress/memory/lock"),
    ("R15", "i18n/l10n", "i18n", "3-language consistency/culture"),
    ("R16", "Tech Writer", "writer", "examples/tutorial/FAQ"),
    ("R17", "QA Automation", "qa", "mutation/coverage/snapshot"),
    ("R18", "Compliance", "compliance", "privacy/license/export"),
    ("R19", "Support", "support", "error diagnosis/user guide"),
    ("R20", "Product/PM", "pm", "user journey/metrics/AB"),
]


def collect_all_findings(mg_root: Path) -> dict[str, list[dict]]:
    """跑全部 20 角色, 返回 findings dict."""
    py_files = list(mg_root.glob("*.py")) + list((mg_root / "operators").glob("*.py"))
    frontend_files = list((mg_root.parent / "apps" / "mobile-rn" / "src").rglob("*.tsx")) if (mg_root.parent / "apps" / "mobile-rn" / "src").exists() else []
    frontend_files += list((mg_root.parent / "apps" / "mobile-rn" / "src").rglob("*.ts")) if (mg_root.parent / "apps" / "mobile-rn" / "src").exists() else []
    frontend_files += list((mg_root.parent / "apps" / "mobile-rn" / "src").rglob("*.html")) if (mg_root.parent / "apps" / "mobile-rn" / "src").exists() else []

    out: dict[str, list[dict]] = {r[0]: [] for r in ROLES}

    # R1
    for f in review_paths(py_files):
        out["R1"].append(asdict(f))

    # R2
    ar = arch_analyze(mg_root)
    for f in ar.findings:
        out["R2"].append(asdict(f))

    # R3-R20: 遍历所有 .py
    for p in py_files:
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for fn in (check_thread_safety, check_blocking_io, check_missing_timeout):
            for f in fn(tree, str(p)):
                out["R3"].append(asdict(f))
        for fn in (check_no_healthcheck,):
            for f in fn(tree, str(p)):
                out["R5"].append(asdict(f))
                out["R6"].append(asdict(f))  # SRE + IR 共享
        for fn in (check_hardcoded_secret, check_sql_injection, check_path_traversal):
            for f in fn(tree, str(p)):
                out["R7"].append(asdict(f))
        for fn in (check_mcp_schema,):
            for f in fn(tree, str(p)):
                out["R10"].append(asdict(f))
        for fn in (check_heavy_imports,):
            for f in fn(tree, str(p)):
                out["R11"].append(asdict(f))
        for fn in (check_n_plus_one, check_string_concat_in_loop):
            for f in fn(tree, str(p)):
                out["R14"].append(asdict(f))
        for fn in (check_unicode_in_user_string,):
            for f in fn(tree, str(p)):
                out["R15"].append(asdict(f))
        for fn in (check_no_assertions,):
            for f in fn(tree, str(p)):
                out["R17"].append(asdict(f))
        for fn in (check_pii_collection,):
            for f in fn(tree, str(p)):
                out["R18"].append(asdict(f))
        for fn in (check_vague_error,):
            for f in fn(tree, str(p)):
                out["R19"].append(asdict(f))

    # R4: 前端文件
    for p in frontend_files:
        for fn in (check_console_log, check_no_loading_state, check_emoji_heavy):
            for f in fn(p, str(p)):
                out["R4"].append(asdict(f))
        for fn in (check_image_alt, check_button_label):
            for f in fn(p, str(p)):
                out["R12"].append(asdict(f))

    # R8: 项目根
    project_root = mg_root.parent
    for fn in (check_no_pyproject, check_no_readme, check_no_changelog, check_no_lockfile):
        for f in fn(project_root):
            out["R8"].append(asdict(f))

    # R9
    for f in check_index_speed(mg_root):
        out["R9"].append(asdict(f))

    # R11
    for f in check_offline_compat(project_root):
        out["R11"].append(asdict(f))

    # R12: 前端
    # 已合并到 R4 循环

    # R13
    for fn in (check_no_migration, check_db_no_backup):
        for f in fn(project_root):
            out["R13"].append(asdict(f))

    # R16
    for fn in (check_no_examples, check_no_faq):
        for f in fn(project_root):
            out["R16"].append(asdict(f))

    # R18
    for f in check_no_license(project_root):
        out["R18"].append(asdict(f))
    for f in check_no_issue_template(project_root):
        out["R19"].append(asdict(f))

    # R20
    for fn in (check_no_metrics, check_no_user_journey):
        for f in fn(project_root):
            out["R20"].append(asdict(f))

    return out


def severity_count(findings: list[dict]) -> dict[str, int]:
    c = Counter()
    for f in findings:
        c[f.get("severity", "unknown")] += 1
    return dict(c)


def make_report(mg_root: Path) -> dict[str, Any]:
    t0 = time.time()
    findings = collect_all_findings(mg_root)
    elapsed = int((time.time() - t0) * 1000)
    total = sum(len(v) for v in findings.values())
    summary = {
        rid: {
            "role": rname,
            "topic": topic,
            "count": len(fs),
            "by_severity": severity_count(fs),
        }
        for (rid, rname, _, topic), fs in zip(ROLES, [findings[r[0]] for r in ROLES])
    }
    return {
        "project": "MG_MGX",
        "version": "v1.0",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "duration_ms": elapsed,
        "total_findings": total,
        "by_role": summary,
        "findings": findings,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# MG_MGX Adobe 级 20 角色联调报告",
        "",
        f"**项目**: {report['project']} {report['version']}",
        f"**时间**: {report['timestamp']}",
        f"**耗时**: {report['duration_ms']}ms",
        f"**总 finding**: {report['total_findings']}",
        "",
        "## 角色总览",
        "",
        "| 角色 | 主题 | Finding | Critical | High | Medium | Low |",
        "|------|------|---------|----------|------|--------|-----|",
    ]
    for rid, info in report["by_role"].items():
        sev = info["by_severity"]
        lines.append(
            f"| {rid} {info['role']} | {info['topic']} | {info['count']} | "
            f"{sev.get('critical', 0)} | {sev.get('high', 0)} | "
            f"{sev.get('medium', 0)} | {sev.get('low', 0)} |"
        )
    lines.append("")
    lines.append("## Top 5 严重问题 (按严重度排序)")
    lines.append("")
    all_fs = []
    for rid, fs in report["findings"].items():
        for f in fs:
            f2 = dict(f); f2["role"] = rid
            all_fs.append(f2)
    sev_order = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    all_fs.sort(key=lambda x: sev_order.get(x.get("severity", "low"), 0), reverse=True)
    sev_count = Counter()
    for f in all_fs[:5]:
        sev_count[f.get("severity", "low")] += 1
        lines.append(f"- **[{f.get('severity', '').upper()}] {f.get('role', '')}** "
                    f"{f.get('title', '')} (`{f.get('file', '')}:{f.get('line', 0)}`)")
    if not all_fs:
        lines.append("- 无 finding, 项目质量优良")
    lines.append("")
    lines.append("## 严重度分布")
    lines.append("")
    sev_total = Counter()
    for rid, fs in report["findings"].items():
        for f in fs:
            sev_total[f.get("severity", "unknown")] += 1
    for sev in ("critical", "high", "medium", "low"):
        lines.append(f"- {sev}: {sev_total.get(sev, 0)}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    print("=" * 60)
    print("MG Adobe 级 20 角色联调")
    print("=" * 60)
    mg_root = ROOT / "mg"
    report = make_report(mg_root)
    out_dir = ROOT / "outputs" / "qa_r3"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "adobe_audit.json"
    md_path = out_dir / "adobe_audit.md"
    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"  JSON: {json_path}")
    print(f"  MD:   {md_path}")
    print()
    print(f"  Total findings: {report['total_findings']}")
    for rid, info in report["by_role"].items():
        print(f"  {rid:4} {info['role']:25} {info['count']:4}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
