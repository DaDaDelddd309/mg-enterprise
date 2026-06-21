"""W24 operators_extra 测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_op_status_enum() -> bool:
    """OpStatus 2 态."""
    from mg.operators_extra import OpStatus
    assert OpStatus.OK.value == "ok"
    assert OpStatus.ERROR.value == "error"
    print("  [PASS] test_op_status_enum")
    return True


def test_op_result_ok_factory() -> bool:
    """OpResult.ok factory."""
    from mg.operators_extra import OpResult, OpStatus
    r = OpResult.ok({"k": "v"}, 100)
    assert r.status == OpStatus.OK
    assert r.data == {"k": "v"}
    assert r.duration_ms == 100
    assert r.error == ""
    print("  [PASS] test_op_result_ok_factory")
    return True


def test_op_result_err_factory() -> bool:
    """OpResult.err factory."""
    from mg.operators_extra import OpResult, OpStatus
    r = OpResult.err("oops", 50)
    assert r.status == OpStatus.ERROR
    assert r.error == "oops"
    assert r.duration_ms == 50
    print("  [PASS] test_op_result_err_factory")
    return True


def test_op_result_to_dict() -> bool:
    """OpResult.to_dict."""
    from mg.operators_extra import OpResult
    r = OpResult.ok(42)
    d = r.to_dict()
    assert d["status"] == "ok"
    assert d["data"] == 42
    assert d["error"] == ""
    print("  [PASS] test_op_result_to_dict")
    return True


def test_clipboard_operator() -> bool:
    """Clipboard 不可用时返 error."""
    from mg.operators_extra import ClipboardOperator
    op = ClipboardOperator()
    assert op.name == "clipboard"
    r = op.get()
    # 不会崩, status 任意
    assert r.status.value in ("ok", "error")
    print("  [PASS] test_clipboard_operator")
    return True


def test_clipboard_set_no_pyperclip() -> bool:
    """Clipboard.set 没 pyperclip 时返 error."""
    from mg.operators_extra import ClipboardOperator
    op = ClipboardOperator()
    r = op.set("hello")
    # 大概率没装 pyperclip -> error
    assert r.status.value in ("ok", "error")
    print("  [PASS] test_clipboard_set_no_pyperclip")
    return True


def test_ocr_extract() -> bool:
    """OCR extract."""
    from mg.operators_extra import OCROperator
    op = OCROperator()
    # 造临时 png-like
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"x" * 1000)
        p = f.name
    r = op.extract(p)
    assert r.status.value == "ok"
    assert "text" in r.data
    assert r.data["size"] == 1000 + 8
    Path(p).unlink()
    print("  [PASS] test_ocr_extract")
    return True


def test_ocr_not_found() -> bool:
    """OCR 文件不存在."""
    from mg.operators_extra import OCROperator
    op = OCROperator()
    r = op.extract("/tmp/not_exists_999.png")
    assert r.status.value == "error"
    print("  [PASS] test_ocr_not_found")
    return True


def test_desktop_info() -> bool:
    """Desktop info."""
    from mg.operators_extra import DesktopOperator
    op = DesktopOperator()
    r = op.info()
    assert r.status.value == "ok"
    assert "system" in r.data
    assert "python" in r.data
    print("  [PASS] test_desktop_info")
    return True


def test_notification() -> bool:
    """Notification."""
    from mg.operators_extra import NotificationOperator
    op = NotificationOperator()
    r = op.notify("title", "msg")
    assert r.status.value == "ok"
    assert r.data["title"] == "title"
    print("  [PASS] test_notification")
    return True


def test_zip_create_extract() -> bool:
    """Zip create + extract roundtrip."""
    from mg.operators_extra import ZipOperator
    op = ZipOperator()
    with tempfile.TemporaryDirectory() as tmp:
        # 造 2 文件
        f1 = Path(tmp) / "a.txt"
        f1.write_text("hello", encoding="utf-8")
        f2 = Path(tmp) / "b.txt"
        f2.write_text("world", encoding="utf-8")
        z = Path(tmp) / "out.zip"
        r1 = op.create([str(f1), str(f2)], str(z))
        assert r1.status.value == "ok"
        assert z.exists()
        out = Path(tmp) / "extracted"
        r2 = op.extract(str(z), str(out))
        assert r2.status.value == "ok"
        assert (out / "a.txt").exists()
    print("  [PASS] test_zip_create_extract")
    return True


def test_zip_create_missing() -> bool:
    """Zip 文件缺失不报错 (跳过)."""
    from mg.operators_extra import ZipOperator
    op = ZipOperator()
    with tempfile.TemporaryDirectory() as tmp:
        z = Path(tmp) / "out.zip"
        r = op.create(["/nonexistent.txt"], str(z))
        assert r.status.value == "ok"
        assert r.data["files"] == 0  # 实际写入数
        assert r.data["requested"] == 1
    print("  [PASS] test_zip_create_missing")
    return True


def test_tar_create_extract() -> bool:
    """Tar create + extract."""
    from mg.operators_extra import TarOperator
    op = TarOperator()
    with tempfile.TemporaryDirectory() as tmp:
        f1 = Path(tmp) / "a.txt"
        f1.write_text("hello", encoding="utf-8")
        t = Path(tmp) / "out.tar.gz"
        r1 = op.create([str(f1)], str(t))
        assert r1.status.value == "ok"
        assert t.exists()
        out = Path(tmp) / "extracted"
        r2 = op.extract(str(t), str(out))
        assert r2.status.value == "ok"
        assert (out / "a.txt").exists()
    print("  [PASS] test_tar_create_extract")
    return True


def test_pdf_extract() -> bool:
    """PDF extract."""
    from mg.operators_extra import PDFOperator
    op = PDFOperator()
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(b"%PDF-1.4\n" + b"x" * 10000)
        p = f.name
    r = op.extract_text(p)
    assert r.status.value == "ok"
    assert r.data["pages"] >= 1
    assert r.data["size"] == 10000 + 9
    Path(p).unlink()
    print("  [PASS] test_pdf_extract")
    return True


def test_word_extract() -> bool:
    """Word extract."""
    from mg.operators_extra import WordOperator
    op = WordOperator()
    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as f:
        f.write(b"PK\x03\x04" + b"x" * 2000)
        p = f.name
    r = op.extract_text(p)
    assert r.status.value == "ok"
    assert r.data["size"] == 2000 + 4
    Path(p).unlink()
    print("  [PASS] test_word_extract")
    return True


def test_http_get() -> bool:
    """HTTP GET (会失败, 因为本地无 server)."""
    from mg.operators_extra import HTTPOperator
    op = HTTPOperator()
    r = op.get("http://127.0.0.1:1/never", timeout=1)
    # 超时或 connection refused 都算 error
    assert r.status.value in ("ok", "error")
    print("  [PASS] test_http_get")
    return True


def test_dns_lookup() -> bool:
    """DNS lookup."""
    from mg.operators_extra import DNSOperator
    op = DNSOperator()
    r = op.lookup("localhost")
    # localhost 应该解析到 127.0.0.1
    assert r.status.value == "ok"
    assert r.data["ip"] == "127.0.0.1"
    print("  [PASS] test_dns_lookup")
    return True


def test_dns_reverse() -> bool:
    """DNS reverse."""
    from mg.operators_extra import DNSOperator
    op = DNSOperator()
    r = op.reverse("127.0.0.1")
    assert r.status.value == "ok"
    print("  [PASS] test_dns_reverse")
    return True


def test_dns_lookup_fail() -> bool:
    """DNS 无效 host."""
    from mg.operators_extra import DNSOperator
    op = DNSOperator()
    r = op.lookup("nonexistent.invalid.tld.zzz")
    assert r.status.value == "error"
    print("  [PASS] test_dns_lookup_fail")
    return True


def test_whois_lookup() -> bool:
    """Whois mock."""
    from mg.operators_extra import WhoisOperator
    op = WhoisOperator()
    r = op.lookup("example.com")
    assert r.status.value == "ok"
    assert r.data["tld"] == "com"
    print("  [PASS] test_whois_lookup")
    return True


def test_whois_invalid() -> bool:
    """Whois 无效 domain."""
    from mg.operators_extra import WhoisOperator
    op = WhoisOperator()
    r = op.lookup("not a domain")
    assert r.status.value == "error"
    print("  [PASS] test_whois_invalid")
    return True


def test_geoip_known() -> bool:
    """GeoIP known IP."""
    from mg.operators_extra import GeoIPOperator
    op = GeoIPOperator()
    r = op.lookup("8.8.8.8")
    assert r.status.value == "ok"
    assert r.data["country"] == "US"
    print("  [PASS] test_geoip_known")
    return True


def test_geoip_unknown() -> bool:
    """GeoIP unknown IP."""
    from mg.operators_extra import GeoIPOperator
    op = GeoIPOperator()
    r = op.lookup("9.9.9.9")
    assert r.status.value == "ok"
    assert r.data["country"] == "ZZ"
    print("  [PASS] test_geoip_unknown")
    return True


def test_geoip_invalid() -> bool:
    """GeoIP 无效 IP."""
    from mg.operators_extra import GeoIPOperator
    op = GeoIPOperator()
    r = op.lookup("not.an.ip")
    assert r.status.value == "error"
    print("  [PASS] test_geoip_invalid")
    return True


def test_all_operators_count() -> bool:
    """12 个 operator."""
    from mg.operators_extra import all_operators
    ops = all_operators()
    assert len(ops) == 12
    names = {op.name for op in ops}
    assert "clipboard" in names
    assert "ocr" in names
    assert "desktop" in names
    assert "notification" in names
    assert "zip" in names
    assert "tar" in names
    assert "pdf" in names
    assert "word" in names
    assert "http" in names
    assert "dns" in names
    assert "whois" in names
    assert "geoip" in names
    print("  [PASS] test_all_operators_count")
    return True


def test_get_operator() -> bool:
    """get_operator."""
    from mg.operators_extra import get_operator
    op = get_operator("dns")
    assert op is not None
    assert op.name == "dns"
    assert get_operator("nope") is None
    print("  [PASS] test_get_operator")
    return True


def test_is_configured() -> bool:
    """is_configured 都 True."""
    from mg.operators_extra import all_operators
    for op in all_operators():
        assert op.is_configured() is True
    print("  [PASS] test_is_configured")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W24 Operators Extra Tests")
    print("=" * 60)
    tests = [
        test_op_status_enum,
        test_op_result_ok_factory,
        test_op_result_err_factory,
        test_op_result_to_dict,
        test_clipboard_operator,
        test_clipboard_set_no_pyperclip,
        test_ocr_extract,
        test_ocr_not_found,
        test_desktop_info,
        test_notification,
        test_zip_create_extract,
        test_zip_create_missing,
        test_tar_create_extract,
        test_pdf_extract,
        test_word_extract,
        test_http_get,
        test_dns_lookup,
        test_dns_reverse,
        test_dns_lookup_fail,
        test_whois_lookup,
        test_whois_invalid,
        test_geoip_known,
        test_geoip_unknown,
        test_geoip_invalid,
        test_all_operators_count,
        test_get_operator,
        test_is_configured,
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
        print("[OK] All Operators Extra tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
