"""Plan Mode 测试 (W2 D4)."""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.core.errors import OperatorError
from mg.plan_mode import (
    Decision,
    Plan,
    PlanMode,
    PlanStep,
    RiskLevel,
    _assess_risk,
)


def _make_pm(dry_run: bool = True) -> tuple[PlanMode, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="plan_test_"))
    pm = PlanMode(persist_db=tmp / "plans.sqlite", dry_run=dry_run)
    return pm, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


def test_assess_safe() -> bool:
    """SAFE 风险 (read)."""
    risk, rev, req = _assess_risk("file", {"action": "read", "path": "x.txt"})
    assert risk == RiskLevel.SAFE
    assert rev is True
    assert req is False
    print("  [PASS] test_assess_safe")
    return True


def test_assess_critical() -> bool:
    """CRITICAL 风险 (rm -rf)."""
    risk, rev, req = _assess_risk("shell", {"command": ["rm", "-rf", "/"]})
    assert risk == RiskLevel.CRITICAL
    assert rev is False
    assert req is True
    print("  [PASS] test_assess_critical (rm -rf)")
    return True


def test_assess_high() -> bool:
    """HIGH 风险 (del /s)."""
    risk, rev, req = _assess_risk("shell", {"command": ["del", "/s", "x"]})
    assert risk == RiskLevel.HIGH
    assert req is True
    print("  [PASS] test_assess_high (del /s)")
    return True


def test_assess_medium() -> bool:
    """MEDIUM 风险 (file write)."""
    risk, rev, req = _assess_risk("file", {"action": "write", "path": "x.txt"})
    assert risk == RiskLevel.MEDIUM
    assert req is True
    print("  [PASS] test_assess_medium (file write)")
    return True


def test_assess_unknown_defaults_safe() -> bool:
    """未知 operator -> default SAFE."""
    risk, rev, req = _assess_risk("custom_unknown", {"foo": "bar"})
    assert risk == RiskLevel.SAFE
    print("  [PASS] test_assess_unknown_defaults_safe")
    return True


def test_create_plan() -> bool:
    """创建 plan (auto-assess)."""
    pm, tmp = _make_pm()
    try:
        steps = [
            PlanStep(operator="file", params={"action": "read"}, description="读文件"),
            PlanStep(operator="shell", params={"command": ["rm", "-rf", "/"]}, description="危险操作"),
        ]
        plan = pm.create_plan(steps, name="test-plan")
        assert plan.id
        assert plan.steps[0].risk == RiskLevel.SAFE
        assert plan.steps[1].risk == RiskLevel.CRITICAL
        # max risk = CRITICAL, 不 auto-approve
        assert plan.auto_approve is False
        assert plan.decision == Decision.PENDING
    finally:
        _clean(tmp)
    print("  [PASS] test_create_plan (auto-assess)")
    return True


def test_create_plan_all_safe_auto_approve() -> bool:
    """全 SAFE -> auto approve."""
    pm, tmp = _make_pm()
    try:
        steps = [
            PlanStep(operator="file", params={"action": "read"}),
            PlanStep(operator="websearch", params={"query": "x"}),
            PlanStep(operator="llm", params={"prompt": "hi"}),
        ]
        plan = pm.create_plan(steps)
        assert plan.auto_approve is True
        assert plan.decision == Decision.APPROVE
        assert plan.decided_by == "auto"
    finally:
        _clean(tmp)
    print("  [PASS] test_create_plan_all_safe_auto_approve")
    return True


def test_review_plan() -> bool:
    """review plan 详情."""
    pm, tmp = _make_pm()
    try:
        plan = pm.create_plan([PlanStep(operator="file", params={"action": "read"})])
        r = pm.review(plan.id)
        assert r["id"] == plan.id
        assert r["step_count"] == 1
        assert r["max_risk"] == "safe"
        # 找不存在的
        r2 = pm.review("nonexistent")
        assert "error" in r2
    finally:
        _clean(tmp)
    print("  [PASS] test_review_plan")
    return True


def test_decide_approve_reject() -> bool:
    """decide (approve / reject)."""
    pm, tmp = _make_pm()
    try:
        plan = pm.create_plan([PlanStep(operator="shell", params={"command": ["rm", "-rf"]})])
        # 拒绝
        r = pm.decide(plan.id, "reject", reason="太危险")
        assert r.success
        assert r.data["decision"] == "reject"
        assert r.data["decision_reason"] == "太危险"
        # 重新 decide
        plan2 = pm.create_plan([PlanStep(operator="shell", params={"command": ["rm", "-rf"]})])
        r2 = pm.decide(plan2.id, "approve", decided_by="user")
        assert r2.success
        assert r2.data["decision"] == "approve"
        # 无效决策
        r3 = pm.decide(plan2.id, "invalid")
        assert not r3.success
    finally:
        _clean(tmp)
    print("  [PASS] test_decide_approve_reject (3 cases)")
    return True


def test_execute_dry_run() -> bool:
    """execute dry-run 不真执行."""
    pm, tmp = _make_pm(dry_run=True)
    try:
        plan = pm.create_plan([
            PlanStep(operator="file", params={"action": "read", "path": "x.txt"}),
        ])
        r = pm.execute(plan.id)
        assert r.success
        assert r.data["results"][0]["dry_run"] is True
        assert "DRY-RUN" in r.data["results"][0]["result"]
    finally:
        _clean(tmp)
    print("  [PASS] test_execute_dry_run")
    return True


def test_execute_not_approved() -> bool:
    """未 approve 不能执行."""
    pm, tmp = _make_pm(dry_run=True)
    try:
        plan = pm.create_plan([PlanStep(operator="shell", params={"command": ["rm", "-rf"]})])
        # 未 decide
        r = pm.execute(plan.id)
        assert not r.success
        assert "not approved" in r.error.lower() or "decision" in r.error.lower()
    finally:
        _clean(tmp)
    print("  [PASS] test_execute_not_approved")
    return True


def test_execute_force() -> bool:
    """force=True 跳过 approval."""
    pm, tmp = _make_pm(dry_run=True)
    try:
        plan = pm.create_plan([PlanStep(operator="shell", params={"command": ["rm", "-rf"]})])
        r = pm.execute(plan.id, force=True)
        assert r.success
    finally:
        _clean(tmp)
    print("  [PASS] test_execute_force")
    return True


def test_list_plans() -> bool:
    """列出 plans."""
    pm, tmp = _make_pm()
    try:
        pm.create_plan([PlanStep(operator="file", params={"action": "read"})], name="p1")
        pm.create_plan([PlanStep(operator="shell", params={"command": ["rm"]})], name="p2")
        r = pm.list_plans()
        assert r.success
        assert r.data["plans"] and len(r.data["plans"]) >= 2
        # 只列 PENDING
        r2 = pm.list_plans(decision="pending")
        assert r2.success
    finally:
        _clean(tmp)
    print("  [PASS] test_list_plans (2 plans)")
    return True


def test_persistence() -> bool:
    """plan 持久化."""
    tmp = Path(tempfile.mkdtemp(prefix="plan_persist_"))
    try:
        db = tmp / "plans.sqlite"
        pm1 = PlanMode(persist_db=db, dry_run=True)
        plan = pm1.create_plan([PlanStep(operator="file", params={"action": "read"})], name="persist-test")
        del pm1
        pm2 = PlanMode(persist_db=db, dry_run=True)
        r = pm2.review(plan.id)
        assert r["name"] == "persist-test"
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    print("  [PASS] test_persistence")
    return True


def test_assess_pure() -> bool:
    """纯 assess API (不创建 plan)."""
    pm, tmp = _make_pm()
    try:
        r = pm.assess("shell", {"command": ["rm", "-rf", "/"]})
        assert r["risk"] == "critical"
        assert r["requires_approval"] is True
        r2 = pm.assess("file", {"action": "read"})
        assert r2["risk"] == "safe"
        assert r2["requires_approval"] is False
    finally:
        _clean(tmp)
    print("  [PASS] test_assess_pure")
    return True


def test_step_to_dict() -> bool:
    """PlanStep 序列化."""
    step = PlanStep(
        operator="shell", params={"command": ["ls"]},
        description="list", risk=RiskLevel.SAFE, eta_sec=1.5,
    )
    d = step.to_dict()
    assert d["operator"] == "shell"
    assert d["risk"] == "safe"
    assert d["eta_sec"] == 1.5
    print("  [PASS] test_step_to_dict")
    return True


def test_plan_to_dict() -> bool:
    """Plan 序列化."""
    plan = Plan(
        id="abc", name="x", steps=[
            PlanStep(operator="file", params={}, risk=RiskLevel.MEDIUM),
        ],
    )
    d = plan.to_dict()
    assert d["id"] == "abc"
    assert d["max_risk"] == "medium"
    assert d["step_count"] == 1
    print("  [PASS] test_plan_to_dict")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Plan Mode 测试 (W2 D4)")
    print("=" * 60)
    tests = [
        test_assess_safe,
        test_assess_critical,
        test_assess_high,
        test_assess_medium,
        test_assess_unknown_defaults_safe,
        test_create_plan,
        test_create_plan_all_safe_auto_approve,
        test_review_plan,
        test_decide_approve_reject,
        test_execute_dry_run,
        test_execute_not_approved,
        test_execute_force,
        test_list_plans,
        test_persistence,
        test_assess_pure,
        test_step_to_dict,
        test_plan_to_dict,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All Plan Mode tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
