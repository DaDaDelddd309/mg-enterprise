"""W17 taint analysis 测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_taint_source_input_to_eval() -> bool:
    """input() -> eval() 污染路径."""
    from mg.taint import analyze_source
    src = """
def bad():
    x = input("name: ")
    return eval(x)
"""
    paths = analyze_source(src)
    assert len(paths) >= 1, f"expected taint path, got {paths}"
    p = paths[0]
    assert p.sink.name == "eval"
    assert p.source.name == "input"
    assert p.taint_kind if hasattr(p, "taint_kind") else True
    print("  [PASS] test_taint_source_input_to_eval")
    return True


def test_taint_subprocess() -> bool:
    """input() -> os.system / subprocess.run."""
    from mg.taint import analyze_source
    src = """
import os, subprocess
def bad():
    cmd = input("cmd: ")
    os.system(cmd)
    subprocess.run(cmd, shell=True)
"""
    paths = analyze_source(src)
    sinks = {p.sink.name for p in paths}
    assert "os.system" in sinks
    assert any(s.startswith("subprocess") for s in sinks)
    print("  [PASS] test_taint_subprocess")
    return True


def test_taint_sql_injection() -> bool:
    """input() -> cursor.execute 拼接."""
    from mg.taint import analyze_source
    src = """
def bad(db):
    uid = input("id: ")
    db.cursor().execute(f"SELECT * FROM users WHERE id={uid}")
"""
    paths = analyze_source(src)
    # execute 通用 sink (覆盖 cursor.execute / cur.execute / execute 等)
    assert any(p.sink.name in ("cursor.execute", "execute") for p in paths)
    print("  [PASS] test_taint_sql_injection")
    return True


def test_taint_safe_int_cast() -> bool:
    """int() 净化后, sink 不报警."""
    from mg.taint import analyze_source
    src = """
def safe(n):
    x = int(input("n: "))
    return eval(str(x))
"""
    paths = analyze_source(src)
    # int() 净化后 eval 收到 str, 应被标 sanitized
    if paths:
        assert all(p.sanitized for p in paths), "should be sanitized"
    print("  [PASS] test_taint_safe_int_cast")
    return True


def test_taint_yaml_load() -> bool:
    """input() -> yaml.load."""
    from mg.taint import analyze_source
    src = """
import yaml
def bad():
    data = input("yaml: ")
    return yaml.load(data)
"""
    paths = analyze_source(src)
    assert any(p.sink.name == "yaml.load" for p in paths)
    print("  [PASS] test_taint_yaml_load")
    return True


def test_taint_pickle_loads() -> bool:
    """input() -> pickle.loads."""
    from mg.taint import analyze_source
    src = """
import pickle
def bad():
    blob = input("blob: ")
    return pickle.loads(blob)
"""
    paths = analyze_source(src)
    assert any(p.sink.name == "pickle.loads" for p in paths)
    print("  [PASS] test_taint_pickle_loads")
    return True


def test_taint_no_source_no_alert() -> bool:
    """没有 source 不会有 taint path."""
    from mg.taint import analyze_source
    src = """
def safe(x):
    return eval(x)  # x 是参数, 不知道来源
"""
    paths = analyze_source(src)
    # eval 是 sink, 但 x 是参数, 我们不追踪参数, 所以无 path
    assert paths == []
    print("  [PASS] test_taint_no_source_no_alert")
    return True


def test_taint_file_source() -> bool:
    """open() -> eval() 污染."""
    from mg.taint import analyze_source
    src = """
def bad():
    f = open("data.txt")
    data = f.read()
    return eval(data)
"""
    paths = analyze_source(src)
    # open() 是 source
    assert len(paths) >= 1
    print("  [PASS] test_taint_file_source")
    return True


def test_taint_env_source() -> bool:
    """os.environ.get -> subprocess."""
    from mg.taint import analyze_source
    src = """
import os
def bad():
    p = os.environ.get("PATH")
    return os.system(p)
"""
    paths = analyze_source(src)
    assert any(p.sink.name == "os.system" for p in paths)
    print("  [PASS] test_taint_env_source")
    return True


def test_taint_severity_levels() -> bool:
    """sink 严重度分级."""
    from mg.taint import analyze_source, Severity
    src = """
def bad():
    x = input("x: ")
    eval(x)            # CRITICAL
    os.system(x)       # CRITICAL
    pickle.loads(x)    # HIGH
"""
    paths = analyze_source(src)
    sevs = {p.severity for p in paths}
    assert Severity.CRITICAL in sevs
    assert Severity.HIGH in sevs
    print("  [PASS] test_taint_severity_levels")
    return True


def test_taint_to_dict() -> bool:
    """TaintPath.to_dict 输出结构."""
    from mg.taint import analyze_source
    src = """
def bad():
    x = input("x: ")
    eval(x)
"""
    paths = analyze_source(src)
    assert len(paths) >= 1
    d = paths[0].to_dict()
    assert "source" in d
    assert "sink" in d
    assert "sink_kind" in d
    assert "severity" in d
    assert "steps" in d
    assert d["sink_kind"] == "exec"
    print("  [PASS] test_taint_to_dict")
    return True


def test_taint_severity_count() -> bool:
    """severity_count 统计."""
    from mg.taint import analyze_source, severity_count
    src = """
def bad():
    x = input("x: ")
    eval(x)
    os.system(x)
    pickle.loads(x)
"""
    paths = analyze_source(src)
    cnt = severity_count(paths)
    assert cnt["critical"] >= 2
    assert cnt["high"] >= 1
    print("  [PASS] test_taint_severity_count")
    return True


def test_taint_analyze_file() -> bool:
    """analyze_file 整文件分析."""
    from mg.taint import analyze_file
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write("""
def f1():
    x = input("a: ")
    eval(x)

def f2():
    y = input("b: ")
    os.system(y)

def f3():
    return 42
""")
        p = f.name
    paths = analyze_file(Path(p))
    assert len(paths) >= 2
    Path(p).unlink()
    print("  [PASS] test_taint_analyze_file")
    return True


def test_taint_scan_paths() -> bool:
    """scan_paths 多个文件."""
    from mg.taint import scan_paths
    files = []
    for code in [
        "def a():\n    x = input('a:')\n    eval(x)\n",
        "def b():\n    y = input('b:')\n    os.system(y)\n",
    ]:
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
            f.write(code)
            files.append(Path(f.name))
    paths = scan_paths(files)
    assert len(paths) >= 2
    for f in files:
        f.unlink()
    print("  [PASS] test_taint_scan_paths")
    return True


def test_taint_safe_str_is_not_sanitizer() -> bool:
    """str() 不算 sanitizer (eval(str(x)) 仍危险)."""
    from mg.taint import analyze_source
    src = """
def bad():
    x = input("x: ")
    s = str(x)
    return eval(s)
"""
    paths = analyze_source(src)
    # str 不是 sanitizer, 应有 path
    assert len(paths) >= 1
    print("  [PASS] test_taint_safe_str_is_not_sanitizer")
    return True


def test_taint_quote_sanitizer() -> bool:
    """shlex.quote 净化."""
    from mg.taint import analyze_source
    src = """
import shlex
def safe():
    x = input("x: ")
    q = shlex.quote(x)
    return __import__('os').system(q)
"""
    paths = analyze_source(src)
    # shlex.quote 应净化, 所有 path 应标 sanitized
    if paths:
        assert all(p.sanitized for p in paths)
    print("  [PASS] test_taint_quote_sanitizer")
    return True


def test_taint_multiple_sources() -> bool:
    """多 source 都能追踪."""
    from mg.taint import analyze_source
    src = """
import os
def bad():
    a = input("a: ")
    b = os.environ.get("B")
    eval(a)
    eval(b)
"""
    paths = analyze_source(src)
    assert len(paths) >= 2
    sources = {p.source.name for p in paths}
    assert "input" in sources
    assert "os.environ.get" in sources
    print("  [PASS] test_taint_multiple_sources")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W17 Taint Analysis Tests")
    print("=" * 60)
    tests = [
        test_taint_source_input_to_eval,
        test_taint_subprocess,
        test_taint_sql_injection,
        test_taint_safe_int_cast,
        test_taint_yaml_load,
        test_taint_pickle_loads,
        test_taint_no_source_no_alert,
        test_taint_file_source,
        test_taint_env_source,
        test_taint_severity_levels,
        test_taint_to_dict,
        test_taint_severity_count,
        test_taint_analyze_file,
        test_taint_scan_paths,
        test_taint_safe_str_is_not_sanitizer,
        test_taint_quote_sanitizer,
        test_taint_multiple_sources,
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
        print("[OK] All Taint tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
