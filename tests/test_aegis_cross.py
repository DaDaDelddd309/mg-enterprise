"""W29 + Tech Debt #15: AEGIS 跨项目扫描测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_scan_clean_project() -> bool:
    """干净项目无 finding."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "clean.py"
        p.write_text("def f():\n    return 1\n", encoding="utf-8")
        r = scan_project(tmp, "clean")
        assert r.files_scanned == 1
        assert r.red_findings == []
    print("  [PASS] test_scan_clean_project")
    return True


def test_scan_bare_except() -> bool:
    """bare except 检测."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text("""
try:
    x = 1
except:
    pass
""", encoding="utf-8")
        r = scan_project(tmp, "t")
        assert any(f["rule_id"] == "AE-001" for f in r.red_findings)
    print("  [PASS] test_scan_bare_except")
    return True


def test_scan_except_pass() -> bool:
    """except: pass 检测."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text("""
try:
    x = 1
except Exception:
    pass
""", encoding="utf-8")
        r = scan_project(tmp, "t")
        assert any(f["rule_id"] == "AE-002" for f in r.red_findings)
    print("  [PASS] test_scan_except_pass")
    return True


def test_scan_print_residue() -> bool:
    """print 残留."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text('print("debug")\n', encoding="utf-8")
        r = scan_project(tmp, "t")
        assert any(f["rule_id"] == "AE-003" for f in r.blue_findings)
    print("  [PASS] test_scan_print_residue")
    return True


def test_scan_todo_comment() -> bool:
    """TODO comment."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text("# TODO: implement\nx = 1\n", encoding="utf-8")
        r = scan_project(tmp, "t")
        assert any(f["rule_id"] == "AE-004" for f in r.blue_findings)
    print("  [PASS] test_scan_todo_comment")
    return True


def test_scan_long_line() -> bool:
    """超长行."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text("x = '" + "a" * 250 + "'\n", encoding="utf-8")
        r = scan_project(tmp, "t")
        assert any(f["rule_id"] == "AE-005" for f in r.blue_findings)
    print("  [PASS] test_scan_long_line")
    return True


def test_scan_hardcoded_secret() -> bool:
    """硬编码密码."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text('api_key = "sk-1234567890abcdef"\n', encoding="utf-8")
        r = scan_project(tmp, "t")
        assert any(f["rule_id"] == "AE-006" for f in r.red_findings)
    print("  [PASS] test_scan_hardcoded_secret")
    return True


def test_scan_eval_use() -> bool:
    """eval 使用."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.py"
        p.write_text("result = eval(input())\n", encoding="utf-8")
        r = scan_project(tmp, "t")
        assert any(f["rule_id"] == "AE-007" for f in r.red_findings)
    print("  [PASS] test_scan_eval_use")
    return True


def test_scan_large_file() -> bool:
    """超大文件."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "big.py"
        p.write_text("\n" * 1500, encoding="utf-8")
        r = scan_project(tmp, "t")
        assert any(f["rule_id"] == "AE-008" for f in r.blue_findings)
    print("  [PASS] test_scan_large_file")
    return True


def test_scan_skip_dirs() -> bool:
    """跳过 node_modules 等."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        # 实际文件
        (Path(tmp) / "ok.py").write_text("x = 1\n", encoding="utf-8")
        # 应跳过
        skip = Path(tmp) / "node_modules" / "evil.js"
        skip.parent.mkdir(parents=True)
        skip.write_text("eval(user_input)\n", encoding="utf-8")
        (Path(tmp) / "__pycache__").mkdir()
        (Path(tmp) / "__pycache__" / "x.pyc").write_text("x = 1", encoding="utf-8")
        r = scan_project(tmp, "t")
        # 只 1 个文件
        assert r.files_scanned == 1
    print("  [PASS] test_scan_skip_dirs")
    return True


def test_scan_typescript() -> bool:
    """扫 .ts/.tsx."""
    from mg.aegis.cross_scan import scan_project
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "a.ts").write_text("const x = 1;\n", encoding="utf-8")
        (Path(tmp) / "b.tsx").write_text("export const C = () => null;\n", encoding="utf-8")
        r = scan_project(tmp, "t")
        assert r.files_scanned == 2
    print("  [PASS] test_scan_typescript")
    return True


def test_scan_not_found() -> bool:
    """项目路径不存在."""
    from mg.aegis.cross_scan import scan_project
    r = scan_project("/tmp/nonexistent_999", "nope")
    assert r.crash_count == 1
    assert "not found" in r.crash_log[0]
    print("  [PASS] test_scan_not_found")
    return True


def test_scan_multiple() -> bool:
    """多项目扫."""
    from mg.aegis.cross_scan import scan_multiple
    with tempfile.TemporaryDirectory() as tmp:
        p1 = Path(tmp) / "p1"
        p2 = Path(tmp) / "p2"
        p1.mkdir(); p2.mkdir()
        (p1 / "a.py").write_text("print(1)\n", encoding="utf-8")
        (p2 / "b.py").write_text("x = 1\n", encoding="utf-8")
        results = scan_multiple([("p1", p1), ("p2", p2)])
        assert len(results) == 2
    print("  [PASS] test_scan_multiple")
    return True


def test_result_to_dict() -> bool:
    """AegisCrossScanResult.to_dict."""
    from mg.aegis.cross_scan import scan_project
    r = scan_project(ROOT, "mg")
    d = r.to_dict()
    assert "project_name" in d
    assert "red_count" in d
    print(f"  [PASS] test_result_to_dict (red={d['red_count']}, blue={d['blue_count']})")
    return True


def test_render_report() -> bool:
    """render_report."""
    from mg.aegis.cross_scan import scan_project, render_report
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "a.py").write_text("eval(1)\n", encoding="utf-8")
        results = [scan_project(tmp, "demo")]
        md = render_report(results)
        assert "# AEGIS" in md
        assert "Red" in md
    print("  [PASS] test_render_report")
    return True


def test_save_report() -> bool:
    """save_report 写文件."""
    from mg.aegis.cross_scan import scan_project, save_report
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "a.py").write_text("x = 1\n", encoding="utf-8")
        out = Path(tmp) / "out"
        results = [scan_project(tmp, "demo")]
        save_report(results, out)
        assert (Path(tmp) / "out.json").exists()
        assert (Path(tmp) / "out.md").exists()
    print("  [PASS] test_save_report")
    return True


def test_scan_real_mg_no_crash() -> bool:
    """扫真实 mg/ 不崩."""
    from mg.aegis.cross_scan import scan_project
    r = scan_project(ROOT / "mg", "mg")
    assert r.crash_count == 0
    assert r.files_scanned > 100
    print(f"  [PASS] test_scan_real_mg_no_crash ({r.files_scanned} files, {r.duration_ms}ms)")
    return True


def test_scan_apps() -> bool:
    """扫 apps/."""
    from mg.aegis.cross_scan import scan_project
    apps = ROOT / "apps"
    if apps.exists():
        r = scan_project(apps, "apps")
        print(f"  apps/: {r.files_scanned} files, {len(r.red_findings)} red, {len(r.blue_findings)} blue")
    else:
        r = scan_project(ROOT, "all")
    assert r.crash_count == 0
    print("  [PASS] test_scan_apps")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W29 AEGIS Cross-Project Scan Tests")
    print("=" * 60)
    tests = [
        test_scan_clean_project,
        test_scan_bare_except,
        test_scan_except_pass,
        test_scan_print_residue,
        test_scan_todo_comment,
        test_scan_long_line,
        test_scan_hardcoded_secret,
        test_scan_eval_use,
        test_scan_large_file,
        test_scan_skip_dirs,
        test_scan_typescript,
        test_scan_not_found,
        test_scan_multiple,
        test_result_to_dict,
        test_render_report,
        test_save_report,
        test_scan_real_mg_no_crash,
        test_scan_apps,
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
        print("[OK] All Cross-Scan tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
