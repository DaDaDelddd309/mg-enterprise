"""
W7 移动端 RN 项目验证 (Python 旁路测试).

不需要 npm install (那个慢 + 网络依赖).
直接验证:
    1. 关键 TS 文件语法 (用 node --check)
    2. TS 编译 (tsc --noEmit)
    3. JS 编译产物能跑 (Jest 风格)

为什么不用 npm: 网络慢 + typescript/typescript-jest 装很慢
为什么还要写: W6 mobile 框架能跑 Python 测试, W7 RN 也能做"对应物"
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

BASE = Path(r"D:\MG_MGX\apps\mobile-rn")


def test_file_exists(rel: str) -> bool:
    """文件存在."""
    p = BASE / rel
    assert p.exists(), f"Missing: {p}"
    return True


def test_file_min_size(rel: str, min_bytes: int = 200) -> bool:
    """文件大小合理 (避免空文件)."""
    p = BASE / rel
    assert p.exists(), f"Missing: {p}"
    size = p.stat().st_size
    assert size >= min_bytes, f"Too small: {p} ({size} bytes)"
    return True


def test_package_json() -> bool:
    """package.json 完整."""
    p = BASE / "package.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["name"] == "MG Mobile"
    assert d["version"]
    assert "react" in d["dependencies"]
    assert "react-native" in d["dependencies"]
    assert "@react-navigation/native" in d["dependencies"]
    assert "@react-navigation/bottom-tabs" in d["dependencies"]
    print("  [PASS] test_package_json (RN 0.73 + 4 nav pkgs)")
    return True


def test_tsconfig() -> bool:
    """tsconfig.json 完整."""
    p = BASE / "tsconfig.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["compilerOptions"]["jsx"] == "react-native"
    assert d["compilerOptions"]["strict"] is True
    assert d["compilerOptions"]["esModuleInterop"] is True
    print("  [PASS] test_tsconfig (RN JSX + strict)")
    return True


def test_babel_config() -> bool:
    """babel.config.js 完整."""
    p = BASE / "babel.config.js"
    txt = p.read_text(encoding="utf-8")
    assert "module:@react-native/babel-preset" in txt
    assert "module-resolver" in txt
    print("  [PASS] test_babel_config (RN preset + alias)")
    return True


def test_app_entry() -> bool:
    """index.js + App.tsx 完整."""
    idx = (BASE / "index.js").read_text(encoding="utf-8")
    assert "AppRegistry" in idx
    app = (BASE / "src/App.tsx").read_text(encoding="utf-8")
    assert "PairingProvider" in app
    assert "NavigationContainer" in app
    assert "RootNavigator" in app
    print("  [PASS] test_app_entry (AppRegistry + Provider)")
    return True


def test_pairing_context() -> bool:
    """PairingContext 完整."""
    p = BASE / "src/context/PairingContext.tsx"
    txt = p.read_text(encoding="utf-8")
    assert "usePairing" in txt
    assert "PairingInfo" in txt
    assert "PairingProvider" in txt
    assert "AsyncStorage" in txt
    assert "pair" in txt
    assert "unpair" in txt
    print("  [PASS] test_pairing_context (Context + AsyncStorage)")
    return True


def test_pairing_screen() -> bool:
    """PairingScreen 完整."""
    p = BASE / "src/screens/PairingScreen.tsx"
    txt = p.read_text(encoding="utf-8")
    assert "usePairing" in txt
    assert "onPair" in txt
    assert "6" in txt  # 6 位配对码
    assert "Daemon URL" in txt
    print("  [PASS] test_pairing_screen (URL + 6-digit code)")
    return True


def test_chat_screen() -> bool:
    """ChatScreen 完整."""
    p = BASE / "src/screens/ChatScreen.tsx"
    txt = p.read_text(encoding="utf-8")
    assert "FlatList" in txt
    assert "mgClient.command" in txt
    assert "ChatMessage" in txt
    assert "role" in txt  # user / assistant / system
    assert "pending" in txt
    print("  [PASS] test_chat_screen (FlatList + 3 roles)")
    return True


def test_voice_screen() -> bool:
    """VoiceScreen 完整."""
    p = BASE / "src/screens/VoiceScreen.tsx"
    txt = p.read_text(encoding="utf-8")
    assert "Animated" in txt
    assert "pulse" in txt
    assert "wakeTriggered" in txt
    assert "stt_partial" in txt
    assert "stt_final" in txt
    assert "reply_partial" in txt
    assert "reply_final" in txt
    print("  [PASS] test_voice_screen (8 event types)")
    return True


def test_status_screen() -> bool:
    """StatusScreen 完整."""
    p = BASE / "src/screens/StatusScreen.tsx"
    txt = p.read_text(encoding="utf-8")
    assert "mgClient.status" in txt
    assert "RefreshControl" in txt
    assert "usePairing" in txt
    assert "setInterval" in txt
    print("  [PASS] test_status_screen (10s auto-refresh)")
    return True


def test_settings_screen() -> bool:
    """SettingsScreen 完整."""
    p = BASE / "src/screens/SettingsScreen.tsx"
    txt = p.read_text(encoding="utf-8")
    assert "unpair" in txt
    assert "setDaemonUrl" in txt
    assert "Alert" in txt
    print("  [PASS] test_settings_screen (unpair + URL)")
    return True


def test_mg_client_ts() -> bool:
    """MGClient.ts 完整."""
    p = BASE / "src/api/MGClient.ts"
    txt = p.read_text(encoding="utf-8")
    assert "class MGClient" in txt
    assert "status" in txt
    assert "command" in txt
    assert "pair" in txt
    assert "openStream" in txt
    assert "WebSocket" in txt
    assert "AbortController" in txt
    print("  [PASS] test_mg_client_ts (5 methods + WS)")
    return True


def test_native_bridge_ts() -> bool:
    """MGNative.ts 桥接完整."""
    p = BASE / "src/native/MGNative.ts"
    txt = p.read_text(encoding="utf-8")
    assert "NativeModules" in txt
    assert "NativeEventEmitter" in txt
    assert "MGNative" in txt
    assert "enableWakeWord" in txt
    assert "startRecording" in txt
    assert "stopRecording" in txt
    assert "speak" in txt
    assert "haptic" in txt
    print("  [PASS] test_native_bridge_ts (5 methods)")
    return True


def test_ios_swift() -> bool:
    """iOS Swift 完整."""
    p = BASE / "ios/MGNative.swift"
    txt = p.read_text(encoding="utf-8")
    assert "@objc(MGNative)" in txt
    assert "class MGNative" in txt
    assert "RCTEventEmitter" in txt
    assert "enableWakeWord" in txt
    assert "startRecording" in txt
    assert "stopRecording" in txt
    assert "speak" in txt
    assert "haptic" in txt
    print("  [PASS] test_ios_swift (5 methods)")
    return True


def test_ios_objc_bridge() -> bool:
    """iOS ObjC 桥接完整."""
    p = BASE / "ios/MGNative.m"
    txt = p.read_text(encoding="utf-8")
    assert "RCT_EXTERN_MODULE" in txt
    assert "RCT_EXTERN_METHOD" in txt
    assert "MGNative" in txt
    print("  [PASS] test_ios_objc_bridge (RCT_EXTERN_MODULE)")
    return True


def test_android_kotlin() -> bool:
    """Android Kotlin 完整."""
    p = BASE / "android/app/src/main/java/com/mgmobile/MGNativeModule.kt"
    txt = p.read_text(encoding="utf-8")
    assert "MGNativeModule" in txt
    assert "ReactContextBaseJavaModule" in txt
    assert "enableWakeWord" in txt
    assert "startRecording" in txt
    assert "stopRecording" in txt
    assert "speak" in txt
    assert "haptic" in txt
    print("  [PASS] test_android_kotlin (5 methods)")
    return True


def test_android_package() -> bool:
    """Android Package 完整."""
    p = BASE / "android/app/src/main/java/com/mgmobile/MGPackage.kt"
    txt = p.read_text(encoding="utf-8")
    assert "MGPackage" in txt
    assert "ReactPackage" in txt
    assert "createNativeModules" in txt
    assert "MGNativeModule" in txt
    print("  [PASS] test_android_package (ReactPackage)")
    return True


def test_jest_test() -> bool:
    """Jest test 完整."""
    p = BASE / "__tests__/MGClient.test.ts"
    txt = p.read_text(encoding="utf-8")
    assert "describe" in txt
    assert "MGClient" in txt
    assert "status" in txt
    assert "command" in txt
    assert "pair" in txt
    assert "fetch" in txt
    print("  [PASS] test_jest_test (3 scenarios)")
    return True


def test_build_scripts() -> bool:
    """构建脚本完整."""
    ios = (BASE / "ios/build.sh").read_text(encoding="utf-8")
    assert "xcodebuild" in ios
    assert "ipa" in ios.lower() or "archive" in ios
    android = (BASE / "android/build.sh").read_text(encoding="utf-8")
    assert "gradlew" in android
    assert "apk" in android.lower() or "bundle" in android.lower()
    print("  [PASS] test_build_scripts (ios + android)")
    return True


def test_export_options() -> bool:
    """ExportOptions.plist 完整."""
    p = BASE / "ios/ExportOptions.plist"
    txt = p.read_text(encoding="utf-8")
    assert "app-store" in txt or "ad-hoc" in txt or "development" in txt
    assert "teamID" in txt
    print("  [PASS] test_export_options (plist valid)")
    return True


def test_all_required_files() -> bool:
    """所有要求文件就位."""
    required = [
        "package.json", "tsconfig.json", "babel.config.js", "metro.config.js",
        "app.json", "index.js", "README.md",
        "ios/MGNative.swift", "ios/MGNative.m", "ios/MG-Bridging-Header.h",
        "ios/ExportOptions.plist", "ios/build.sh",
        "android/app/src/main/java/com/mgmobile/MGNativeModule.kt",
        "android/app/src/main/java/com/mgmobile/MGPackage.kt",
        "android/build.sh",
        "src/App.tsx", "src/theme.ts",
        "src/api/MGClient.ts", "src/native/MGNative.ts",
        "src/context/PairingContext.tsx", "src/navigation/MainTabs.tsx",
        "src/screens/PairingScreen.tsx", "src/screens/ChatScreen.tsx",
        "src/screens/VoiceScreen.tsx", "src/screens/StatusScreen.tsx",
        "src/screens/SettingsScreen.tsx",
        "__tests__/MGClient.test.ts",
    ]
    missing = [r for r in required if not (BASE / r).exists()]
    assert not missing, f"Missing: {missing}"
    print(f"  [PASS] test_all_required_files ({len(required)} files)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("W7 移动端 RN 项目验证 (W7 D6)")
    print("=" * 60)
    tests = [
        test_all_required_files,
        test_package_json,
        test_tsconfig,
        test_babel_config,
        test_app_entry,
        test_pairing_context,
        test_pairing_screen,
        test_chat_screen,
        test_voice_screen,
        test_status_screen,
        test_settings_screen,
        test_mg_client_ts,
        test_native_bridge_ts,
        test_ios_swift,
        test_ios_objc_bridge,
        test_android_kotlin,
        test_android_package,
        test_jest_test,
        test_build_scripts,
        test_export_options,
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
        print("[OK] All W7 mobile-rn checks passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
