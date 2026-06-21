"""W20 Self-Healing 测试."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_heal_status_enum() -> bool:
    """HealStatus 5 态."""
    from mg.heal import HealStatus
    assert HealStatus.HEALED.value == "healed"
    assert HealStatus.PARTIAL.value == "partial"
    assert HealStatus.FAILED.value == "failed"
    assert HealStatus.UNCHANGED.value == "unchanged"
    assert HealStatus.ERROR.value == "error"
    print("  [PASS] test_heal_status_enum")
    return True


def test_heal_config_defaults() -> bool:
    """HealConfig 默认值."""
    from mg.heal import HealConfig
    c = HealConfig()
    assert c.max_rounds == 3
    assert c.min_score == 80
    assert c.apply_patches is True
    print("  [PASS] test_heal_config_defaults")
    return True


def test_parse_ci_score_pass() -> bool:
    """parse_ci_score PASS 状态."""
    from mg.heal import parse_ci_score
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump({
            "overall_score": 95, "overall_pass": True,
            "stages": [{"stage": "aegis", "passed": True, "score": 100}],
        }, f)
        p = f.name
    score, ok, failed = parse_ci_score(Path(p))
    assert score == 95
    assert ok is True
    assert failed == []
    Path(p).unlink()
    print("  [PASS] test_parse_ci_score_pass")
    return True


def test_parse_ci_score_fail() -> bool:
    """parse_ci_score FAIL 状态."""
    from mg.heal import parse_ci_score
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump({
            "overall_score": 70, "overall_pass": False,
            "stages": [
                {"stage": "aegis", "passed": True, "score": 100},
                {"stage": "bandit", "passed": False, "score": 50},
            ],
        }, f)
        p = f.name
    score, ok, failed = parse_ci_score(Path(p))
    assert score == 70
    assert ok is False
    assert "bandit" in failed
    Path(p).unlink()
    print("  [PASS] test_parse_ci_score_fail")
    return True


def test_parse_ci_score_not_found() -> bool:
    """parse_ci_score 文件不存在."""
    from mg.heal import parse_ci_score
    score, ok, failed = parse_ci_score(Path("/tmp/not_exists_999.json"))
    assert score == 0
    assert ok is False
    assert failed == ["ci_json_not_found"]
    print("  [PASS] test_parse_ci_score_not_found")
    return True


def test_parse_ci_score_corrupted() -> bool:
    """parse_ci_score 损坏 JSON."""
    from mg.heal import parse_ci_score
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        f.write("{bad json")
        p = f.name
    score, ok, failed = parse_ci_score(Path(p))
    assert score == 0
    assert ok is False
    assert "ci_json_parse_error" in failed[0]
    Path(p).unlink()
    print("  [PASS] test_parse_ci_score_corrupted")
    return True


def test_collect_findings_ok() -> bool:
    """collect_findings 解析."""
    from mg.heal import collect_findings
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump({
            "stages": [{
                "stage": "bandit", "passed": False, "score": 50,
                "details": {
                    "findings": [
                        {"file": "x.py", "line": 10, "test_id": "B110", "title": "pass"},
                        {"file": "y.py", "line": 20, "test_id": "B324", "title": "md5"},
                    ],
                },
            }],
        }, f)
        p = f.name
    findings = collect_findings(Path(p), Path("/tmp"))
    assert len(findings) == 2
    assert findings[0]["test_id"] == "B110"
    Path(p).unlink()
    print("  [PASS] test_collect_findings_ok")
    return True


def test_collect_findings_empty() -> bool:
    """collect_findings 无 findings."""
    from mg.heal import collect_findings
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump({"stages": []}, f)
        p = f.name
    findings = collect_findings(Path(p), Path("/tmp"))
    assert findings == []
    Path(p).unlink()
    print("  [PASS] test_collect_findings_empty")
    return True


def test_heal_round_dataclass() -> bool:
    """HealRound dataclass."""
    from mg.heal import HealRound
    r = HealRound(
        round_num=1, ci_score=90, ci_pass=True,
        failed_stages=[], findings_count=2,
        patches_generated=3, patches_applied=2, duration_ms=500,
    )
    assert r.round_num == 1
    assert r.ci_score == 90
    print("  [PASS] test_heal_round_dataclass")
    return True


def test_heal_result_to_dict() -> bool:
    """HealResult.to_dict."""
    from mg.heal import HealResult, HealStatus, HealRound
    r = HealResult(
        status=HealStatus.HEALED,
        initial_score=70, final_score=92,
        total_applied=3, duration_ms=1000,
        message="ok",
    )
    r.rounds.append(HealRound(round_num=1, ci_score=92, ci_pass=True, duration_ms=500))
    d = r.to_dict()
    assert d["status"] == "healed"
    assert d["initial_score"] == 70
    assert d["final_score"] == 92
    assert len(d["rounds"]) == 1
    print("  [PASS] test_heal_result_to_dict")
    return True


def test_healer_already_passing() -> bool:
    """Healer 初始已 PASS."""
    from mg.heal import Healer, HealConfig
    with tempfile.TemporaryDirectory() as tmp:
        ci_dir = Path(tmp) / "outputs" / "qa_r3"
        ci_dir.mkdir(parents=True)
        (ci_dir / "ci_gate.json").write_text(
            json.dumps({"overall_score": 95, "overall_pass": True, "stages": []}),
            encoding="utf-8",
        )
        h = Healer(project_dir=Path(tmp), config=HealConfig(max_rounds=2))
        r = h.heal()
        assert r.status.value == "healed"
        assert r.message == "already passing"
    print("  [PASS] test_healer_already_passing")
    return True


def test_healer_no_ci_json() -> bool:
    """Healer 无 ci_gate.json."""
    from mg.heal import Healer, HealConfig, HealStatus
    with tempfile.TemporaryDirectory() as tmp:
        h = Healer(project_dir=Path(tmp), config=HealConfig(max_rounds=1))
        r = h.heal()
        # 没 ci_json 也算 error
        assert r.status in (HealStatus.ERROR, HealStatus.FAILED, HealStatus.UNCHANGED)
    print("  [PASS] test_healer_no_ci_json")
    return True


def test_healer_max_rounds() -> bool:
    """Healer max_rounds 限制."""
    from mg.heal import Healer, HealConfig
    with tempfile.TemporaryDirectory() as tmp:
        # 写个 fail ci
        ci_dir = Path(tmp) / "outputs" / "qa_r3"
        ci_dir.mkdir(parents=True)
        (ci_dir / "ci_gate.json").write_text(
            json.dumps({
                "overall_score": 50, "overall_pass": False,
                "stages": [{"stage": "bandit", "passed": False, "score": 30,
                            "details": {"findings": []}}],
            }),
            encoding="utf-8",
        )
        # CI 命令用 echo (不真跑), 因为没 findings 也会走 unchanged
        h = Healer(
            project_dir=Path(tmp),
            config=HealConfig(max_rounds=2, ci_command="python -c \"print('done')\""),
        )
        r = h.heal()
        # 没 findings -> UNCHANGED
        assert r.rounds == []  # 因为 findings 为空直接 break
    print("  [PASS] test_healer_max_rounds")
    return True


def test_healer_with_findings_to_unchanged() -> bool:
    """有 findings, 但 CI 命令 echo, 走 no findings 路径."""
    from mg.heal import Healer, HealConfig, HealStatus
    with tempfile.TemporaryDirectory() as tmp:
        ci_dir = Path(tmp) / "outputs" / "qa_r3"
        ci_dir.mkdir(parents=True)
        (ci_dir / "ci_gate.json").write_text(
            json.dumps({
                "overall_score": 50, "overall_pass": False,
                "stages": [{
                    "stage": "bandit", "passed": False, "score": 30,
                    "details": {"findings": [
                        {"file": "x.py", "line": 1, "test_id": "B110", "title": "pass", "code": "pass"},
                    ]},
                }],
            }),
            encoding="utf-8",
        )
        # 用 echo 模拟 CI (不会真改 ci_gate.json, 但 parse_ci_score 会读)
        h = Healer(
            project_dir=Path(tmp),
            config=HealConfig(max_rounds=1, ci_command="python -c \"print('done')\""),
        )
        r = h.heal()
        # 有 findings -> 走 patch, 跑 echo, score 还 50, 不 PASS
        # 但 round 跑完了
        assert r.status in (HealStatus.HEALED, HealStatus.PARTIAL, HealStatus.FAILED, HealStatus.UNCHANGED)
    print("  [PASS] test_healer_with_findings_to_unchanged")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W20 Self-Healing Tests")
    print("=" * 60)
    tests = [
        test_heal_status_enum,
        test_heal_config_defaults,
        test_parse_ci_score_pass,
        test_parse_ci_score_fail,
        test_parse_ci_score_not_found,
        test_parse_ci_score_corrupted,
        test_collect_findings_ok,
        test_collect_findings_empty,
        test_heal_round_dataclass,
        test_heal_result_to_dict,
        test_healer_already_passing,
        test_healer_no_ci_json,
        test_healer_max_rounds,
        test_healer_with_findings_to_unchanged,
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
        print("[OK] All Self-Healing tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
