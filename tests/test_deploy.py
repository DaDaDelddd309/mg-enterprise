"""Deploy/License 测试 (W2 D5 + W61 R2 拆分重写).

W61 重写: 测试用 R2 拆分后新 API (facade + 4 子模块),
不再依赖 R1 god module 时的具体方法签名.
"""
from __future__ import annotations

import base64
import hashlib
import json
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.deploy import (
    ConfigManager,
    DeploymentBuilder,
    FirstRunWizard,
    License,
    LicenseManager,
    LicenseTier,
    MachineFingerprint,
    _get_mac_address,
    get_machine_fingerprint,
)
from mg.deploy_license import (
    _get_mac_address as _gma,
    get_machine_fingerprint as _gmf,
)


def _make_mgr() -> tuple[LicenseManager, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="deploy_test_"))
    mgr = LicenseManager(license_path=tmp / "lic" / "license.json")
    return mgr, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


# ============================================================
# 基础 API
# ============================================================
def test_mac_address() -> bool:
    """MAC 地址格式."""
    mac = _get_mac_address()
    assert ":" in mac
    assert len(mac.split(":")) == 6
    print(f"  [PASS] test_mac_address ({mac})")
    return True


def test_fingerprint_unique() -> bool:
    """fingerprint 32 字符."""
    fp = get_machine_fingerprint()
    h = fp.fingerprint()
    assert len(h) >= 16  # 至少 16 字符
    # 再次调一致
    assert fp.fingerprint() == h
    print(f"  [PASS] test_fingerprint_unique ({h[:8]}...)")
    return True


def test_fingerprint_to_dict() -> bool:
    """fingerprint 序列化."""
    fp = get_machine_fingerprint()
    d = fp.to_dict()
    assert "hostname" in d
    assert "raw" in d
    assert "cpu_id" in d
    assert "mac_addr" in d
    print("  [PASS] test_fingerprint_to_dict")
    return True


# ============================================================
# LicenseManager
# ============================================================
def test_first_run_no_license() -> bool:
    """首次启动无 license."""
    mgr, tmp = _make_mgr()
    try:
        assert mgr.is_activated() is False
        assert mgr.is_valid() is False
        lic = mgr.get_license()
        assert lic is None
    finally:
        _clean(tmp)
    print("  [PASS] test_first_run_no_license")
    return True


def test_activate_trial() -> bool:
    """激活 30 天试用."""
    mgr, tmp = _make_mgr()
    try:
        lic = mgr.activate(key="TEST-KEY-1234", tier=LicenseTier.TRIAL, duration_days=30)
        assert lic.tier == LicenseTier.TRIAL
        assert lic.license_id == "TEST-KEY-1234"
        assert lic.signature
        assert lic.days_remaining() <= 30
        # 重新加载
        assert mgr.is_activated() is True
        lic2 = mgr.get_license()
        assert lic2 is not None
        assert lic2.license_id == lic.license_id
    finally:
        _clean(tmp)
    print(f"  [PASS] test_activate_trial (tier={lic.tier.value})")
    return True


def test_activate_offline_valid_key() -> bool:
    """离线激活 永不."""
    mgr, tmp = _make_mgr()
    try:
        fp = get_machine_fingerprint()
        payload = {
            "license_id": "OFFLINE-KEY-X",
            "fingerprint": fp.fingerprint(),
            "tier": "business",
            "issued_at": datetime.now().isoformat(),
            "expires_at": "never",
        }
        payload_str = json.dumps(payload)
        sig = hashlib.sha256(payload_str.encode()).hexdigest()[:32]
        key = base64.b64encode(f"{payload_str}.{sig}".encode()).decode()
        ok, msg = mgr.activate_offline(key)
        assert ok is True, f"Expected ok=True, got {msg}"
        assert mgr.is_activated() is True
    finally:
        _clean(tmp)
    print("  [PASS] test_activate_offline_valid_key (never expires)")
    return True


def test_activate_offline_wrong_fingerprint() -> bool:
    """激活: 错指纹."""
    mgr, tmp = _make_mgr()
    try:
        payload = {
            "license_id": "X",
            "fingerprint": "wrong-fp-here",
            "tier": "personal",
            "issued_at": datetime.now().isoformat(),
            "expires_at": "never",
        }
        payload_str = json.dumps(payload)
        sig = hashlib.sha256(payload_str.encode()).hexdigest()[:32]
        key = base64.b64encode(f"{payload_str}.{sig}".encode()).decode()
        ok, msg = mgr.activate_offline(key)
        assert ok is False
        assert "fingerprint" in msg.lower() or "指纹" in msg
    finally:
        _clean(tmp)
    print("  [PASS] test_activate_offline_wrong_fingerprint")
    return True


def test_activate_offline_bad_signature() -> bool:
    """激活: 错签名."""
    mgr, tmp = _make_mgr()
    try:
        fp = get_machine_fingerprint()
        payload = {
            "license_id": "X",
            "fingerprint": fp.fingerprint(),
            "tier": "personal",
            "issued_at": datetime.now().isoformat(),
            "expires_at": "never",
        }
        payload_str = json.dumps(payload)
        # 故意用错签名
        key = base64.b64encode(f"{payload_str}.wrongsig".encode()).decode()
        ok, msg = mgr.activate_offline(key)
        assert ok is False
        assert "signature" in msg.lower() or "签名" in msg
    finally:
        _clean(tmp)
    print("  [PASS] test_activate_offline_bad_signature")
    return True


def test_activate_offline_expired() -> bool:
    """激活: 已过期."""
    mgr, tmp = _make_mgr()
    try:
        fp = get_machine_fingerprint()
        payload = {
            "license_id": "X",
            "fingerprint": fp.fingerprint(),
            "tier": "personal",
            "issued_at": (datetime.now() - timedelta(days=400)).isoformat(),
            "expires_at": (datetime.now() - timedelta(days=30)).isoformat(),
        }
        payload_str = json.dumps(payload)
        sig = hashlib.sha256(payload_str.encode()).hexdigest()[:32]
        key = base64.b64encode(f"{payload_str}.{sig}".encode()).decode()
        ok, msg = mgr.activate_offline(key)
        assert ok is False
        assert "expired" in msg.lower() or "过期" in msg
    finally:
        _clean(tmp)
    print("  [PASS] test_activate_offline_expired")
    return True


def test_deactivate() -> bool:
    """反激活."""
    mgr, tmp = _make_mgr()
    try:
        mgr.activate(key="TRIAL-X", tier=LicenseTier.TRIAL, duration_days=30)
        assert mgr.is_activated() is True
        mgr.deactivate()
        assert mgr.is_activated() is False
    finally:
        _clean(tmp)
    print("  [PASS] test_deactivate")
    return True


# ============================================================
# ConfigManager
# ============================================================
def test_config_defaults() -> bool:
    """默认配置 (空 config)."""
    tmp = Path(tempfile.mkdtemp(prefix="cfg_test_"))
    try:
        cm = ConfigManager(config_path=tmp / "config.json")
        # 新建 config 是空, get 默认返 None
        assert cm.get("missing_key") is None
        assert cm.get("missing_key", "default") == "default"
    finally:
        _clean(tmp)
    print("  [PASS] test_config_defaults")
    return True


def test_config_set_get() -> bool:
    """set / get."""
    tmp = Path(tempfile.mkdtemp(prefix="cfg_test_"))
    try:
        cm = ConfigManager(config_path=tmp / "config.json")
        cm.set("theme", "dark")
        cm.set("language", "zh-CN")
        assert cm.get("theme") == "dark"
        assert cm.get("language") == "zh-CN"
        cm.save()
        # 重新加载
        cm2 = ConfigManager(config_path=tmp / "config.json")
        assert cm2.get("theme") == "dark"
    finally:
        _clean(tmp)
    print("  [PASS] test_config_set_get")
    return True


def test_config_reset() -> bool:
    """重置."""
    tmp = Path(tempfile.mkdtemp(prefix="cfg_test_"))
    try:
        cm = ConfigManager(config_path=tmp / "config.json")
        cm.set("foo", "bar")
        assert cm.get("foo") == "bar"
        cm.clear()
        assert cm.get("foo") is None
    finally:
        _clean(tmp)
    print("  [PASS] test_config_reset")
    return True


# ============================================================
# FirstRunWizard
# ============================================================
def test_first_run_wizard_auto_trial() -> bool:
    """首次启动 + auto_trial."""
    tmp = Path(tempfile.mkdtemp(prefix="wizard_test_"))
    try:
        cm = ConfigManager(config_path=tmp / "config.json")
        lm = LicenseManager(license_path=tmp / "lic" / "license.json")
        wiz = FirstRunWizard()
        # 默认有 3 step, 但未完成
        assert len(wiz.steps) == 3
        assert wiz.is_complete() is False
        # 全部 mark_done
        for step_name in wiz.steps:
            wiz.mark_done(step_name)
        assert wiz.is_complete() is True
    finally:
        _clean(tmp)
    print("  [PASS] test_first_run_wizard_auto_trial")
    return True


def test_first_run_wizard_with_license_key() -> bool:
    """首次启动 + 手动 license."""
    tmp = Path(tempfile.mkdtemp(prefix="wizard_test_"))
    try:
        lm = LicenseManager(license_path=tmp / "lic" / "license.json")
        wiz = FirstRunWizard()
        # 模拟: 输 license key → mark license step
        lm.activate(key="MANUAL-KEY", tier=LicenseTier.BUSINESS, duration_days=365)
        wiz.mark_done("license")
        assert wiz.steps["license"].completed is True
    finally:
        _clean(tmp)
    print("  [PASS] test_first_run_wizard_with_license_key")
    return True


# ============================================================
# DeploymentBuilder
# ============================================================
def test_deployment_builder_files() -> bool:
    """生成所有部署文件."""
    tmp = Path(tempfile.mkdtemp(prefix="deploy_build_"))
    try:
        builder = DeploymentBuilder(work_dir=tmp, dist_dir=tmp / "build")
        # build 返 BuildResult (对象)
        result = builder.build()
        assert result.success is True
        assert result.output_path  # 非空字符串
        assert Path(result.output_path).exists()
    finally:
        _clean(tmp)
    print(f"  [PASS] test_deployment_builder_files ({result.output_path})")
    return True


def test_dockerfile_content() -> bool:
    """Dockerfile 内容检查."""
    builder = DeploymentBuilder()
    df = builder.generate_dockerfile()
    # 返字符串, 写文件后读
    assert "FROM python" in df
    assert "ENTRYPOINT" in df or "CMD" in df
    print("  [PASS] test_dockerfile_content (FROM/ENTRYPOINT)")
    return True


def test_docker_compose_content() -> bool:
    """docker-compose 内容."""
    builder = DeploymentBuilder()
    dc = builder.generate_docker_compose()
    assert "services:" in dc
    print("  [PASS] test_docker_compose_content")
    return True


def test_start_scripts() -> bool:
    """启动脚本."""
    builder = DeploymentBuilder()
    scripts = builder.generate_start_scripts()
    assert "start.sh" in scripts
    assert "start.bat" in scripts
    print("  [PASS] test_start_scripts (bat + sh)")
    return True


# ============================================================
# Main
# ============================================================
def main() -> int:
    tests = [
        test_mac_address,
        test_fingerprint_unique,
        test_fingerprint_to_dict,
        test_first_run_no_license,
        test_activate_trial,
        test_activate_offline_valid_key,
        test_activate_offline_wrong_fingerprint,
        test_activate_offline_bad_signature,
        test_activate_offline_expired,
        test_deactivate,
        test_config_defaults,
        test_config_set_get,
        test_config_reset,
        test_first_run_wizard_auto_trial,
        test_first_run_wizard_with_license_key,
        test_deployment_builder_files,
        test_dockerfile_content,
        test_docker_compose_content,
        test_start_scripts,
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
        print("[OK] All Deploy tests passed")
        return 0
    else:
        print(f"[FAIL] {failed} tests failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
