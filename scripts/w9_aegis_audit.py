"""W9 AEGIS 红蓝审查 - 8 周全量代码审计.

扫描 W1-W8 新增的全部 .py 模块 + RN 关键文件.
输出 JSON 报告 + Console 摘要.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.aegis.redblue import AegisCore, Finding, Severity


# 排除这些 (vendor/test)
EXCLUDE_PATTERNS = ["__pycache__", "test_", "node_modules", ".git", "outputs/qa_r3"]


def collect_files(base: str, pattern: str) -> list[str]:
    p = Path(base)
    out: list[str] = []
    for f in p.rglob(pattern):
        s = str(f)
        if any(x in s for x in EXCLUDE_PATTERNS):
            continue
        out.append(s)
    return sorted(out)


def main() -> None:
    print("=" * 60)
    print("W9 AEGIS 红蓝审查 - 8 周全量代码审计")
    print("=" * 60)
    py_files = collect_files(r"D:\MG_MGX\mg", "*.py")
    print(f"扫描 {len(py_files)} 个 .py 文件")
    py_files += collect_files(r"D:\MG_MGX\scripts", "*.py")
    print(f"+ scripts: 总 {len(py_files)} 个 .py")
    py_files += collect_files(r"D:\MG_MGX\tests", "*.py")
    print(f"+ tests: 总 {len(py_files)} 个 .py")
    core = AegisCore()
    t0 = time.time()
    r = core.review_files(py_files)
    elapsed = int((time.time() - t0) * 1000)
    print()
    print(f"扫描完成: {elapsed}ms")
    print()
    findings = r.get("red", []) + r.get("blue", []) + r.get("purple", [])
    print(f"Findings: {len(findings)} (red={r.get('red_count', 0)}, blue={r.get('blue_count', 0)})")
    print(f"Score: {r.get('score', 0)} | Grade: {r.get('grade', '?')}")
    # 按 severity 分组
    by_sev: dict[str, list] = {s.value: [] for s in Severity}
    for f in findings:
        sev = f.get("severity", "unknown") if isinstance(f, dict) else (f.severity.value if hasattr(f, "severity") else "unknown")
        by_sev[sev].append(f)
    for sev in ["critical", "high", "medium", "low", "info"]:
        items = by_sev[sev]
        print(f"  {sev.upper():8} {len(items):4d}")
        for f in items[:20]:  # 每个 severity 列前 20
            if isinstance(f, dict):
                loc = f.get("location", "?")
                title = f.get("title", "?")
                team = f.get("team", "?")
            else:
                loc = f.location if hasattr(f, "location") else "?"
                title = f.title if hasattr(f, "title") else "?"
                team = getattr(f, "team", "?")
            print(f"    - [{team}] {loc}: {title}")
        if len(items) > 20:
            print(f"    ... +{len(items) - 20} more")
    summary = {
        "scanned_files": len(py_files),
        "elapsed_ms": elapsed,
        "score": r.get("score", 0),
        "grade": r.get("grade", "?"),
        "red_count": r.get("red_count", 0),
        "blue_count": r.get("blue_count", 0),
        "total_findings": len(findings),
        "by_severity": {k: len(v) for k, v in by_sev.items()},
        "findings": findings if all(isinstance(f, dict) for f in findings) else [
            {
                "id": f.finding_id,
                "severity": f.severity.value,
                "title": f.title,
                "description": f.description,
                "location": f.location,
                "recommendation": f.recommendation,
                "team": f.team,
            } for f in findings if not isinstance(f, dict)
        ] + [f for f in findings if isinstance(f, dict)],
    }
    out = Path(r"D:\MG_MGX\outputs\qa_r3\w9_aegis_audit.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fp:
        json.dump(summary, fp, indent=2, ensure_ascii=False)
    print(f"\n报告: {out}")
    # 检查 critical/high
    crit = len(by_sev["critical"])
    high = len(by_sev["high"])
    if crit > 0 or high > 0:
        print(f"\n[FAIL] {crit} critical + {high} high -> 必须修")
        sys.exit(1)
    else:
        print(f"\n[OK] 无 critical/high, medium 也不阻塞")


if __name__ == "__main__":
    main()
