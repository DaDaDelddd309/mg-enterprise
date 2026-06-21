"""R1 code reviewer 测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_review_finding_to_dict() -> bool:
    """ReviewFinding.to_dict."""
    from mg.review import ReviewFinding, ReviewSeverity
    f = ReviewFinding(rule_id="R-X", title="t", file="x.py", line=10, severity=ReviewSeverity.HIGH)
    d = f.to_dict()
    assert d["rule_id"] == "R-X"
    assert d["severity"] == "high"
    print("  [PASS] test_review_finding_to_dict")
    return True


def test_severity_enum() -> bool:
    """ReviewSeverity 4 态."""
    from mg.review import ReviewSeverity
    assert ReviewSeverity.CRITICAL.value == "critical"
    assert ReviewSeverity.HIGH.value == "high"
    assert ReviewSeverity.MEDIUM.value == "medium"
    assert ReviewSeverity.LOW.value == "low"
    print("  [PASS] test_severity_enum")
    return True


def test_naming_snake_case() -> bool:
    """function 命名."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("def my_func():\n    pass\n")
        p = f.name
    fs = review_file(Path(p))
    # 合法
    assert not any(f.rule_id == "R-N01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_naming_snake_case")
    return True


def test_naming_violation() -> bool:
    """function 命名违规."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("def MyFunc():\n    pass\n")
        p = f.name
    fs = review_file(Path(p))
    # 大写开头, 不以 _ 开头 -> 警告
    assert any(f.rule_id == "R-N01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_naming_violation")
    return True


def test_complexity_long() -> bool:
    """函数过长."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        body = "    x = {i}\n" * 60
        f.write(f"def long():\n{body}")
        p = f.name
    fs = review_file(Path(p))
    assert any(f.rule_id == "R-C01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_complexity_long")
    return True


def test_complexity_short() -> bool:
    """短函数无警告."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("def short():\n    return 1\n")
        p = f.name
    fs = review_file(Path(p))
    assert not any(f.rule_id == "R-C01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_complexity_short")
    return True


def test_duplicate_except() -> bool:
    """重复 except."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
try:
    x = 1
except ValueError:
    pass
except ValueError:
    pass
""")
        p = f.name
    fs = review_file(Path(p))
    assert any(f.rule_id == "R-E01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_duplicate_except")
    return True


def test_module_state() -> bool:
    """模块级可变状态."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("foo = []\nbar = {}\n")
        p = f.name
    fs = review_file(Path(p))
    assert any(f.rule_id == "R-S01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_module_state")
    return True


def test_module_state_constant_ok() -> bool:
    """UPPER 常量不算."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("MAX = 100\n_NAMES = {}\n")
        p = f.name
    fs = review_file(Path(p))
    assert not any(f.rule_id == "R-S01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_module_state_constant_ok")
    return True


def test_missing_docstring() -> bool:
    """缺失 docstring."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("def foo():\n    return 1\n")
        p = f.name
    fs = review_file(Path(p))
    assert any(f.rule_id == "R-D01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_missing_docstring")
    return True


def test_docstring_ok() -> bool:
    """有 docstring."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write('def foo():\n    """hi."""\n    return 1\n')
        p = f.name
    fs = review_file(Path(p))
    assert not any(f.rule_id == "R-D01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_docstring_ok")
    return True


def test_print_residue() -> bool:
    """print 残留."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write('print("hi")\n')
        p = f.name
    fs = review_file(Path(p))
    assert any(f.rule_id == "R-P01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_print_residue")
    return True


def test_broad_except_base() -> bool:
    """except BaseException."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
try:
    x = 1
except BaseException:
    pass
""")
        p = f.name
    fs = review_file(Path(p))
    assert any(f.rule_id == "R-B01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_broad_except_base")
    return True


def test_broad_except_exception_ok() -> bool:
    """except Exception 不算太宽."""
    from mg.review import review_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
try:
    x = 1
except Exception:
    pass
""")
        p = f.name
    fs = review_file(Path(p))
    assert not any(f.rule_id == "R-B01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_broad_except_exception_ok")
    return True


def test_review_paths() -> bool:
    """多文件审查."""
    from mg.review import review_paths
    files = []
    for code in ['def f1():\n    pass\n', 'print("x")\n']:
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
            f.write(code)
            files.append(Path(f.name))
    fs = review_paths(files)
    assert len(fs) >= 1
    for f in files:
        f.unlink()
    print("  [PASS] test_review_paths")
    return True


def test_by_severity() -> bool:
    """by_severity 统计."""
    from mg.review import by_severity, ReviewFinding, ReviewSeverity
    fs = [
        ReviewFinding("R1", "t", "x", 1, ReviewSeverity.HIGH),
        ReviewFinding("R1", "t", "x", 2, ReviewSeverity.HIGH),
        ReviewFinding("R1", "t", "x", 3, ReviewSeverity.MEDIUM),
    ]
    cnt = by_severity(fs)
    assert cnt["high"] == 2
    assert cnt["medium"] == 1
    print("  [PASS] test_by_severity")
    return True


def test_by_rule() -> bool:
    """by_rule 统计."""
    from mg.review import by_rule, ReviewFinding, ReviewSeverity
    fs = [
        ReviewFinding("R-N01", "t", "x", 1, ReviewSeverity.LOW),
        ReviewFinding("R-N01", "t", "x", 2, ReviewSeverity.LOW),
        ReviewFinding("R-C01", "t", "x", 3, ReviewSeverity.MEDIUM),
    ]
    cnt = by_rule(fs)
    assert cnt["R-N01"] == 2
    assert cnt["R-C01"] == 1
    print("  [PASS] test_by_rule")
    return True


def test_real_mg_scan() -> bool:
    """真实 MG 扫描 (回归)."""
    from mg.review import review_paths
    files = list(Path(r"D:\MG_MGX\mg").glob("*.py"))
    fs = review_paths(files)
    # 不崩即可
    assert isinstance(fs, list)
    print(f"  [PASS] test_real_mg_scan ({len(fs)} findings)")
    return True


def main() -> int:
    print("=" * 60)
    print("MG R1 Code Reviewer Tests")
    print("=" * 60)
    tests = [
        test_review_finding_to_dict,
        test_severity_enum,
        test_naming_snake_case,
        test_naming_violation,
        test_complexity_long,
        test_complexity_short,
        test_duplicate_except,
        test_module_state,
        test_module_state_constant_ok,
        test_missing_docstring,
        test_docstring_ok,
        test_print_residue,
        test_broad_except_base,
        test_broad_except_exception_ok,
        test_review_paths,
        test_by_severity,
        test_by_rule,
        test_real_mg_scan,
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
        print("[OK] All Reviewer tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
