"""W16 dashboard 测试."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_health_status_enum() -> bool:
    """HealthStatus 4 态."""
    from mg.dashboard import HealthStatus
    assert HealthStatus.GREEN.value == "green"
    assert HealthStatus.YELLOW.value == "yellow"
    assert HealthStatus.RED.value == "red"
    assert HealthStatus.UNKNOWN.value == "unknown"
    print("  [PASS] test_health_status_enum")
    return True


def test_project_ci_health() -> bool:
    """ProjectCI health 计算."""
    from mg.dashboard import ProjectCI, HealthStatus
    # green
    p1 = ProjectCI(name="a", path=Path("/tmp"), overall_score=95)
    p1.compute_health()
    assert p1.health == HealthStatus.GREEN
    # yellow
    p2 = ProjectCI(name="b", path=Path("/tmp"), overall_score=85)
    p2.compute_health()
    assert p2.health == HealthStatus.YELLOW
    # red
    p3 = ProjectCI(name="c", path=Path("/tmp"), overall_score=70)
    p3.compute_health()
    assert p3.health == HealthStatus.RED
    # error -> UNKNOWN
    p4 = ProjectCI(name="d", path=Path("/tmp"), error="boom")
    p4.compute_health()
    assert p4.health == HealthStatus.UNKNOWN
    print("  [PASS] test_project_ci_health")
    return True


def test_load_project_ok() -> bool:
    """加载正常 ci_gate.json."""
    from mg.dashboard import load_project, HealthStatus
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump({
            "overall_score": 92,
            "overall_pass": True,
            "stages": [{"stage": "aegis", "passed": True, "score": 100}],
            "timestamp_ms": 1000,
        }, f)
        p = f.name
    proj = load_project("test", Path(p))
    assert proj.overall_score == 92
    assert proj.overall_pass is True
    assert proj.stage_count == 1
    assert proj.health == HealthStatus.GREEN
    assert proj.error == ""
    Path(p).unlink()
    print("  [PASS] test_load_project_ok")
    return True


def test_load_project_not_found() -> bool:
    """不存在的 ci_gate.json."""
    from mg.dashboard import load_project, HealthStatus
    proj = load_project("missing", Path("/tmp/not_exists_999.json"))
    assert proj.error != ""
    assert proj.health == HealthStatus.UNKNOWN
    print("  [PASS] test_load_project_not_found")
    return True


def test_load_project_corrupted() -> bool:
    """损坏的 JSON."""
    from mg.dashboard import load_project, HealthStatus
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        f.write("{not valid json")
        p = f.name
    proj = load_project("bad", Path(p))
    assert proj.error != ""
    assert proj.health == HealthStatus.UNKNOWN
    Path(p).unlink()
    print("  [PASS] test_load_project_corrupted")
    return True


def test_dashboard_summary_compute() -> bool:
    """DashboardSummary 统计."""
    from mg.dashboard import DashboardSummary, ProjectCI, HealthStatus
    s = DashboardSummary()
    s.projects = [
        ProjectCI(name="g1", path=Path("/x"), overall_score=95),
        ProjectCI(name="g2", path=Path("/x"), overall_score=91),
        ProjectCI(name="y1", path=Path("/x"), overall_score=85),
        ProjectCI(name="r1", path=Path("/x"), overall_score=70),
        ProjectCI(name="u1", path=Path("/x"), error="err"),
    ]
    for p in s.projects:
        p.compute_health()
    s.compute()
    assert s.total_projects == 5
    assert s.green_count == 2
    assert s.yellow_count == 1
    assert s.red_count == 1
    assert s.unknown_count == 1
    # avg 只算没 error 的
    assert s.avg_score == (95 + 91 + 85 + 70) / 4
    assert s.min_score == 70
    assert s.max_score == 95
    print("  [PASS] test_dashboard_summary_compute")
    return True


def test_load_dashboard_explicit() -> bool:
    """显式传 [name, path] 列表."""
    from mg.dashboard import load_dashboard
    files = []
    for i, score in enumerate([95, 85, 70]):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
            json.dump({
                "overall_score": score,
                "overall_pass": score >= 80,
                "stages": [],
                "timestamp_ms": 1000 + i,
            }, f)
            files.append(f.name)
    summary = load_dashboard([
        ("p1", Path(files[0])),
        ("p2", Path(files[1])),
        ("p3", Path(files[2])),
    ])
    assert summary.total_projects == 3
    assert summary.green_count == 1
    assert summary.yellow_count == 1
    assert summary.red_count == 1
    for f in files:
        Path(f).unlink()
    print("  [PASS] test_load_dashboard_explicit")
    return True


def test_discover_projects() -> bool:
    """rglob 自动发现项目."""
    from mg.dashboard import discover_projects
    with tempfile.TemporaryDirectory() as tmp:
        # 创建 3 个项目结构
        for name in ["alpha", "beta", "gamma"]:
            d = Path(tmp) / name / "outputs" / "qa_r3"
            d.mkdir(parents=True)
            (d / "ci_gate.json").write_text(json.dumps({
                "overall_score": 90, "overall_pass": True, "stages": [], "timestamp_ms": 0,
            }), encoding="utf-8")
        projs = discover_projects(Path(tmp))
        assert len(projs) == 3
        names = {p.name for p in projs}
        assert "alpha" in names
        assert "beta" in names
        assert "gamma" in names
    print("  [PASS] test_discover_projects")
    return True


def test_render_html_minimal() -> bool:
    """HTML 渲染最小 smoke."""
    from mg.dashboard import render_html, DashboardSummary, ProjectCI
    s = DashboardSummary()
    s.projects = [
        ProjectCI(name="demo", path=Path("/x"), overall_score=88, overall_pass=True, stage_count=4),
    ]
    s.projects[0].compute_health()
    s.compute()
    html = render_html(s)
    assert "<!DOCTYPE html>" in html
    assert "demo" in html
    assert "88" in html
    assert "80 threshold" in html
    assert "summary" in html.lower()
    print("  [PASS] test_render_html_minimal")
    return True


def test_render_html_empty() -> bool:
    """空 dashboard 不崩."""
    from mg.dashboard import render_html, DashboardSummary
    s = DashboardSummary()
    s.compute()
    html = render_html(s)
    assert "no projects" in html
    assert "0" in html  # total projects
    print("  [PASS] test_render_html_empty")
    return True


def test_render_html_all_states() -> bool:
    """覆盖所有 health 颜色."""
    from mg.dashboard import render_html, DashboardSummary, ProjectCI, HealthStatus
    s = DashboardSummary()
    s.projects = [
        ProjectCI(name="g", path=Path("/x"), overall_score=95),
        ProjectCI(name="y", path=Path("/x"), overall_score=85),
        ProjectCI(name="r", path=Path("/x"), overall_score=70),
        ProjectCI(name="u", path=Path("/x"), error="oops"),
    ]
    for p in s.projects:
        p.compute_health()
    s.compute()
    html = render_html(s)
    assert "#10b981" in html  # green
    assert "#f59e0b" in html  # yellow
    assert "#ef4444" in html  # red
    assert "#6b7280" in html  # unknown
    print("  [PASS] test_render_html_all_states")
    return True


def test_render_cross_alert_below_threshold() -> bool:
    """告警生成."""
    from mg.dashboard import render_cross_alert, DashboardSummary, ProjectCI
    s = DashboardSummary()
    s.projects = [
        ProjectCI(name="ok", path=Path("/x"), overall_score=95, overall_pass=True),
        ProjectCI(name="low", path=Path("/x"), overall_score=72, overall_pass=False),
        ProjectCI(name="err", path=Path("/x"), error="missing json"),
    ]
    for p in s.projects:
        p.compute_health()
    s.compute()
    alerts = render_cross_alert(s, threshold=80)
    assert len(alerts) == 2
    levels = {a["level"] for a in alerts}
    projs = {a["project"] for a in alerts}
    assert "warning" in levels  # 72 (>=70 <80) -> warning
    assert "critical" in levels  # err -> critical
    assert "low" in projs
    assert "err" in projs
    assert "ok" not in projs
    print("  [PASS] test_render_cross_alert_below_threshold")
    return True


def test_render_cross_alert_no_alert() -> bool:
    """全部 PASS 不告警."""
    from mg.dashboard import render_cross_alert, DashboardSummary, ProjectCI
    s = DashboardSummary()
    s.projects = [
        ProjectCI(name="a", path=Path("/x"), overall_score=95, overall_pass=True),
        ProjectCI(name="b", path=Path("/x"), overall_score=90, overall_pass=True),
    ]
    for p in s.projects:
        p.compute_health()
    s.compute()
    alerts = render_cross_alert(s, threshold=80)
    assert alerts == []
    print("  [PASS] test_render_cross_alert_no_alert")
    return True


def test_render_cross_alert_warning_level() -> bool:
    """70-80 区间为 warning."""
    from mg.dashboard import render_cross_alert, DashboardSummary, ProjectCI
    s = DashboardSummary()
    s.projects = [
        ProjectCI(name="m", path=Path("/x"), overall_score=75, overall_pass=False),
    ]
    s.projects[0].compute_health()
    s.compute()
    alerts = render_cross_alert(s, threshold=80)
    assert len(alerts) == 1
    assert alerts[0]["level"] == "warning"
    print("  [PASS] test_render_cross_alert_warning_level")
    return True


def test_to_dict_roundtrip() -> bool:
    """to_dict 完整输出."""
    from mg.dashboard import ProjectCI, DashboardSummary
    p = ProjectCI(
        name="x", path=Path("/y"),
        overall_score=88, overall_pass=True,
        stage_count=4,
        stage_results=[{"stage": "aegis", "score": 100, "passed": True}],
        timestamp_ms=1234567890,
    )
    p.compute_health()
    d = p.to_dict()
    assert d["name"] == "x"
    assert d["overall_score"] == 88
    assert d["health"] == "yellow"
    assert d["stage_count"] == 4
    assert len(d["stage_results"]) == 1
    # summary
    s = DashboardSummary(projects=[p])
    s.compute()
    sd = s.to_dict()
    assert sd["total_projects"] == 1
    assert sd["yellow_count"] == 1
    assert "timestamp_ms" in sd
    print("  [PASS] test_to_dict_roundtrip")
    return True


def test_render_html_includes_css() -> bool:
    """HTML 包含 CSS (style tag)."""
    from mg.dashboard import render_html, DashboardSummary
    s = DashboardSummary()
    s.compute()
    html = render_html(s)
    assert "<style>" in html
    assert "box-sizing" in html
    assert "background" in html
    print("  [PASS] test_render_html_includes_css")
    return True


def test_render_html_stages_with_fail() -> bool:
    """stage 失败的红色显示."""
    from mg.dashboard import render_html, DashboardSummary, ProjectCI
    s = DashboardSummary()
    p = ProjectCI(
        name="mixed", path=Path("/x"), overall_score=70,
        overall_pass=False, stage_count=2,
        stage_results=[
            {"stage": "aegis", "passed": True, "score": 100},
            {"stage": "bandit", "passed": False, "score": 50},
        ],
    )
    p.compute_health()
    s.projects = [p]
    s.compute()
    html = render_html(s)
    # 失败 stage 的灰色背景色 (无 passed)
    assert "aegis" in html
    assert "bandit" in html
    print("  [PASS] test_render_html_stages_with_fail")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W16 Dashboard Tests")
    print("=" * 60)
    tests = [
        test_health_status_enum,
        test_project_ci_health,
        test_load_project_ok,
        test_load_project_not_found,
        test_load_project_corrupted,
        test_dashboard_summary_compute,
        test_load_dashboard_explicit,
        test_discover_projects,
        test_render_html_minimal,
        test_render_html_empty,
        test_render_html_all_states,
        test_render_cross_alert_below_threshold,
        test_render_cross_alert_no_alert,
        test_render_cross_alert_warning_level,
        test_to_dict_roundtrip,
        test_render_html_includes_css,
        test_render_html_stages_with_fail,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
            else:
                failed += 1
                print(f"  [FAIL] {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"  [ERROR] {t.__name__}: {e}")
    print()
    if failed == 0:
        print(f"Total: {passed} tests")
        print("[OK] All Dashboard tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
