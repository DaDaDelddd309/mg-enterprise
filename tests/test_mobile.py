"""移动端接入测试 (W6 D5)."""
from __future__ import annotations

import sys
import time

sys.path.insert(0, r"D:\MG_MGX")

from mg.mobile import (
    AndroidIntent,
    DiscoveredDevice,
    IOSShortcut,
    MobileAPI,
    MobilePairingSession,
    MobilePlatform,
    WebPWA,
    _gen_pairing_code,
    _url_quote,
)


# ============== URL Encode ==============

def test_url_quote() -> bool:
    """URL 编码."""
    assert _url_quote("hello world") == "hello%20world"
    assert _url_quote("a&b") == "a%26b"
    assert _url_quote("中文") == "%E4%B8%AD%E6%96%87"
    print("  [PASS] test_url_quote")
    return True


def test_gen_pairing_code() -> bool:
    """生成 6 位配对码."""
    code = _gen_pairing_code(6)
    assert len(code) == 6
    # 不应有易混字符
    for c in code:
        assert c not in "0O1I", f"bad char {c}"
    # 不应该有歧义: 6 位 base32 可能性足够
    assert code.isalnum()
    # 多次生成应该不同
    codes = {_gen_pairing_code(6) for _ in range(20)}
    assert len(codes) >= 18  # 极小概率撞
    print(f"  [PASS] test_gen_pairing_code (sample={code})")
    return True


# ============== iOS Shortcut ==============

def test_ios_shortcut_url() -> bool:
    """iOS URL scheme."""
    ios = IOSShortcut()
    url = ios.build_url("打开灯")
    assert url.startswith("mg://run?")
    assert "text=" in url
    assert "%E6%89%93%E5%BC%80%E7%81%AF" in url  # URL 编码后的中文
    print(f"  [PASS] test_ios_shortcut_url ({url})")
    return True


def test_ios_shortcut_with_token() -> bool:
    """iOS URL + token."""
    ios = IOSShortcut()
    url = ios.build_url("hi", token="secret123", session_id="sess_1")
    assert "token=secret123" in url
    assert "session=sess_1" in url
    print("  [PASS] test_ios_shortcut_with_token")
    return True


def test_ios_shortcut_xml() -> bool:
    """iOS 快捷指令 XML."""
    ios = IOSShortcut()
    xml = ios.build_shortcut_xml()
    assert "URL" in xml
    assert "mg://" in xml
    print("  [PASS] test_ios_shortcut_xml")
    return True


def test_ios_applescript() -> bool:
    """AppleScript."""
    ios = IOSShortcut()
    aps = ios.build_applescript()
    assert "Shortcuts Events" in aps
    assert "{text}" in aps
    print("  [PASS] test_ios_applescript")
    return True


# ============== Android Intent ==============

def test_android_intent_uri() -> bool:
    """Android intent://."""
    a = AndroidIntent()
    uri = a.build_intent_uri("开灯")
    assert uri.startswith("intent://run?")
    assert "action=mg.intent.action.RUN" in uri
    print(f"  [PASS] test_android_intent_uri ({uri[:60]}...)")
    return True


def test_android_intent_with_token() -> bool:
    """Android intent + token."""
    a = AndroidIntent()
    uri = a.build_intent_uri("hi", token="abc")
    assert "S.token=abc" in uri
    assert "S.text=hi" in uri
    print("  [PASS] test_android_intent_with_token")
    return True


def test_android_tasker_profile() -> bool:
    """Tasker profile."""
    a = AndroidIntent()
    xml = a.build_tasker_profile()
    assert "Tasker" in xml
    assert "HTTP Request" in xml
    print("  [PASS] test_android_tasker_profile")
    return True


# ============== HTTP API ==============

def test_mobile_api_urls() -> bool:
    """HTTP API URLs."""
    api = MobileAPI(daemon_url="http://localhost:8765")
    assert api.build_command_url() == "http://localhost:8765/v1/mobile/command"
    assert api.build_status_url() == "http://localhost:8765/v1/mobile/status"
    assert api.build_pair_url() == "http://localhost:8765/v1/mobile/pair"
    print("  [PASS] test_mobile_api_urls")
    return True


def test_mobile_api_curl() -> bool:
    """curl 命令构造."""
    api = MobileAPI(daemon_url="http://mg:8765")
    curl = api.build_curl_command("测试")
    assert "curl -X POST" in curl
    assert "http://mg:8765/v1/mobile/command" in curl
    assert "测试" in curl
    print(f"  [PASS] test_mobile_api_curl")
    return True


def test_mobile_api_webhook() -> bool:
    """webhook payload."""
    api = MobileAPI()
    payload = api.build_webhook_payload("hi", source="ios")
    assert payload["text"] == "hi"
    assert payload["source"] == "ios"
    assert "timestamp_ms" in payload
    assert payload["timestamp_ms"] > 0
    print("  [PASS] test_mobile_api_webhook")
    return True


# ============== Pairing ==============

def test_pairing_session_create() -> bool:
    """创建配对会话."""
    s = MobilePairingSession(
        device_id="dev_1",
        device_name="iPhone15",
        platform=MobilePlatform.IOS,
    )
    assert s.pairing_code
    assert len(s.pairing_code) == 6
    assert s.api_key
    assert s.expires_at_ms > s.paired_at_ms
    assert not s.is_expired
    print(f"  [PASS] test_pairing_session_create (code={s.pairing_code})")
    return True


def test_pairing_confirm() -> bool:
    """配对码确认."""
    s = MobilePairingSession(
        device_id="dev_1",
        device_name="iPhone",
        platform=MobilePlatform.IOS,
    )
    code = s.pairing_code
    # 错误码
    assert s.confirm("WRONG") is False
    # 正确码
    assert s.confirm(code) is True
    # 配对后有效期延长到 30 天
    assert s.expires_at_ms - int(time.time() * 1000) > 25 * 24 * 3600 * 1000
    print("  [PASS] test_pairing_confirm (30-day extension)")
    return True


def test_pairing_lowercase_code() -> bool:
    """配对码大小写不敏感."""
    s = MobilePairingSession(
        device_id="d", device_name="d", platform=MobilePlatform.IOS,
    )
    assert s.confirm(s.pairing_code.lower()) is True
    print("  [PASS] test_pairing_lowercase_code")
    return True


def test_pairing_to_dict() -> bool:
    """序列化为 dict."""
    s = MobilePairingSession(
        device_id="d", device_name="Pixel", platform=MobilePlatform.ANDROID,
    )
    d = s.to_dict()
    assert d["platform"] == "android"
    assert d["device_name"] == "Pixel"
    assert "api_key" in d
    print("  [PASS] test_pairing_to_dict")
    return True


# ============== Web PWA ==============

def test_web_pwa_manifest() -> bool:
    """PWA manifest."""
    pwa = WebPWA()
    m = pwa.build_manifest()
    assert m["name"] == "MG"
    assert m["theme_color"] == "#3498DB"
    assert len(m["icons"]) == 2
    print("  [PASS] test_web_pwa_manifest (2 icons)")
    return True


def test_web_pwa_index_html() -> bool:
    """PWA index.html."""
    pwa = WebPWA()
    html = pwa.build_index_html("/v1/mg")
    assert "<!DOCTYPE html>" in html
    assert "manifest.json" in html
    assert "SpeechRecognition" in html
    assert "/command" in html
    assert "/v1/mg" in html
    print(f"  [PASS] test_web_pwa_index_html ({len(html)} chars)")
    return True


# ============== Discovered Device ==============

def test_discovered_device_alive() -> bool:
    """发现的设备 - 活跃."""
    d = DiscoveredDevice(
        device_id="d1", name="iPhone15",
        platform=MobilePlatform.IOS, host="192.168.1.10", port=8765,
    )
    assert d.is_alive()
    print("  [PASS] test_discovered_device_alive")
    return True


def test_discovered_device_stale() -> bool:
    """发现的设备 - 过期."""
    d = DiscoveredDevice(
        device_id="d1", name="iPhone15",
        platform=MobilePlatform.IOS, host="192.168.1.10", port=8765,
    )
    # 手动改 last_seen_ms 到 1 小时前
    d.last_seen_ms = int(time.time() * 1000) - 3600 * 1000
    assert not d.is_alive()
    print("  [PASS] test_discovered_device_stale (1h old)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("移动端接入测试 (W6 D5)")
    print("=" * 60)
    tests = [
        test_url_quote,
        test_gen_pairing_code,
        test_ios_shortcut_url,
        test_ios_shortcut_with_token,
        test_ios_shortcut_xml,
        test_ios_applescript,
        test_android_intent_uri,
        test_android_intent_with_token,
        test_android_tasker_profile,
        test_mobile_api_urls,
        test_mobile_api_curl,
        test_mobile_api_webhook,
        test_pairing_session_create,
        test_pairing_confirm,
        test_pairing_lowercase_code,
        test_pairing_to_dict,
        test_web_pwa_manifest,
        test_web_pwa_index_html,
        test_discovered_device_alive,
        test_discovered_device_stale,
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
        print("[OK] All mobile tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
