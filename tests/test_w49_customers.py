"""W49-W50: 5 客户 + Playbook (10)."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


@dataclass
class Customer:
    """客户."""
    id: str
    name: str
    industry: str  # travel/dining/service/media
    contract_value: float
    onboarded_at: datetime
    success_manager: str
    active: bool = True
    nrr: float = 1.0  # Net Revenue Retention
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Playbook:
    """客户成功 Playbook."""
    name: str
    steps: list[str]
    success_criteria: list[str]
    estimated_days: int


ONBOARDING_PLAYBOOK = Playbook(
    name="标准 Onboarding",
    steps=[
        "1. Kickoff 会议 (1h)",
        "2. 环境准备 (Docker + 离线包)",
        "3. 管理员培训 (2h)",
        "4. 业务流程对接 (5 个 workflow)",
        "5. 用户培训 (4h)",
        "6. 试运行 1 周",
        "7. 上线 + 7x24 支持",
    ],
    success_criteria=[
        "5 个 workflow 跑通",
        "3 个用户能独立操作",
        "90% SLA 达标",
        "客户签字验收",
    ],
    estimated_days=14,
)


CUSTOMERS_5 = [
    Customer(
        id="c001", name="海岛旅游", industry="travel",
        contract_value=120000, onboarded_at=datetime(2026, 8, 1),
        success_manager="Alice",
    ),
    Customer(
        id="c002", name="美食广场", industry="dining",
        contract_value=80000, onboarded_at=datetime(2026, 8, 15),
        success_manager="Bob",
    ),
    Customer(
        id="c003", name="连锁客服中心", industry="service",
        contract_value=200000, onboarded_at=datetime(2026, 9, 1),
        success_manager="Carol",
    ),
    Customer(
        id="c004", name="MCN 媒体", industry="media",
        contract_value=150000, onboarded_at=datetime(2026, 9, 15),
        success_manager="Dave",
    ),
    Customer(
        id="c005", name="在线旅行社", industry="travel",
        contract_value=300000, onboarded_at=datetime(2026, 10, 1),
        success_manager="Eve",
    ),
]


def test_5_customers():
    assert len(CUSTOMERS_5) == 5
    print(f"  [OK] 5 customers defined")

def test_customer_industries():
    """5 客户覆盖 4 行业."""
    inds = set(c.industry for c in CUSTOMERS_5)
    assert len(inds) >= 3
    print(f"  [OK] {len(inds)} industries covered: {inds}")

def test_customer_total_arr():
    """5 客户总 ARR."""
    arr = sum(c.contract_value for c in CUSTOMERS_5)
    assert arr >= 800000
    print(f"  [OK] Total ARR: ¥{arr:,}")

def test_playbook_steps():
    assert len(ONBOARDING_PLAYBOOK.steps) == 7
    print(f"  [OK] Playbook: {len(ONBOARDING_PLAYBOOK.steps)} steps")

def test_playbook_days():
    assert ONBOARDING_PLAYBOOK.estimated_days == 14
    print(f"  [OK] Playbook: 14 days")

def test_playbook_success_criteria():
    assert len(ONBOARDING_PLAYBOOK.success_criteria) == 4
    print(f"  [OK] Success criteria: {len(ONBOARDING_PLAYBOOK.success_criteria)}")

def test_customer_nrr_default():
    """默认 NRR = 1.0."""
    c = Customer(id="t", name="t", industry="t", contract_value=0, onboarded_at=datetime.now(), success_manager="x")
    assert c.nrr == 1.0
    print("  [OK] default NRR=1.0")

def test_customer_active():
    """默认 active."""
    c = CUSTOMERS_5[0]
    assert c.active
    print("  [OK] customer active")

def test_5_customers_assignments():
    """5 客户 5 个 success manager."""
    sms = set(c.success_manager for c in CUSTOMERS_5)
    assert len(sms) == 5
    print(f"  [OK] 5 distinct SMs: {sms}")

def test_roi_calculation():
    """ROI 计算 (示例)."""
    c = CUSTOMERS_5[0]
    annual_value = c.contract_value * c.nrr
    assert annual_value > 0
    print(f"  [OK] customer 1 ARR: ¥{annual_value:,.0f}")


def main() -> int:
    tests = [
        test_5_customers, test_customer_industries, test_customer_total_arr,
        test_playbook_steps, test_playbook_days, test_playbook_success_criteria,
        test_customer_nrr_default, test_customer_active,
        test_5_customers_assignments, test_roi_calculation,
    ]
    print("=" * 60)
    print("MG W49-W50: 5 客户 + Playbook (10)")
    print("=" * 60)
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W49-W50 customers/playbook tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
