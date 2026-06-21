"""W23 i18n v2 测试."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_locale_enum() -> bool:
    """Locale 3 态."""
    from mg.i18n_v2 import Locale
    assert Locale.ZH_CN.value == "zh-CN"
    assert Locale.EN_US.value == "en-US"
    assert Locale.JA_JP.value == "ja-JP"
    print("  [PASS] test_locale_enum")
    return True


def test_error_category_enum() -> bool:
    """ErrorCategory 8 类."""
    from mg.i18n_v2 import ErrorCategory
    assert ErrorCategory.CONFIG.value == "config"
    assert ErrorCategory.NETWORK.value == "network"
    assert ErrorCategory.FILE.value == "file"
    assert ErrorCategory.VALIDATION.value == "validation"
    assert ErrorCategory.SECURITY.value == "security"
    assert ErrorCategory.RUNTIME.value == "runtime"
    assert ErrorCategory.LLM.value == "llm"
    assert ErrorCategory.CI.value == "ci"
    print("  [PASS] test_error_category_enum")
    return True


def test_error_message_zh() -> bool:
    """ErrorMessage 中文."""
    from mg.i18n_v2 import ErrorMessage, Locale
    e = ErrorMessage("MGE001", Locale.ZH_CN, {"path": "/x"})
    msg = e.render()
    assert "配置文件" in msg
    assert "/x" in msg
    print("  [PASS] test_error_message_zh")
    return True


def test_error_message_en() -> bool:
    """ErrorMessage 英文."""
    from mg.i18n_v2 import ErrorMessage, Locale
    e = ErrorMessage("MGE001", Locale.EN_US, {"path": "/x"})
    msg = e.render()
    assert "Config" in msg
    assert "/x" in msg
    print("  [PASS] test_error_message_en")
    return True


def test_error_message_ja() -> bool:
    """ErrorMessage 日文."""
    from mg.i18n_v2 import ErrorMessage, Locale
    e = ErrorMessage("MGE101", Locale.JA_JP, {"url": "x.com", "status": 500})
    msg = e.render()
    assert "ネットワーク" in msg
    assert "x.com" in msg
    print("  [PASS] test_error_message_ja")
    return True


def test_error_message_to_dict() -> bool:
    """ErrorMessage.to_dict."""
    from mg.i18n_v2 import ErrorMessage, Locale
    e = ErrorMessage("MGE402", Locale.EN_US, {"rule": "B110", "file": "x.py", "line": 10})
    d = e.to_dict()
    assert d["code"] == "MGE402"
    assert d["locale"] == "en-US"
    assert "B110" in d["message"]
    assert "x.py" in d["message"]
    print("  [PASS] test_error_message_to_dict")
    return True


def test_error_message_unknown_code() -> bool:
    """未知 code 返回原 code."""
    from mg.i18n_v2 import ErrorMessage, Locale
    e = ErrorMessage("MGE999", Locale.EN_US)
    assert e.render() == "MGE999"
    print("  [PASS] test_error_message_unknown_code")
    return True


def test_set_get_locale() -> bool:
    """set/get locale."""
    from mg.i18n_v2 import set_locale, get_locale, Locale
    set_locale(Locale.EN_US)
    assert get_locale() == Locale.EN_US
    set_locale("zh-CN")
    assert get_locale() == Locale.ZH_CN
    print("  [PASS] test_set_get_locale")
    return True


def test_t_function() -> bool:
    """t() 翻译函数."""
    from mg.i18n_v2 import set_locale, Locale, t
    set_locale(Locale.ZH_CN)
    assert "配置" in t("MGE001", path="/x")
    set_locale(Locale.EN_US)
    assert "Config" in t("MGE001", path="/x")
    print("  [PASS] test_t_function")
    return True


def test_error_function() -> bool:
    """error() 快捷构造."""
    from mg.i18n_v2 import error, set_locale, Locale
    set_locale(Locale.ZH_CN)
    e = error("MGE701", score=72)
    assert "72" in e.render()
    print("  [PASS] test_error_function")
    return True


def test_list_codes() -> bool:
    """list_codes."""
    from mg.i18n_v2 import list_codes
    codes = list_codes()
    assert len(codes) >= 10
    assert "MGE001" in codes
    assert "MGE701" in codes
    print("  [PASS] test_list_codes")
    return True


def test_category_of() -> bool:
    """category_of 错误码分类."""
    from mg.i18n_v2 import category_of, ErrorCategory
    assert category_of("MGE001") == ErrorCategory.CONFIG
    assert category_of("MGE101") == ErrorCategory.NETWORK
    assert category_of("MGE201") == ErrorCategory.FILE
    assert category_of("MGE301") == ErrorCategory.VALIDATION
    assert category_of("MGE401") == ErrorCategory.SECURITY
    assert category_of("MGE501") == ErrorCategory.RUNTIME
    assert category_of("MGE601") == ErrorCategory.LLM
    assert category_of("MGE701") == ErrorCategory.CI
    # 未知
    assert category_of("XXX") is None
    assert category_of("MGEabc") is None
    assert category_of("MGE999") is None
    print("  [PASS] test_category_of")
    return True


def test_i18n_compat() -> bool:
    """兼容 i18n_gettext."""
    from mg.i18n_v2 import i18n_gettext, set_locale, Locale
    set_locale(Locale.EN_US)
    assert "Config" in i18n_gettext("MGE001", path="/x")
    print("  [PASS] test_i18n_compat")
    return True


def test_param_format_error() -> bool:
    """format 错误时回退到模板."""
    from mg.i18n_v2 import ErrorMessage, Locale
    # 传错参数 (字符串而非数字), format 失败 -> 返回原模板
    e = ErrorMessage("MGE001", Locale.EN_US, {"path": 123})
    msg = e.render()
    # 不崩溃
    assert isinstance(msg, str)
    print("  [PASS] test_param_format_error")
    return True


def test_locale_str_input() -> bool:
    """set_locale 接受字符串."""
    from mg.i18n_v2 import set_locale, get_locale, Locale
    set_locale("en-US")
    assert get_locale() == Locale.EN_US
    set_locale("ja-JP")
    assert get_locale() == Locale.JA_JP
    print("  [PASS] test_locale_str_input")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W23 i18n v2 Tests")
    print("=" * 60)
    tests = [
        test_locale_enum,
        test_error_category_enum,
        test_error_message_zh,
        test_error_message_en,
        test_error_message_ja,
        test_error_message_to_dict,
        test_error_message_unknown_code,
        test_set_get_locale,
        test_t_function,
        test_error_function,
        test_list_codes,
        test_category_of,
        test_i18n_compat,
        test_param_format_error,
        test_locale_str_input,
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
        print("[OK] All i18n v2 tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
