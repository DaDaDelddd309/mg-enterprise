"""W18 SAST 进阶测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_ptype_enum() -> bool:
    """PType 枚举."""
    from mg.sast_advanced import PType
    assert PType.INT.value == "int"
    assert PType.STR.value == "str"
    assert PType.LIST.value == "list"
    assert PType.NONE.value == "None"
    print("  [PASS] test_ptype_enum")
    return True


def test_type_flow_basic() -> bool:
    """literal type 推断."""
    from mg.sast_advanced import TypeFlowAnalyzer, PType
    import ast
    src = """
a = 1
b = "hello"
c = [1, 2, 3]
d = {"k": 1}
e = None
f = True
"""
    t = TypeFlowAnalyzer()
    tree = ast.parse(src)
    t.visit(tree)
    assert t.env["a"] == PType.INT
    assert t.env["b"] == PType.STR
    assert t.env["c"] == PType.LIST
    assert t.env["d"] == PType.DICT
    assert t.env["e"] == PType.NONE
    assert t.env["f"] == PType.BOOL
    print("  [PASS] test_type_flow_basic")
    return True


def test_type_flow_propagate() -> bool:
    """赋值链 propagate."""
    from mg.sast_advanced import TypeFlowAnalyzer, PType
    import ast
    src = """
x = 42
y = x
"""
    t = TypeFlowAnalyzer()
    t.visit(ast.parse(src))
    assert t.env["x"] == PType.INT
    assert t.env["y"] == PType.INT
    print("  [PASS] test_type_flow_propagate")
    return True


def test_cross_file_resolver() -> bool:
    """跨文件 import 解析."""
    from mg.sast_advanced import CrossFileResolver
    with tempfile.TemporaryDirectory() as tmp:
        # 造 mg/auth.py
        auth = Path(tmp) / "auth.py"
        auth.write_text("# auth", encoding="utf-8")
        # 在 mg/other.py 中 from . import auth
        other = Path(tmp) / "other.py"
        other.write_text("# other", encoding="utf-8")
        r = CrossFileResolver(Path(tmp))
        p = r.resolve("auth", other)
        assert p is not None
        assert p.name == "auth.py"
    print("  [PASS] test_cross_file_resolver")
    return True


def test_p001_pydantic_miss() -> bool:
    """P001 Pydantic model_validate(dict)."""
    from mg.sast_advanced import scan_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
from pydantic import BaseModel
class User(BaseModel):
    name: str
u = User.model_validate({"name": "x"})
""")
        p = f.name
    findings = scan_file(Path(p))
    p001 = [f for f in findings if f.rule_id == "P001"]
    assert len(p001) >= 1
    Path(p).unlink()
    print("  [PASS] test_p001_pydantic_miss")
    return True


def test_p002_none_deref() -> bool:
    """P002 None deref."""
    from mg.sast_advanced import scan_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
def f(x):
    if x is None:
        return
    return x.upper()
""")
        p = f.name
    findings = scan_file(Path(p))
    p002 = [f for f in findings if f.rule_id == "P002"]
    assert len(p002) >= 1
    assert p002[0].title.startswith("Possible None")
    Path(p).unlink()
    print("  [PASS] test_p002_none_deref")
    return True


def test_p003_list_index_oob() -> bool:
    """P003 list index 越界."""
    from mg.sast_advanced import scan_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
xs = [1, 2, 3]
y = xs[10]
""")
        p = f.name
    findings = scan_file(Path(p))
    p003 = [f for f in findings if f.rule_id == "P003"]
    assert len(p003) >= 1
    assert "10" in p003[0].title
    Path(p).unlink()
    print("  [PASS] test_p003_list_index_oob")
    return True


def test_p004_bare_except() -> bool:
    """P004 bare except."""
    from mg.sast_advanced import scan_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
try:
    x = 1
except:
    pass
""")
        p = f.name
    findings = scan_file(Path(p))
    p004 = [f for f in findings if f.rule_id == "P004"]
    assert len(p004) >= 1
    Path(p).unlink()
    print("  [PASS] test_p004_bare_except")
    return True


def test_p005_import_shadow() -> bool:
    """P005 import shadow builtin."""
    from mg.sast_advanced import scan_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
from os import open
""")
        p = f.name
    findings = scan_file(Path(p))
    p005 = [f for f in findings if f.rule_id == "P005"]
    assert len(p005) >= 1
    assert "open" in p005[0].title
    Path(p).unlink()
    print("  [PASS] test_p005_import_shadow")
    return True


def test_scan_file_clean() -> bool:
    """干净代码无 finding."""
    from mg.sast_advanced import scan_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
def f(x: int) -> int:
    return x + 1
""")
        p = f.name
    findings = scan_file(Path(p))
    assert findings == []
    Path(p).unlink()
    print("  [PASS] test_scan_file_clean")
    return True


def test_scan_paths_multiple() -> bool:
    """scan_paths 多个文件."""
    from mg.sast_advanced import scan_paths
    files = []
    for code in [
        "try:\n    pass\nexcept:\n    pass\n",
        "from os import open\n",
    ]:
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
            f.write(code)
            files.append(Path(f.name))
    findings = scan_paths(files)
    assert len(findings) >= 2
    for f in files:
        f.unlink()
    print("  [PASS] test_scan_paths_multiple")
    return True


def test_by_rule() -> bool:
    """by_rule 统计."""
    from mg.sast_advanced import by_rule
    fs = [
        type("F", (), {"rule_id": "P001", "title": "x", "file": "a", "line": 1,
                       "severity": "low", "snippet": "", "detail": {}})(),
        type("F", (), {"rule_id": "P001", "title": "x", "file": "a", "line": 2,
                       "severity": "low", "snippet": "", "detail": {}})(),
        type("F", (), {"rule_id": "P004", "title": "x", "file": "a", "line": 3,
                       "severity": "medium", "snippet": "", "detail": {}})(),
    ]
    counts = by_rule(fs)
    assert counts == {"P001": 2, "P004": 1}
    print("  [PASS] test_by_rule")
    return True


def test_pfinding_to_dict() -> bool:
    """PFinding.to_dict 完整."""
    from mg.sast_advanced import PFinding, PRuleSeverity
    f = PFinding(
        rule_id="P001", title="test", file="x.py", line=10,
        severity=PRuleSeverity.MEDIUM, snippet="y = 1", detail={"k": "v"},
    )
    d = f.to_dict()
    assert d["rule_id"] == "P001"
    assert d["severity"] == "medium"
    assert d["detail"] == {"k": "v"}
    print("  [PASS] test_pfinding_to_dict")
    return True


def test_p002_no_alert_when_safe() -> bool:
    """P002 没有 None check 不报警."""
    from mg.sast_advanced import scan_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
def f(x):
    return x.upper()  # 不知道 x 是不是 None
""")
        p = f.name
    findings = scan_file(Path(p))
    p002 = [f for f in findings if f.rule_id == "P002"]
    assert p002 == []  # 没有 is None check, 不报
    Path(p).unlink()
    print("  [PASS] test_p002_no_alert_when_safe")
    return True


def test_p003_safe_index() -> bool:
    """P003 范围内 index 不报."""
    from mg.sast_advanced import scan_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
xs = [1, 2, 3]
y = xs[1]  # 合法
""")
        p = f.name
    findings = scan_file(Path(p))
    p003 = [f for f in findings if f.rule_id == "P003"]
    assert p003 == []
    Path(p).unlink()
    print("  [PASS] test_p003_safe_index")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W18 SAST 进阶 Tests")
    print("=" * 60)
    tests = [
        test_ptype_enum,
        test_type_flow_basic,
        test_type_flow_propagate,
        test_cross_file_resolver,
        test_p001_pydantic_miss,
        test_p002_none_deref,
        test_p003_list_index_oob,
        test_p004_bare_except,
        test_p005_import_shadow,
        test_scan_file_clean,
        test_scan_paths_multiple,
        test_by_rule,
        test_pfinding_to_dict,
        test_p002_no_alert_when_safe,
        test_p003_safe_index,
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
        print("[OK] All SAST advanced tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
