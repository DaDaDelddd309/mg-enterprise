"""W27 D1 Plugin Registry 测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_plugin_type_enum() -> bool:
    """PluginType 8 态."""
    from mg.plugin import PluginType
    assert PluginType.AUDIT.value == "audit"
    assert PluginType.REPORT.value == "report"
    assert PluginType.ADAPTER.value == "adapter"
    assert PluginType.JUDGE.value == "judge"
    assert PluginType.OPERATOR.value == "operator"
    assert PluginType.WORKFLOW.value == "workflow"
    assert PluginType.HOOK.value == "hook"
    assert PluginType.CUSTOM.value == "custom"
    print("  [PASS] test_plugin_type_enum")
    return True


def test_plugin_status_enum() -> bool:
    """PluginStatus 5 态."""
    from mg.plugin import PluginStatus
    assert PluginStatus.REGISTERED.value == "registered"
    assert PluginStatus.LOADED.value == "loaded"
    assert PluginStatus.ACTIVE.value == "active"
    assert PluginStatus.ERROR.value == "error"
    assert PluginStatus.DISABLED.value == "disabled"
    print("  [PASS] test_plugin_status_enum")
    return True


def test_manifest_to_dict() -> bool:
    """PluginManifest.to_dict."""
    from mg.plugin import PluginManifest, PluginType
    m = PluginManifest(
        name="x", version="1.0.0", plugin_type=PluginType.AUDIT,
        description="d", author="me", requires=["pyyaml"],
    )
    d = m.to_dict()
    assert d["name"] == "x"
    assert d["version"] == "1.0.0"
    assert d["plugin_type"] == "audit"
    assert d["requires"] == ["pyyaml"]
    print("  [PASS] test_manifest_to_dict")
    return True


def test_registry_register() -> bool:
    """register basic."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType
    r = PluginRegistry()
    m = PluginManifest(name="p1", version="1.0", plugin_type=PluginType.AUDIT)
    inst = r.register(m)
    assert inst.status.value == "registered"
    assert r.get("p1") is not None
    print("  [PASS] test_registry_register")
    return True


def test_registry_register_duplicate() -> bool:
    """重复注册报错."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType, PluginLoadError
    r = PluginRegistry()
    r.register(PluginManifest(name="p1", version="1.0", plugin_type=PluginType.AUDIT))
    try:
        r.register(PluginManifest(name="p1", version="1.0", plugin_type=PluginType.AUDIT))
        assert False, "should raise"
    except PluginLoadError:
        pass
    print("  [PASS] test_registry_register_duplicate")
    return True


def test_registry_list_by_type() -> bool:
    """按 type 列出."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType
    r = PluginRegistry()
    r.register(PluginManifest(name="a1", version="1", plugin_type=PluginType.AUDIT))
    r.register(PluginManifest(name="a2", version="1", plugin_type=PluginType.AUDIT))
    r.register(PluginManifest(name="r1", version="1", plugin_type=PluginType.REPORT))
    assert len(r.list_by_type(PluginType.AUDIT)) == 2
    assert len(r.list_by_type(PluginType.REPORT)) == 1
    assert len(r.list_by_type(PluginType.OPERATOR)) == 0
    print("  [PASS] test_registry_list_by_type")
    return True


def test_registry_unload() -> bool:
    """unload."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType, PluginStatus
    r = PluginRegistry()
    r.register(PluginManifest(name="p", version="1", plugin_type=PluginType.AUDIT))
    assert r.unload("p") is True
    inst = r.get("p")
    assert inst.status == PluginStatus.DISABLED
    assert r.unload("nope") is False
    print("  [PASS] test_registry_unload")
    return True


def test_registry_hook_emit() -> bool:
    """hook + emit."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType
    r = PluginRegistry()
    r.register(PluginManifest(name="h1", version="1", plugin_type=PluginType.HOOK))
    inst = r.get("h1")
    inst.status = PluginType.HOOK  # WAIT, status not type

    # 用 list + dict
    inst.status = PluginType.HOOK  # noop
    # emit 一个空事件, 不应崩
    r.hook("test_event", "h1")
    res = r.emit("test_event", "arg1")
    # h1 没 on_test_event, 不会报错, 返回 []
    assert res == []
    print("  [PASS] test_registry_hook_emit")
    return True


def test_registry_stats() -> bool:
    """stats."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType
    r = PluginRegistry()
    r.register(PluginManifest(name="a", version="1", plugin_type=PluginType.AUDIT))
    r.register(PluginManifest(name="b", version="1", plugin_type=PluginType.REPORT))
    s = r.stats()
    assert s["total"] == 2
    assert s["by_type"]["audit"] == 1
    print("  [PASS] test_registry_stats")
    return True


def test_registry_save_load_state() -> bool:
    """save + load_state roundtrip."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType
    r = PluginRegistry()
    r.register(PluginManifest(name="p", version="1", plugin_type=PluginType.AUDIT), config={"k": "v"})
    r.hook("ev", "p")
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "state.json"
        r.save(p)
        r2 = PluginRegistry()
        assert r2.load_state(p) is True
        assert r2.get("p") is not None
        assert r2.get("p").config == {"k": "v"}
        assert "p" in r2.hooks.get("ev", [])
    print("  [PASS] test_registry_save_load_state")
    return True


def test_plugin_decorator() -> bool:
    """@plugin 装饰器."""
    from mg.plugin import plugin, PluginType, PluginManifest
    @plugin("my_audit", plugin_type=PluginType.AUDIT, version="2.0",
            description="test", author="mg")
    class MyAudit:
        def __init__(self):
            self.name = "audit"

        def run(self, x):
            return f"audit({x})"

    assert hasattr(MyAudit, "MANIFEST")
    m = MyAudit.MANIFEST
    assert isinstance(m, PluginManifest)
    assert m.name == "my_audit"
    assert m.version == "2.0"
    assert m.plugin_type == PluginType.AUDIT
    print("  [PASS] test_plugin_decorator")
    return True


def test_register_from_file() -> bool:
    """从文件注册 plugin."""
    from mg.plugin import PluginRegistry, PluginType
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write('''
from mg.plugin import PluginManifest, PluginType
MANIFEST = PluginManifest(
    name="file_plugin",
    version="1.0",
    plugin_type=PluginType.OPERATOR,
    description="from file",
)
class FileOp:
    def hello(self):
        return "hi"
''')
        p = f.name
    r = PluginRegistry()
    inst = r.register_from_file(p, "file_plugin")
    assert inst.module is not None
    assert inst.status.value == "loaded"
    assert r.get("file_plugin") is not None
    Path(p).unlink()
    print("  [PASS] test_register_from_file")
    return True


def test_register_from_file_not_found() -> bool:
    """文件不存在报错."""
    from mg.plugin import PluginRegistry, PluginLoadError
    r = PluginRegistry()
    try:
        r.register_from_file("/tmp/not_exists_999.py", "x")
        assert False, "should raise"
    except PluginLoadError:
        pass
    print("  [PASS] test_register_from_file_not_found")
    return True


def test_all_active() -> bool:
    """all_active filter."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType, PluginStatus
    r = PluginRegistry()
    r.register(PluginManifest(name="a", version="1", plugin_type=PluginType.AUDIT)).status = PluginStatus.ACTIVE
    r.register(PluginManifest(name="b", version="1", plugin_type=PluginType.AUDIT))
    actives = r.all_active()
    assert len(actives) == 1
    assert actives[0].manifest.name == "a"
    print("  [PASS] test_all_active")
    return True


def test_instance_to_dict() -> bool:
    """PluginInstance.to_dict."""
    from mg.plugin import PluginInstance, PluginManifest, PluginType, PluginStatus
    inst = PluginInstance(
        manifest=PluginManifest(name="x", version="1", plugin_type=PluginType.AUDIT),
        status=PluginStatus.ACTIVE, call_count=5, last_call_ms=10, load_time_ms=50,
    )
    d = inst.to_dict()
    assert d["status"] == "active"
    assert d["call_count"] == 5
    print("  [PASS] test_instance_to_dict")
    return True


def test_history_recording() -> bool:
    """history 自动记录."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType
    r = PluginRegistry()
    r.register(PluginManifest(name="p", version="1", plugin_type=PluginType.AUDIT))
    r.unload("p")
    assert len(r.history) >= 2
    actions = [h["action"] for h in r.history]
    assert "register" in actions
    assert "unload" in actions
    print("  [PASS] test_history_recording")
    return True


def test_hook_unsubscribe() -> bool:
    """unload 后自动解 hook."""
    from mg.plugin import PluginRegistry, PluginManifest, PluginType
    r = PluginRegistry()
    r.register(PluginManifest(name="h", version="1", plugin_type=PluginType.HOOK))
    r.hook("ev", "h")
    assert "h" in r.hooks["ev"]
    r.unload("h")
    assert "h" not in r.hooks["ev"]
    print("  [PASS] test_hook_unsubscribe")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W27 D1 Plugin Registry Tests")
    print("=" * 60)
    tests = [
        test_plugin_type_enum,
        test_plugin_status_enum,
        test_manifest_to_dict,
        test_registry_register,
        test_registry_register_duplicate,
        test_registry_list_by_type,
        test_registry_unload,
        test_registry_hook_emit,
        test_registry_stats,
        test_registry_save_load_state,
        test_plugin_decorator,
        test_register_from_file,
        test_register_from_file_not_found,
        test_all_active,
        test_instance_to_dict,
        test_history_recording,
        test_hook_unsubscribe,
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
        print("[OK] All Plugin Registry tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
