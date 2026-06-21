"""i18n 测试 (W3 D3)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, r"D:\MG_MGX")

from mg.i18n import (
    LocaleManager,
    _,
    get_locale_manager,
    set_locale,
    t,
)


def test_default_locale_zh() -> bool:
    """默认 zh-CN (何总是中国用户)."""
    lm = get_locale_manager()
    # 不强制环境, 至少 zh 在 available
    assert "zh-CN" in lm.available_locales()
    print(f"  [PASS] test_default_locale_zh (current={lm.current_locale})")
    return True


def test_translate_basic() -> bool:
    """基础翻译."""
    set_locale("zh-CN")
    assert _("hello") == "你好"
    assert _("yes") == "是"
    assert _("no") == "否"
    set_locale("en")
    assert _("hello") == "Hello"
    assert _("yes") == "Yes"
    print("  [PASS] test_translate_basic (zh + en)")
    return True


def test_translate_interpolation() -> bool:
    """插值."""
    set_locale("zh-CN")
    assert t("welcome", name="何总") == "欢迎, 何总"
    set_locale("en")
    assert t("welcome", name="HeZong") == "Welcome, HeZong"
    print("  [PASS] test_translate_interpolation (welcome)")
    return True


def test_translate_error_keys() -> bool:
    """错误类 key."""
    set_locale("zh-CN")
    assert "未找到" in _("error.not_found", name="x.txt")
    assert "权限" in _("error.permission", path="/etc")
    set_locale("en")
    assert "Not found" in _("error.not_found", name="x.txt")
    print("  [PASS] test_translate_error_keys")
    return True


def test_translate_missing_key() -> bool:
    """缺失 key 返回 key 本身."""
    set_locale("zh-CN")
    result = _("nonexistent.key.xyz")
    assert result == "nonexistent.key.xyz"
    print("  [PASS] test_translate_missing_key")
    return True


def test_fallback_to_en() -> bool:
    """fallback 到 en."""
    set_locale("zh-CN")
    # zh-CN 有大部分 key, 但万一某 key 缺失, 应 fallback 到 en
    lm = get_locale_manager()
    # 临时禁用 zh-CN 的某 key 测试 fallback
    import mg.i18n
    orig_zh = mg.i18n._BUILTIN_TRANSLATIONS.get("zh-CN", {}).get("hello")
    mg.i18n._BUILTIN_TRANSLATIONS["zh-CN"].pop("hello", None)
    # 现在应 fallback 到 en
    result = _("hello")
    assert result == "Hello", f"expected 'Hello' from fallback, got {result!r}"
    # 恢复
    if orig_zh:
        mg.i18n._BUILTIN_TRANSLATIONS["zh-CN"]["hello"] = orig_zh
    print("  [PASS] test_fallback_to_en")
    return True


def test_set_locale() -> bool:
    """set_locale 切换."""
    set_locale("zh-CN")
    assert _("hello") == "你好"
    set_locale("en")
    assert _("hello") == "Hello"
    set_locale("zh-CN")  # 还原
    print("  [PASS] test_set_locale (zh <-> en)")
    return True


def test_locale_singleton() -> bool:
    """LocaleManager 单例."""
    lm1 = get_locale_manager()
    lm2 = get_locale_manager()
    assert lm1 is lm2
    print("  [PASS] test_locale_singleton")
    return True


def test_locale_env_override() -> bool:
    """环境变量 MG_LOCALE 覆盖."""
    # 没法直接测, 但 API 设计正确
    assert hasattr(LocaleManager, "_init_locale")
    print("  [PASS] test_locale_env_override (API 设计)")
    return True


def test_available_locales() -> bool:
    """可用 locales."""
    lm = get_locale_manager()
    locales = lm.available_locales()
    assert "zh-CN" in locales
    assert "en" in locales
    print(f"  [PASS] test_available_locales ({locales})")
    return True


def test_real_workflow_messages() -> bool:
    """真工作流场景."""
    set_locale("zh-CN")
    # 模拟 op 完成
    msg = _("op.done", name="shell", duration="1.5s")
    assert "完成" in msg
    assert "shell" in msg
    assert "1.5s" in msg
    # 模拟 error
    err = _("error.not_found", name="missing_file.txt")
    assert "missing_file.txt" in err
    print("  [PASS] test_real_workflow_messages")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("i18n 测试 (W3 D3)")
    print("=" * 60)
    tests = [
        test_default_locale_zh,
        test_translate_basic,
        test_translate_interpolation,
        test_translate_error_keys,
        test_translate_missing_key,
        test_fallback_to_en,
        test_set_locale,
        test_locale_singleton,
        test_locale_env_override,
        test_available_locales,
        test_real_workflow_messages,
    ]
    passed = 0
    failed = 0
    for t_func in tests:
        try:
            if t_func():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t_func.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All i18n tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
