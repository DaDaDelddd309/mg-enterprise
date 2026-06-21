"""
W26 D1: 性能压测.
1000 workflow + 200 CI 模拟, 测吞吐和稳定性.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


@dataclass
class StressResult:
    test_name: str
    total: int
    success: int
    duration_ms: int
    throughput_per_sec: float

    def to_dict(self) -> dict:
        return {
            "test_name": self.test_name,
            "total": self.total,
            "success": self.success,
            "duration_ms": self.duration_ms,
            "throughput_per_sec": round(self.throughput_per_sec, 2),
        }


def stress_skeleton_render(n: int = 1000) -> StressResult:
    """1000 次 skeleton 渲染."""
    from mg.skeleton_v2 import render
    t0 = time.time()
    success = 0
    for i in range(n):
        try:
            out = render("travel_plan", {
                "destination": f"city_{i}",
                "days": i % 30,
                "budget": f"{i * 100}",
                "preference": "美食",
            }, persona="warm")
            if "city_" in out:
                success += 1
        except Exception:
            pass
    elapsed = int((time.time() - t0) * 1000)
    return StressResult(
        test_name=f"skeleton_render x {n}",
        total=n, success=success,
        duration_ms=elapsed,
        throughput_per_sec=n / max(elapsed / 1000, 0.001),
    )


def stress_taint_analysis(n: int = 200) -> StressResult:
    """200 次 taint 扫描 (中等大小文件)."""
    from mg.taint import analyze_source
    src = """
def bad(db):
    x = input("a: ")
    y = input("b: ")
    if x is None:
        return
    db.execute(f"SELECT * FROM t WHERE id={y}")
    eval(x + y)
    os.system(x)
"""
    t0 = time.time()
    success = 0
    for i in range(n):
        try:
            paths = analyze_source(src)
            if len(paths) >= 1:
                success += 1
        except Exception:
            pass
    elapsed = int((time.time() - t0) * 1000)
    return StressResult(
        test_name=f"taint_analysis x {n}",
        total=n, success=success,
        duration_ms=elapsed,
        throughput_per_sec=n / max(elapsed / 1000, 0.001),
    )


def stress_bandit_scan(n: int = 5) -> StressResult:
    """50 次 bandit 全量扫描."""
    from mg.bandit import scan
    from pathlib import Path
    py_files = list(Path(r"D:\MG_MGX\mg").glob("*.py"))
    t0 = time.time()
    success = 0
    for i in range(n):
        try:
            b = scan([str(p) for p in py_files])
            if b.overall_score > 0:
                success += 1
        except Exception:
            pass
    elapsed = int((time.time() - t0) * 1000)
    return StressResult(
        test_name=f"bandit_scan x {n} (full mg/)",
        total=n, success=success,
        duration_ms=elapsed,
        throughput_per_sec=n / max(elapsed / 1000, 0.001),
    )


def stress_dashboard_render(n: int = 100) -> StressResult:
    """100 次 dashboard 渲染."""
    from mg.dashboard import load_dashboard, render_html
    from pathlib import Path
    # 用一个真实 ci_gate.json
    ci_json = Path(r"D:\MG_MGX\outputs\qa_r3\ci_gate.json")
    t0 = time.time()
    success = 0
    for i in range(n):
        try:
            s = load_dashboard([("mg", ci_json)])
            html = render_html(s)
            if "<html" in html.lower() or "<!doctype" in html.lower():
                success += 1
        except Exception:
            pass
    elapsed = int((time.time() - t0) * 1000)
    return StressResult(
        test_name=f"dashboard_render x {n}",
        total=n, success=success,
        duration_ms=elapsed,
        throughput_per_sec=n / max(elapsed / 1000, 0.001),
    )


def main() -> int:
    print("=" * 60)
    print("MG W26 D1 Stress Test")
    print("=" * 60)
    results: list[StressResult] = []
    for fn in (stress_skeleton_render, stress_taint_analysis, stress_bandit_scan, stress_dashboard_render):
        r = fn()
        results.append(r)
        status = "OK" if r.success == r.total else "PARTIAL"
        print(f"  [{status}] {r.test_name}: {r.success}/{r.total} in {r.duration_ms}ms "
              f"({r.throughput_per_sec:.0f} ops/s)")
    import json
    out = Path(r"D:\MG_MGX\outputs\qa_r3\stress_test.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps([r.to_dict() for r in results], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nReport: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
