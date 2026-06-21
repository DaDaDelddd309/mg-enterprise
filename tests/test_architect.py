"""R2 architect 测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_arch_severity_enum() -> bool:
    """ArchSeverity 3 态."""
    from mg.architect import ArchSeverity
    assert ArchSeverity.HIGH.value == "high"
    assert ArchSeverity.MEDIUM.value == "medium"
    assert ArchSeverity.LOW.value == "low"
    print("  [PASS] test_arch_severity_enum")
    return True


def test_arch_finding_to_dict() -> bool:
    """ArchFinding.to_dict."""
    from mg.architect import ArchFinding, ArchSeverity
    f = ArchFinding("A-X", "t", "x.py", ArchSeverity.HIGH, "d")
    d = f.to_dict()
    assert d["rule_id"] == "A-X"
    assert d["severity"] == "high"
    assert d["detail"] == "d"
    print("  [PASS] test_arch_finding_to_dict")
    return True


def test_arch_report_init() -> bool:
    """ArchReport 默认空."""
    from mg.architect import ArchReport
    r = ArchReport()
    assert r.findings == []
    assert r.cycles == []
    assert r.total_modules == 0
    print("  [PASS] test_arch_report_init")
    return True


def test_build_import_graph() -> bool:
    """build_import_graph."""
    from mg.architect import build_import_graph
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "a.py").write_text("import b\nfrom c import d\n", encoding="utf-8")
        Path(tmp, "b.py").write_text("", encoding="utf-8")
        Path(tmp, "c.py").write_text("", encoding="utf-8")
        g = build_import_graph(Path(tmp))
        assert "b" in g["a"]
        assert "c" in g["a"]
    print("  [PASS] test_build_import_graph")
    return True


def test_find_cycles_simple() -> bool:
    """环 a -> b -> a."""
    from mg.architect import find_cycles
    g = {"a": {"b"}, "b": {"a"}}
    cyc = find_cycles(g)
    assert len(cyc) >= 1
    print("  [PASS] test_find_cycles_simple")
    return True


def test_find_cycles_no() -> bool:
    """无环."""
    from mg.architect import find_cycles
    g = {"a": {"b"}, "b": {"c"}, "c": set()}
    assert find_cycles(g) == []
    print("  [PASS] test_find_cycles_no")
    return True


def test_find_cycles_self() -> bool:
    """自环 a -> a."""
    from mg.architect import find_cycles
    g = {"a": {"a"}}
    cyc = find_cycles(g)
    assert len(cyc) >= 1
    print("  [PASS] test_find_cycles_self")
    return True


def test_module_size_ok() -> bool:
    """小模块不报."""
    from mg.architect import check_module_size
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("x = 1\n" * 10)
        p = f.name
    fs = check_module_size(Path(p), p)
    assert fs == []
    Path(p).unlink()
    print("  [PASS] test_module_size_ok")
    return True


def test_module_size_too_large() -> bool:
    """大模块报警."""
    from mg.architect import check_module_size
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("x = 1\n" * 600)
        p = f.name
    fs = check_module_size(Path(p), p)
    assert any(f.rule_id == "A-S01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_module_size_too_large")
    return True


def test_module_complexity_too_many_classes() -> bool:
    """类过多."""
    from mg.architect import check_module_complexity
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("\n".join([f"class C{i}: pass" for i in range(20)]))
        p = f.name
    fs = check_module_complexity(Path(p), p)
    assert any(f.rule_id == "A-S02" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_module_complexity_too_many_classes")
    return True


def test_module_complexity_too_many_funcs() -> bool:
    """函数过多."""
    from mg.architect import check_module_complexity
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("\n".join([f"def f{i}(): pass" for i in range(50)]))
        p = f.name
    fs = check_module_complexity(Path(p), p)
    assert any(f.rule_id == "A-S03" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_module_complexity_too_many_funcs")
    return True


def test_god_module() -> bool:
    """God module."""
    from mg.architect import check_god_module
    stats = {"big": {"loc": 5000, "classes": 20, "funcs": 50}}
    fs = check_god_module(stats)
    assert any(f.rule_id == "A-G01" for f in fs)
    print("  [PASS] test_god_module")
    return True


def test_god_module_small_ok() -> bool:
    """小模块不算 god."""
    from mg.architect import check_god_module
    stats = {"small": {"loc": 100, "classes": 2, "funcs": 5}}
    assert check_god_module(stats) == []
    print("  [PASS] test_god_module_small_ok")
    return True


def test_high_coupling() -> bool:
    """高扇出."""
    from mg.architect import check_high_coupling
    g = {"hub": {f"m{i}" for i in range(20)}}
    fs = check_high_coupling(g, max_fanout=10)
    assert any(f.rule_id == "A-C01" for f in fs)
    print("  [PASS] test_high_coupling")
    return True


def test_high_coupling_ok() -> bool:
    """扇出正常."""
    from mg.architect import check_high_coupling
    g = {"a": {"b", "c"}}
    assert check_high_coupling(g, max_fanout=10) == []
    print("  [PASS] test_high_coupling_ok")
    return True


def test_check_cycles_in_code() -> bool:
    """cycle -> finding."""
    from mg.architect import check_cycles_in_code
    fs = check_cycles_in_code([["a", "b", "a"]])
    assert len(fs) == 1
    assert fs[0].rule_id == "A-CYC"
    print("  [PASS] test_check_cycles_in_code")
    return True


def test_analyze_real_mg() -> bool:
    """真实 MG 架构分析."""
    from mg.architect import analyze
    r = analyze(Path(r"D:\MG_MGX\mg"))
    assert r.total_modules > 50
    assert r.total_loc > 5000
    print(f"  [PASS] test_analyze_real_mg ({r.total_modules} modules, {r.total_loc} LOC)")
    return True


def test_analyze_to_dict() -> bool:
    """analyze to_dict 完整."""
    from mg.architect import analyze
    r = analyze(Path(r"D:\MG_MGX\mg"))
    d = r.to_dict()
    assert "findings" in d
    assert "cycles" in d
    assert "fan_out" in d
    assert "fan_in" in d
    print("  [PASS] test_analyze_to_dict")
    return True


def main() -> int:
    print("=" * 60)
    print("MG R2 Architect Tests")
    print("=" * 60)
    tests = [
        test_arch_severity_enum,
        test_arch_finding_to_dict,
        test_arch_report_init,
        test_build_import_graph,
        test_find_cycles_simple,
        test_find_cycles_no,
        test_find_cycles_self,
        test_module_size_ok,
        test_module_size_too_large,
        test_module_complexity_too_many_classes,
        test_module_complexity_too_many_funcs,
        test_god_module,
        test_god_module_small_ok,
        test_high_coupling,
        test_high_coupling_ok,
        test_check_cycles_in_code,
        test_analyze_real_mg,
        test_analyze_to_dict,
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
        print("[OK] All Architect tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
