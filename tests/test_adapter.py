"""W27 D4 Adapter Bus 测试."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_capability_enum() -> bool:
    """AdapterCapability 10 态."""
    from mg.adapter import AdapterCapability
    assert AdapterCapability.OCR.value == "ocr"
    assert AdapterCapability.FACE.value == "face"
    assert AdapterCapability.VIDEO.value == "video"
    assert AdapterCapability.SKYNET.value == "skynet"
    assert AdapterCapability.FINGERPRINT.value == "fingerprint"
    assert AdapterCapability.VOICEPRINT.value == "voiceprint"
    assert AdapterCapability.PLATE.value == "plate"
    assert AdapterCapability.OBJECT.value == "object"
    assert AdapterCapability.DOCUMENT.value == "document"
    assert AdapterCapability.CUSTOM.value == "custom"
    print("  [PASS] test_capability_enum")
    return True


def test_request_to_dict() -> bool:
    """AdapterRequest.to_dict."""
    from mg.adapter import AdapterRequest, AdapterCapability
    r = AdapterRequest(capability=AdapterCapability.OCR, payload={"img": "x"},
                       timeout_ms=5000, request_id="r1")
    d = r.to_dict()
    assert d["capability"] == "ocr"
    assert d["payload"] == {"img": "x"}
    assert d["timeout_ms"] == 5000
    assert d["request_id"] == "r1"
    print("  [PASS] test_request_to_dict")
    return True


def test_response_to_dict() -> bool:
    """AdapterResponse.to_dict."""
    from mg.adapter import AdapterResponse
    r = AdapterResponse(ok=True, data={"x": 1}, error="", adapter_name="a",
                       duration_ms=100, request_id="r1")
    d = r.to_dict()
    assert d["ok"] is True
    assert d["adapter_name"] == "a"
    print("  [PASS] test_response_to_dict")
    return True


def test_register_adapter() -> bool:
    """register adapter."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability
    class MyAdapter(Adapter):
        name = "my"
        capabilities = [AdapterCapability.OCR]

    bus = AdapterBus()
    bus.register(MyAdapter())
    assert "my" in bus.adapters
    assert "my" in bus.adapters_for(AdapterCapability.OCR)
    print("  [PASS] test_register_adapter")
    return True


def test_unregister_adapter() -> bool:
    """unregister."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability
    class A(Adapter):
        name = "a"
        capabilities = [AdapterCapability.FACE]
    bus = AdapterBus()
    bus.register(A())
    assert bus.unregister("a") is True
    assert "a" not in bus.adapters
    assert bus.unregister("nope") is False
    print("  [PASS] test_unregister_adapter")
    return True


def test_call_basic() -> bool:
    """call basic."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability, AdapterRequest, AdapterResponse
    class OcrAdapter(Adapter):
        name = "ocr1"
        capabilities = [AdapterCapability.OCR]
        def handle(self, req):
            return AdapterResponse(ok=True, data={"text": "hello"})

    bus = AdapterBus()
    bus.register(OcrAdapter())
    req = AdapterRequest(capability=AdapterCapability.OCR, payload={"img": "x"})
    resp = bus.call(req)
    assert resp.ok
    assert resp.data["text"] == "hello"
    assert resp.adapter_name == "ocr1"
    print("  [PASS] test_call_basic")
    return True


def test_call_no_adapter() -> bool:
    """无 adapter -> 失败."""
    from mg.adapter import AdapterBus, AdapterRequest, AdapterCapability
    bus = AdapterBus()
    req = AdapterRequest(capability=AdapterCapability.OCR)
    resp = bus.call(req)
    assert resp.ok is False
    assert "no adapter" in resp.error
    print("  [PASS] test_call_no_adapter")
    return True


def test_call_fallback() -> bool:
    """fallback - 第一个失败, 第二个成功."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability, AdapterRequest, AdapterResponse
    class A1(Adapter):
        name = "a1"
        capabilities = [AdapterCapability.OCR]
        def handle(self, req):
            return AdapterResponse(ok=False, error="a1 fail")
    class A2(Adapter):
        name = "a2"
        capabilities = [AdapterCapability.OCR]
        def handle(self, req):
            return AdapterResponse(ok=True, data={"text": "from a2"})

    bus = AdapterBus()
    bus.register(A1())
    bus.register(A2())
    req = AdapterRequest(capability=AdapterCapability.OCR)
    resp = bus.call(req)
    assert resp.ok
    assert resp.adapter_name == "a2"
    assert resp.data["text"] == "from a2"
    print("  [PASS] test_call_fallback")
    return True


def test_call_not_configured() -> bool:
    """未配置的 adapter 跳过."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability, AdapterRequest, AdapterResponse
    class A1(Adapter):
        name = "a1"
        capabilities = [AdapterCapability.OCR]
        def is_configured(self): return False
        def handle(self, req):
            return AdapterResponse(ok=True, data={"x": 1})
    class A2(Adapter):
        name = "a2"
        capabilities = [AdapterCapability.OCR]
        def handle(self, req):
            return AdapterResponse(ok=True, data={"x": 2})

    bus = AdapterBus()
    bus.register(A1())
    bus.register(A2())
    req = AdapterRequest(capability=AdapterCapability.OCR)
    resp = bus.call(req)
    # a1 not configured, a2 works
    assert resp.ok
    assert resp.adapter_name == "a2"
    print("  [PASS] test_call_not_configured")
    return True


def test_call_all_fail() -> bool:
    """全部失败."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability, AdapterRequest, AdapterResponse
    class A1(Adapter):
        name = "a1"
        capabilities = [AdapterCapability.OCR]
        def handle(self, req):
            return AdapterResponse(ok=False, error="fail1")
    class A2(Adapter):
        name = "a2"
        capabilities = [AdapterCapability.OCR]
        def handle(self, req):
            raise RuntimeError("boom")

    bus = AdapterBus()
    bus.register(A1())
    bus.register(A2())
    resp = bus.call(AdapterRequest(capability=AdapterCapability.OCR))
    assert resp.ok is False
    assert "boom" in resp.error or "fail1" in resp.error
    print("  [PASS] test_call_all_fail")
    return True


def test_list_capabilities() -> bool:
    """list capabilities."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability
    class A(Adapter):
        name = "a"
        capabilities = [AdapterCapability.OCR, AdapterCapability.FACE]
    bus = AdapterBus()
    bus.register(A())
    caps = bus.list_capabilities()
    assert AdapterCapability.OCR in caps
    assert AdapterCapability.FACE in caps
    print("  [PASS] test_list_capabilities")
    return True


def test_stats() -> bool:
    """stats."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability
    class A(Adapter):
        name = "a"
        capabilities = [AdapterCapability.OCR, AdapterCapability.FACE]
    class B(Adapter):
        name = "b"
        capabilities = [AdapterCapability.OCR]
    bus = AdapterBus()
    bus.register(A())
    bus.register(B())
    s = bus.stats()
    assert s["total_adapters"] == 2
    assert s["adapters_per_cap"]["ocr"] == 2
    assert s["adapters_per_cap"]["face"] == 1
    print("  [PASS] test_stats")
    return True


def test_multi_capability_one_adapter() -> bool:
    """一个 adapter 多能力."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability, AdapterRequest, AdapterResponse
    class Multi(Adapter):
        name = "multi"
        capabilities = [AdapterCapability.OCR, AdapterCapability.FACE, AdapterCapability.PLATE]
        def handle(self, req):
            if req.capability == AdapterCapability.OCR:
                return AdapterResponse(ok=True, data={"text": "x"})
            if req.capability == AdapterCapability.FACE:
                return AdapterResponse(ok=True, data={"face_id": "y"})
            return AdapterResponse(ok=True, data={"plate": "z"})

    bus = AdapterBus()
    bus.register(Multi())
    for cap, key in [(AdapterCapability.OCR, "text"), (AdapterCapability.FACE, "face_id"),
                     (AdapterCapability.PLATE, "plate")]:
        r = bus.call(AdapterRequest(capability=cap))
        assert r.ok
        assert key in r.data
    print("  [PASS] test_multi_capability_one_adapter")
    return True


def test_request_id_passthrough() -> bool:
    """request_id 透传."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability, AdapterRequest, AdapterResponse
    class A(Adapter):
        name = "a"
        capabilities = [AdapterCapability.OCR]
        def handle(self, req):
            return AdapterResponse(ok=True, data={})
    bus = AdapterBus()
    bus.register(A())
    r = bus.call(AdapterRequest(capability=AdapterCapability.OCR, request_id="xyz"))
    assert r.request_id == "xyz"
    print("  [PASS] test_request_id_passthrough")
    return True


def test_duration_tracking() -> bool:
    """duration 跟踪."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability, AdapterRequest, AdapterResponse
    import time as t
    class A(Adapter):
        name = "a"
        capabilities = [AdapterCapability.OCR]
        def handle(self, req):
            t.sleep(0.05)  # 50ms
            return AdapterResponse(ok=True, data={})
    bus = AdapterBus()
    bus.register(A())
    r = bus.call(AdapterRequest(capability=AdapterCapability.OCR))
    assert r.duration_ms >= 50
    print("  [PASS] test_duration_tracking")
    return True


def test_unregister_removes_routing() -> bool:
    """unregister 清路由."""
    from mg.adapter import AdapterBus, Adapter, AdapterCapability
    class A(Adapter):
        name = "a"
        capabilities = [AdapterCapability.OCR]
    bus = AdapterBus()
    bus.register(A())
    assert AdapterCapability.OCR in bus.routing
    bus.unregister("a")
    # routing entry 还在, 但 adapters_for 空
    assert "a" not in bus.adapters_for(AdapterCapability.OCR)
    print("  [PASS] test_unregister_removes_routing")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W27 D4 Adapter Bus Tests")
    print("=" * 60)
    tests = [
        test_capability_enum,
        test_request_to_dict,
        test_response_to_dict,
        test_register_adapter,
        test_unregister_adapter,
        test_call_basic,
        test_call_no_adapter,
        test_call_fallback,
        test_call_not_configured,
        test_call_all_fail,
        test_list_capabilities,
        test_stats,
        test_multi_capability_one_adapter,
        test_request_id_passthrough,
        test_duration_tracking,
        test_unregister_removes_routing,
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
        print("[OK] All Adapter Bus tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
