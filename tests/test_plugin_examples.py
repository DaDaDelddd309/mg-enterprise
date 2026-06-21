"""W28 Plugin Examples 集成测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_plugin_audit_security_load() -> bool:
    """AuditSecurity 插件能加载."""
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "audit_security.py"
    try:
        inst = r.register_from_file(p, "audit_security")
    except Exception as e:
        print(f"  register failed: {type(e).__name__}: {e}")
        raise
    assert inst.manifest.name == "audit_security"
    assert inst.manifest.plugin_type.value == "audit"
    print("  [PASS] test_plugin_audit_security_load")
    return True


def test_plugin_audit_security_run() -> bool:
    """AuditSecurity 实际跑."""
    from mg.plugin import PluginRegistry, PluginType
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "audit_security.py"
    r.register_from_file(p, "audit_security")
    inst = r.load("audit_security").instance  # actual class instance
    findings = inst.audit('password = "secret123"', target="x.py")
    assert len(findings) >= 1
    assert any(f.rule_id == "PLG-S001" for f in findings)
    print("  [PASS] test_plugin_audit_security_run")
    return True


def test_plugin_audit_security_no_match() -> bool:
    """干净代码无 finding."""
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "audit_security.py"
    r.register_from_file(p, "audit_security")
    inst = r.load("audit_security").instance
    findings = inst.audit('x = 1\nprint("hi")\n', target="x.py")
    assert findings == []
    print("  [PASS] test_plugin_audit_security_no_match")
    return True


def test_plugin_audit_security_eval() -> bool:
    """检测 eval/exec."""
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "audit_security.py"
    r.register_from_file(p, "audit_security")
    inst = r.load("audit_security").instance
    findings = inst.audit('result = eval(input())\n', target="x.py")
    assert any(f.rule_id == "PLG-S003" for f in findings)
    print("  [PASS] test_plugin_audit_security_eval")
    return True


def test_plugin_report_audit_load() -> bool:
    """ReportAudit 加载."""
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "report_audit.py"
    inst = r.register_from_file(p, "report_audit")
    assert inst.manifest.plugin_type.value == "report"
    print("  [PASS] test_plugin_report_audit_load")
    return True


def test_plugin_report_audit_generate_md() -> bool:
    """ReportAudit 出 MD."""
    from mg.plugin import PluginRegistry
    from mg.audit import AuditFinding, AuditLevel, AuditCategory
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "report_audit.py"
    r.register_from_file(p, "report_audit")
    inst = r.load("report_audit").instance
    findings = [
        AuditFinding(rule_id="X1", level=AuditLevel.ERROR, category=AuditCategory.SECURITY,
                     title="bad", detail="detail x", target="x.py"),
    ]
    md = inst.generate(findings, target="x.py", fmt="md")
    # 写出来到 file 方便排查
    Path("D:/MG_MGX/outputs/_last_report.md").parent.mkdir(parents=True, exist_ok=True)
    Path("D:/MG_MGX/outputs/_last_report.md").write_text(md, encoding="utf-8")
    assert "# Audit Report: x.py" in md, f"missing title. md={md[:300]}"
    assert "bad" in md, f"missing bad. md={md[:300]}"
    print("  [PASS] test_plugin_report_audit_generate_md")
    return True


def test_plugin_report_audit_generate_json() -> bool:
    """ReportAudit 出 JSON."""
    from mg.plugin import PluginRegistry
    from mg.audit import AuditFinding, AuditLevel, AuditCategory
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "report_audit.py"
    r.register_from_file(p, "report_audit")
    inst = r.load("report_audit").instance
    findings = [
        AuditFinding(rule_id="X1", level=AuditLevel.WARN, category=AuditCategory.QUALITY,
                     title="t", target="x"),
    ]
    out = inst.generate(findings, target="x", fmt="json")
    import json
    data = json.loads(out)
    assert data["title"] == "Audit Report: x"
    print("  [PASS] test_plugin_report_audit_generate_json")
    return True


def test_plugin_ocr_adapter_load() -> bool:
    """OCR adapter 加载."""
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "ocr_adapter.py"
    inst = r.register_from_file(p, "ocr_mock")
    assert inst.manifest.plugin_type.value == "adapter"
    print("  [PASS] test_plugin_ocr_adapter_load")
    return True


def test_plugin_ocr_adapter_call() -> bool:
    """OCR adapter 调用."""
    from mg.plugin import PluginRegistry
    from mg.adapter import AdapterBus, AdapterRequest, AdapterCapability
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "ocr_adapter.py"
    r.register_from_file(p, "ocr_mock")
    inst = r.load("ocr_mock").instance
    # 用 adapter bus
    bus = AdapterBus()
    bus.register(inst)
    resp = bus.call(AdapterRequest(
        capability=AdapterCapability.OCR,
        payload={"image_path": "test.png"},
    ))
    assert resp.ok
    assert "Mock OCR" in resp.data["text"]
    print("  [PASS] test_plugin_ocr_adapter_call")
    return True


def test_plugin_ocr_adapter_no_image() -> bool:
    """OCR 无 image_path 报错."""
    from mg.plugin import PluginRegistry
    from mg.adapter import AdapterBus, AdapterRequest, AdapterCapability
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "ocr_adapter.py"
    r.register_from_file(p, "ocr_mock")
    inst = r.load("ocr_mock").instance
    bus = AdapterBus()
    bus.register(inst)
    resp = bus.call(AdapterRequest(
        capability=AdapterCapability.OCR,
        payload={},
    ))
    assert not resp.ok
    assert "image_path" in resp.error
    print("  [PASS] test_plugin_ocr_adapter_no_image")
    return True


def test_plugin_lifecycle() -> bool:
    """完整生命周期: register -> load -> call -> unload."""
    from mg.plugin import PluginRegistry, PluginStatus
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "audit_security.py"
    r.register_from_file(p, "audit_security")
    inst = r.get("audit_security")
    assert inst.status == PluginStatus.LOADED
    inst = r.load("audit_security")
    assert inst.status == PluginStatus.ACTIVE
    assert r.unload("audit_security") is True
    inst = r.get("audit_security")
    assert inst.status == PluginStatus.DISABLED
    print("  [PASS] test_plugin_lifecycle")
    return True


def test_three_plugins_coexist() -> bool:
    """3 个插件同时注册."""
    from mg.plugin import PluginRegistry, PluginType
    r = PluginRegistry()
    for name, p in [
        ("audit_security", "audit_security.py"),
        ("report_audit", "report_audit.py"),
        ("ocr_mock", "ocr_adapter.py"),
    ]:
        path = ROOT / "plugins" / "examples" / p
        r.register_from_file(path, name)
    assert r.stats()["total"] == 3
    types = r.stats()["by_type"]
    assert types["audit"] == 1
    assert types["report"] == 1
    assert types["adapter"] == 1
    print("  [PASS] test_three_plugins_coexist")
    return True


def test_hot_reload() -> bool:
    """hot reload."""
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "audit_security.py"
    r.register_from_file(p, "audit_security")
    r.load("audit_security")
    # 不需要 unload, reload 内部先 unload
    inst = r.reload("audit_security")
    assert inst.status.value == "active"
    print("  [PASS] test_hot_reload")
    return True


def test_plugin_save_load_state() -> bool:
    """保存 + 重启恢复."""
    from mg.plugin import PluginRegistry
    r = PluginRegistry()
    p = ROOT / "plugins" / "examples" / "audit_security.py"
    r.register_from_file(p, "audit_security", config={"k": "v"})
    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        r.save(state_path)
        r2 = PluginRegistry()
        assert r2.load_state(state_path) is True
        assert r2.get("audit_security") is not None
        assert r2.get("audit_security").config == {"k": "v"}
    print("  [PASS] test_plugin_save_load_state")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W28 Plugin Examples Tests")
    print("=" * 60)
    tests = [
        test_plugin_audit_security_load,
        test_plugin_audit_security_run,
        test_plugin_audit_security_no_match,
        test_plugin_audit_security_eval,
        test_plugin_report_audit_load,
        test_plugin_report_audit_generate_md,
        test_plugin_report_audit_generate_json,
        test_plugin_ocr_adapter_load,
        test_plugin_ocr_adapter_call,
        test_plugin_ocr_adapter_no_image,
        test_plugin_lifecycle,
        test_three_plugins_coexist,
        test_hot_reload,
        test_plugin_save_load_state,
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
        print("[OK] All Plugin Examples tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
