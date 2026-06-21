"""Pairing 测试 (W4 D3)."""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.pairing import (
    Device,
    PairCode,
    PairingManager,
    get_pairing,
)


def _make_mgr() -> tuple[PairingManager, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="pair_test_"))
    m = PairingManager(db_path=tmp / "pair.sqlite")
    return m, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


# ============================================================
# PairCode
# ============================================================


def test_pair_code_validity() -> bool:
    """PairCode 有效性."""
    now = time.time()
    # 有效
    pc = PairCode(
        code="123456",
        created_at=datetime.now().isoformat(),
        expires_at=datetime.fromtimestamp(now + 60).isoformat(),
    )
    assert pc.is_valid() is True
    # 过期
    pc2 = PairCode(
        code="123456",
        created_at="",
        expires_at=datetime.fromtimestamp(now - 60).isoformat(),
    )
    assert pc2.is_valid() is False
    assert pc2.is_expired() is True
    # used
    pc3 = PairCode(
        code="123456",
        created_at="",
        expires_at=datetime.fromtimestamp(now + 60).isoformat(),
        used=True,
    )
    assert pc3.is_valid() is False
    # 超 attempts
    pc4 = PairCode(
        code="123456",
        created_at="",
        expires_at=datetime.fromtimestamp(now + 60).isoformat(),
        attempts=5,
    )
    assert pc4.is_valid() is False
    print("  [PASS] test_pair_code_validity (4 cases)")
    return True


# ============================================================
# PairingManager
# ============================================================


def test_init_pair() -> bool:
    """初始化配对."""
    m, tmp = _make_mgr()
    try:
        r = m.init_pair(device_name="laptop-1")
        assert r["success"] is True
        assert r["code"]
        assert len(r["code"]) == 6
        assert r["code"].isdigit()
        assert r["expires_at"]
        assert r["ttl_minutes"] == 5
    finally:
        _clean(tmp)
    print("  [PASS] test_init_pair (6-digit code)")
    return True


def test_init_pair_6_digits() -> bool:
    """6 位数字码."""
    m, tmp = _make_mgr()
    try:
        for _ in range(10):
            r = m.init_pair()
            assert len(r["code"]) == 6
            assert r["code"].isdigit()
    finally:
        _clean(tmp)
    print("  [PASS] test_init_pair_6_digits (10 times)")
    return True


def test_claim_pair_success() -> bool:
    """配对成功."""
    m, tmp = _make_mgr()
    try:
        r1 = m.init_pair(device_name="server-laptop")
        code = r1["code"]
        r2 = m.claim_pair(code, device_name="client-mac", ip="192.168.1.5")
        assert r2["success"] is True
        assert r2["token"].startswith("mg-")
        assert r2["device_id"]
        assert r2["device_name"] == "client-mac"
        # 码已被用, 不能再用
        r3 = m.claim_pair(code)
        assert r3["success"] is False
        assert "used" in r3["error"]
    finally:
        _clean(tmp)
    print("  [PASS] test_claim_pair_success")
    return True


def test_claim_pair_invalid_code() -> bool:
    """无效配对码."""
    m, tmp = _make_mgr()
    try:
        r = m.claim_pair("999999")
        assert r["success"] is False
        assert "Invalid" in r["error"]
    finally:
        _clean(tmp)
    print("  [PASS] test_claim_pair_invalid_code")
    return True


def test_claim_pair_lockout() -> bool:
    """连续失败 3 次锁住."""
    m, tmp = _make_mgr()
    try:
        for _ in range(3):
            r = m.claim_pair("000000")
            assert r["success"] is False
        # 现在锁住
        assert m.is_locked() is True
        # 再试也锁
        r = m.claim_pair("111111")
        assert r["success"] is False
        assert "Locked" in r["error"]
    finally:
        _clean(tmp)
    print("  [PASS] test_claim_pair_lockout (3 fails -> lock)")
    return True


def test_init_pair_locked() -> bool:
    """锁住时不能 init."""
    m, tmp = _make_mgr()
    try:
        for _ in range(3):
            m.claim_pair("000000")
        r = m.init_pair()
        assert r["success"] is False
        assert "Too many" in r["error"] or "Try again" in r["error"]
    finally:
        _clean(tmp)
    print("  [PASS] test_init_pair_locked")
    return True


def test_list_devices() -> bool:
    """列出设备."""
    m, tmp = _make_mgr()
    try:
        assert len(m.list_devices()) == 0
        # 配对 2 个
        r1 = m.init_pair()
        m.claim_pair(r1["code"], device_name="d1")
        r2 = m.init_pair()
        m.claim_pair(r2["code"], device_name="d2")
        devices = m.list_devices()
        assert len(devices) == 2
        names = [d["name"] for d in devices]
        assert "d1" in names
        assert "d2" in names
    finally:
        _clean(tmp)
    print("  [PASS] test_list_devices (2 devices)")
    return True


def test_revoke_device() -> bool:
    """撤销设备."""
    m, tmp = _make_mgr()
    try:
        r1 = m.init_pair()
        r2 = m.claim_pair(r1["code"], device_name="to-revoke")
        device_id = r2["device_id"]
        token = r2["token"]
        # 撤销前 token 有效
        device = m.verify_token(token)
        assert device is not None
        # 撤销
        assert m.revoke_device(device_id) is True
        # 撤销后 token 无效
        device = m.verify_token(token)
        assert device is None
    finally:
        _clean(tmp)
    print("  [PASS] test_revoke_device")
    return True


def test_verify_token_update_last_seen() -> bool:
    """verify_token 更新 last_seen."""
    m, tmp = _make_mgr()
    try:
        r1 = m.init_pair()
        r2 = m.claim_pair(r1["code"], device_name="d")
        token = r2["token"]
        # 第一次 verify -> 设置 last_seen
        d1 = m.verify_token(token)
        assert d1 is not None
        # 第一次创建时 last_seen 为 None, verify 后才设
        ts1 = d1.last_seen
        assert ts1 is not None
        time.sleep(0.05)
        # 第二次 verify -> 更新
        d2 = m.verify_token(token)
        assert d2.last_seen is not None
        assert d2.last_seen > ts1
    finally:
        _clean(tmp)
    print("  [PASS] test_verify_token_update_last_seen")
    return True


def test_persistence() -> bool:
    """持久化."""
    tmp = Path(tempfile.mkdtemp(prefix="pair_persist_"))
    try:
        db = tmp / "pair.sqlite"
        m1 = PairingManager(db_path=db)
        r1 = m1.init_pair()
        m1.claim_pair(r1["code"], device_name="persist-d")
        del m1
        m2 = PairingManager(db_path=db)
        devices = m2.list_devices()
        assert len(devices) == 1
        assert devices[0]["name"] == "persist-d"
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    print("  [PASS] test_persistence")
    return True


# ============================================================
# Integration with Daemon
# ============================================================


def test_daemon_pair_endpoints() -> bool:
    """Daemon 集成 pair endpoint."""
    from fastapi.testclient import TestClient
    from mg.daemon import create_app
    app = create_app()
    with TestClient(app) as c:
        # init
        r = c.post("/v1/pair/init", json={"device_name": "server"})
        assert r.status_code == 200
        d = r.json()
        assert d["success"] is True
        code = d["code"]
        # claim
        r2 = c.post("/v1/pair/claim", json={"code": code, "device_name": "client"})
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["success"] is True
        token = d2["token"]
        # 用 token 列设备
        r3 = c.get("/v1/pair/devices", headers={"Authorization": f"Bearer {token}"})
        assert r3.status_code == 200
        devices = r3.json()["devices"]
        assert len(devices) >= 1
        # revoke
        device_id = d2["device_id"]
        r4 = c.delete(f"/v1/pair/devices/{device_id}", headers={"Authorization": f"Bearer {token}"})
        assert r4.status_code == 200
    print("  [PASS] test_daemon_pair_endpoints (4-step flow)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Pairing 测试 (W4 D3)")
    print("=" * 60)
    tests = [
        test_pair_code_validity,
        test_init_pair,
        test_init_pair_6_digits,
        test_claim_pair_success,
        test_claim_pair_invalid_code,
        test_claim_pair_lockout,
        test_init_pair_locked,
        test_list_devices,
        test_revoke_device,
        test_verify_token_update_last_seen,
        test_persistence,
        test_daemon_pair_endpoints,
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
        print("[OK] All Pairing tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
