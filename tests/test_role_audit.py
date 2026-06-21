"""R3-R20 多角色审计引擎测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


# ============== R3 Backend ==============

def test_backend_thread_safety() -> bool:
    """线程安全."""
    from mg.role_audit import check_thread_safety
    import ast
    src = "foo = []\n"
    tree = ast.parse(src)
    fs = check_thread_safety(tree, "x.py")
    assert any(f.rule_id == "B-T01" for f in fs)
    print("  [PASS] test_backend_thread_safety")
    return True


def test_backend_thread_safety_with_lock() -> bool:
    """有 lock 不报."""
    from mg.role_audit import check_thread_safety
    import ast
    src = "foo = []\nimport threading\nlock = threading.Lock()\n"
    tree = ast.parse(src)
    fs = check_thread_safety(tree, "x.py")
    assert not any(f.rule_id == "B-T01" for f in fs)
    print("  [PASS] test_backend_thread_safety_with_lock")
    return True


def test_backend_blocking_io() -> bool:
    """async 里 blocking requests."""
    from mg.role_audit import check_blocking_io
    import ast
    src = """
async def f():
    return requests.get("http://x")
"""
    tree = ast.parse(src)
    fs = check_blocking_io(tree, "x.py")
    assert any(f.rule_id == "B-B01" for f in fs)
    print("  [PASS] test_backend_blocking_io")
    return True


def test_backend_missing_timeout() -> bool:
    """requests 无 timeout."""
    from mg.role_audit import check_missing_timeout
    import ast
    src = "requests.get('http://x')\n"
    tree = ast.parse(src)
    fs = check_missing_timeout(tree, "x.py")
    assert any(f.rule_id == "B-T02" for f in fs)
    print("  [PASS] test_backend_missing_timeout")
    return True


def test_backend_timeout_ok() -> bool:
    """requests 有 timeout."""
    from mg.role_audit import check_missing_timeout
    import ast
    src = "requests.get('http://x', timeout=5)\n"
    tree = ast.parse(src)
    fs = check_missing_timeout(tree, "x.py")
    assert not any(f.rule_id == "B-T02" for f in fs)
    print("  [PASS] test_backend_timeout_ok")
    return True


# ============== R4 Frontend/UX ==============

def test_frontend_console_log() -> bool:
    """console.log 残留."""
    from mg.role_audit import check_console_log
    with tempfile.NamedTemporaryFile(suffix=".js", delete=False, mode="w", encoding="utf-8") as f:
        f.write('console.log("hi")\n')
        p = f.name
    fs = check_console_log(Path(p), p)
    assert any(f.rule_id == "U-C01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_frontend_console_log")
    return True


def test_frontend_no_console_log_in_py() -> bool:
    """Python 文件不查 console.log."""
    from mg.role_audit import check_console_log
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
        f.write('console.log("hi")\n')
        p = f.name
    fs = check_console_log(Path(p), p)
    assert fs == []
    Path(p).unlink()
    print("  [PASS] test_frontend_no_console_log_in_py")
    return True


# ============== R5/R6 SRE / Incident ==============

def test_sre_no_healthcheck() -> bool:
    """daemon 缺 healthcheck."""
    from mg.role_audit import check_no_healthcheck
    import ast
    src = 'if __name__ == "__main__": pass\n'
    tree = ast.parse(src)
    fs = check_no_healthcheck(tree, "x.py")
    assert any(f.rule_id == "S-H01" for f in fs)
    print("  [PASS] test_sre_no_healthcheck")
    return True


def test_sre_has_healthcheck() -> bool:
    """有 healthcheck."""
    from mg.role_audit import check_no_healthcheck
    import ast
    src = """
if __name__ == "__main__":
    pass
def health():
    return 'ok'
"""
    tree = ast.parse(src)
    fs = check_no_healthcheck(tree, "x.py")
    assert not any(f.rule_id == "S-H01" for f in fs)
    print("  [PASS] test_sre_has_healthcheck")
    return True


# ============== R7 Security ==============

def test_security_hardcoded_secret() -> bool:
    """硬编码密码."""
    from mg.role_audit import check_hardcoded_secret
    import ast
    src = 'API_KEY = "sk-1234567890abcdef1234"\n'
    tree = ast.parse(src)
    fs = check_hardcoded_secret(tree, "x.py")
    assert any(f.rule_id == "X-S01" for f in fs)
    print("  [PASS] test_security_hardcoded_secret")
    return True


def test_security_sql_injection() -> bool:
    """SQL 注入."""
    from mg.role_audit import check_sql_injection
    import ast
    src = '''
def bad(db, x):
    db.execute(f"SELECT * FROM t WHERE id={x}")
'''
    tree = ast.parse(src)
    fs = check_sql_injection(tree, "x.py")
    assert any(f.rule_id == "X-S02" for f in fs)
    print("  [PASS] test_security_sql_injection")
    return True


def test_security_path_traversal() -> bool:
    """路径穿越."""
    from mg.role_audit import check_path_traversal
    import ast
    src = '''
def bad(name):
    return open(f"data/{name}").read()
'''
    tree = ast.parse(src)
    fs = check_path_traversal(tree, "x.py")
    assert any(f.rule_id == "X-S03" for f in fs)
    print("  [PASS] test_security_path_traversal")
    return True


# ============== R8 DevEx ==============

def test_devex_no_pyproject() -> bool:
    """缺 pyproject.toml."""
    from mg.role_audit import check_no_pyproject
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_no_pyproject(Path(tmp))
        assert any(f.rule_id == "D-P01" for f in fs)
    print("  [PASS] test_devex_no_pyproject")
    return True


def test_devex_has_pyproject() -> bool:
    """有 pyproject.toml."""
    from mg.role_audit import check_no_pyproject
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "pyproject.toml").write_text("", encoding="utf-8")
        fs = check_no_pyproject(Path(tmp))
        assert fs == []
    print("  [PASS] test_devex_has_pyproject")
    return True


def test_devex_no_readme() -> bool:
    """缺 README."""
    from mg.role_audit import check_no_readme
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_no_readme(Path(tmp))
        assert any(f.rule_id == "D-R01" for f in fs)
    print("  [PASS] test_devex_no_readme")
    return True


def test_devex_no_changelog() -> bool:
    """缺 CHANGELOG."""
    from mg.role_audit import check_no_changelog
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_no_changelog(Path(tmp))
        assert any(f.rule_id == "D-C01" for f in fs)
    print("  [PASS] test_devex_no_changelog")
    return True


def test_devex_no_lockfile() -> bool:
    """缺 lockfile."""
    from mg.role_audit import check_no_lockfile
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "pyproject.toml").write_text("", encoding="utf-8")
        fs = check_no_lockfile(Path(tmp))
        assert any(f.rule_id == "D-L01" for f in fs)
    print("  [PASS] test_devex_no_lockfile")
    return True


# ============== R9 LSP ==============

def test_lsp_large_file() -> bool:
    """大文件索引慢."""
    from mg.role_audit import check_index_speed
    with tempfile.TemporaryDirectory() as tmp:
        big = Path(tmp) / "big.py"
        big.write_text("x = 1\n" * 20000, encoding="utf-8")  # ~120KB
        fs = check_index_speed(Path(tmp))
        assert any(f.rule_id == "L-I01" for f in fs)
    print("  [PASS] test_lsp_large_file")
    return True


# ============== R10 MCP ==============

def test_mcp_no_schema() -> bool:
    """MCP tool 缺 inputSchema."""
    from mg.role_audit import check_mcp_schema
    import ast
    src = '''
@mcp_tool
def my_tool(name):
    """do something"""
    return name
'''
    tree = ast.parse(src)
    fs = check_mcp_schema(tree, "x.py")
    assert any(f.rule_id == "M-S01" for f in fs)
    print("  [PASS] test_mcp_no_schema")
    return True


def test_mcp_with_schema() -> bool:
    """有 schema."""
    from mg.role_audit import check_mcp_schema
    import ast
    src = '''
@mcp_tool
def my_tool(name, input_schema=None):
    return name
'''
    tree = ast.parse(src)
    fs = check_mcp_schema(tree, "x.py")
    assert not any(f.rule_id == "M-S01" for f in fs)
    print("  [PASS] test_mcp_with_schema")
    return True


# ============== R11 Embedded ==============

def test_embedded_heavy_import() -> bool:
    """重型 import."""
    from mg.role_audit import check_heavy_imports
    import ast
    src = "import pandas\nimport torch\n"
    tree = ast.parse(src)
    fs = check_heavy_imports(tree, "x.py")
    assert any(f.rule_id == "E-H01" for f in fs)
    print("  [PASS] test_embedded_heavy_import")
    return True


def test_embedded_no_offline() -> bool:
    """无 build 目录."""
    from mg.role_audit import check_offline_compat
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_offline_compat(Path(tmp))
        assert any(f.rule_id == "E-O01" for f in fs)
    print("  [PASS] test_embedded_no_offline")
    return True


# ============== R12 A11y ==============

def test_a11y_img_no_alt() -> bool:
    """img 缺 alt."""
    from mg.role_audit import check_image_alt
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8") as f:
        f.write('<img src="x.png">\n')
        p = f.name
    fs = check_image_alt(Path(p), p)
    assert any(f.rule_id == "A-A01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_a11y_img_no_alt")
    return True


def test_a11y_img_with_alt() -> bool:
    """img 有 alt."""
    from mg.role_audit import check_image_alt
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8") as f:
        f.write('<img src="x.png" alt="x">\n')
        p = f.name
    fs = check_image_alt(Path(p), p)
    assert fs == []
    Path(p).unlink()
    print("  [PASS] test_a11y_img_with_alt")
    return True


def test_a11y_button_no_label() -> bool:
    """button 无 label."""
    from mg.role_audit import check_button_label
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8") as f:
        f.write('<button></button>\n')
        p = f.name
    fs = check_button_label(Path(p), p)
    assert any(f.rule_id == "A-B01" for f in fs)
    Path(p).unlink()
    print("  [PASS] test_a11y_button_no_label")
    return True


# ============== R13 Data ==============

def test_data_no_migration() -> bool:
    """无 migration."""
    from mg.role_audit import check_no_migration
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "mg").mkdir()
        (Path(tmp) / "mg" / "trend.py").write_text("", encoding="utf-8")
        fs = check_no_migration(Path(tmp))
        assert any(f.rule_id == "T-M01" for f in fs)
    print("  [PASS] test_data_no_migration")
    return True


# ============== R14 Perf ==============

def test_perf_n_plus_one() -> bool:
    """N+1."""
    from mg.role_audit import check_n_plus_one
    import ast
    src = """
for x in xs:
    db.find(x)
"""
    tree = ast.parse(src)
    fs = check_n_plus_one(tree, "x.py")
    assert any(f.rule_id == "P-N01" for f in fs)
    print("  [PASS] test_perf_n_plus_one")
    return True


def test_perf_string_concat() -> bool:
    """字符串循环拼接."""
    from mg.role_audit import check_string_concat_in_loop
    import ast
    src = """
for x in xs:
    s += str(x)
"""
    tree = ast.parse(src)
    fs = check_string_concat_in_loop(tree, "x.py")
    assert any(f.rule_id == "P-S01" for f in fs)
    print("  [PASS] test_perf_string_concat")
    return True


# ============== R15 i18n ==============

def test_i18n_cjk_in_string() -> bool:
    """CJK 字符串."""
    from mg.role_audit import check_unicode_in_user_string
    import ast
    src = 'msg = "你好世界, 这是一段中文"\n'
    tree = ast.parse(src)
    fs = check_unicode_in_user_string(tree, "x.py")
    assert any(f.rule_id == "I-U01" for f in fs)
    print("  [PASS] test_i18n_cjk_in_string")
    return True


def test_i18n_english_ok() -> bool:
    """英文不算."""
    from mg.role_audit import check_unicode_in_user_string
    import ast
    src = 'msg = "hello world"\n'
    tree = ast.parse(src)
    fs = check_unicode_in_user_string(tree, "x.py")
    assert fs == []
    print("  [PASS] test_i18n_english_ok")
    return True


# ============== R16 Tech Writer ==============

def test_writer_no_examples() -> bool:
    """无 examples."""
    from mg.role_audit import check_no_examples
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_no_examples(Path(tmp))
        assert any(f.rule_id == "W-E01" for f in fs)
    print("  [PASS] test_writer_no_examples")
    return True


def test_writer_no_faq() -> bool:
    """无 FAQ."""
    from mg.role_audit import check_no_faq
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_no_faq(Path(tmp))
        assert any(f.rule_id == "W-F01" for f in fs)
    print("  [PASS] test_writer_no_faq")
    return True


# ============== R17 QA ==============

def test_qa_no_assertions() -> bool:
    """测试无 assertion."""
    from mg.role_audit import check_no_assertions
    import ast
    src = "def test_x():\n    pass\n"
    tree = ast.parse(src)
    fs = check_no_assertions(tree, "test_x.py")
    assert any(f.rule_id == "Q-A01" for f in fs)
    print("  [PASS] test_qa_no_assertions")
    return True


def test_qa_with_assertions() -> bool:
    """有 assertion."""
    from mg.role_audit import check_no_assertions
    import ast
    src = "def test_x():\n    assert True\n"
    tree = ast.parse(src)
    fs = check_no_assertions(tree, "test_x.py")
    assert fs == []
    print("  [PASS] test_qa_with_assertions")
    return True


# ============== R18 Compliance ==============

def test_compliance_no_license() -> bool:
    """无 LICENSE."""
    from mg.role_audit import check_no_license
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_no_license(Path(tmp))
        assert any(f.rule_id == "C-L01" for f in fs)
    print("  [PASS] test_compliance_no_license")
    return True


def test_compliance_has_license() -> bool:
    """有 LICENSE."""
    from mg.role_audit import check_no_license
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "LICENSE").write_text("MIT", encoding="utf-8")
        fs = check_no_license(Path(tmp))
        assert fs == []
    print("  [PASS] test_compliance_has_license")
    return True


def test_compliance_pii() -> bool:
    """PII 引用."""
    from mg.role_audit import check_pii_collection
    import ast
    src = 'field = "credit_card"\n'
    tree = ast.parse(src)
    fs = check_pii_collection(tree, "x.py")
    assert any(f.rule_id == "C-P01" for f in fs)
    print("  [PASS] test_compliance_pii")
    return True


# ============== R19 Support ==============

def test_support_vague_error() -> bool:
    """错误信息模糊."""
    from mg.role_audit import check_vague_error
    import ast
    src = "raise ValueError('error')\n"
    tree = ast.parse(src)
    fs = check_vague_error(tree, "x.py")
    assert any(f.rule_id == "S-V01" for f in fs)
    print("  [PASS] test_support_vague_error")
    return True


def test_support_specific_error() -> bool:
    """错误信息具体."""
    from mg.role_audit import check_vague_error
    import ast
    src = 'raise ValueError("user not found in db.users table")\n'
    tree = ast.parse(src)
    fs = check_vague_error(tree, "x.py")
    assert fs == []
    print("  [PASS] test_support_specific_error")
    return True


def test_support_no_issue_template() -> bool:
    """无 issue template."""
    from mg.role_audit import check_no_issue_template
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / ".github").mkdir()
        fs = check_no_issue_template(Path(tmp))
        assert any(f.rule_id == "S-T01" for f in fs)
    print("  [PASS] test_support_no_issue_template")
    return True


# ============== R20 PM ==============

def test_pm_no_metrics() -> bool:
    """无 metrics."""
    from mg.role_audit import check_no_metrics
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_no_metrics(Path(tmp))
        assert any(f.rule_id == "P-M01" for f in fs)
    print("  [PASS] test_pm_no_metrics")
    return True


def test_pm_no_journey() -> bool:
    """无 user journey."""
    from mg.role_audit import check_no_user_journey
    with tempfile.TemporaryDirectory() as tmp:
        fs = check_no_user_journey(Path(tmp))
        assert any(f.rule_id == "P-J01" for f in fs)
    print("  [PASS] test_pm_no_journey")
    return True


def main() -> int:
    print("=" * 60)
    print("MG R3-R20 Multi-Role Audit Tests")
    print("=" * 60)
    tests = [
        # R3
        test_backend_thread_safety,
        test_backend_thread_safety_with_lock,
        test_backend_blocking_io,
        test_backend_missing_timeout,
        test_backend_timeout_ok,
        # R4
        test_frontend_console_log,
        test_frontend_no_console_log_in_py,
        # R5/R6
        test_sre_no_healthcheck,
        test_sre_has_healthcheck,
        # R7
        test_security_hardcoded_secret,
        test_security_sql_injection,
        test_security_path_traversal,
        # R8
        test_devex_no_pyproject,
        test_devex_has_pyproject,
        test_devex_no_readme,
        test_devex_no_changelog,
        test_devex_no_lockfile,
        # R9
        test_lsp_large_file,
        # R10
        test_mcp_no_schema,
        test_mcp_with_schema,
        # R11
        test_embedded_heavy_import,
        test_embedded_no_offline,
        # R12
        test_a11y_img_no_alt,
        test_a11y_img_with_alt,
        test_a11y_button_no_label,
        # R13
        test_data_no_migration,
        # R14
        test_perf_n_plus_one,
        test_perf_string_concat,
        # R15
        test_i18n_cjk_in_string,
        test_i18n_english_ok,
        # R16
        test_writer_no_examples,
        test_writer_no_faq,
        # R17
        test_qa_no_assertions,
        test_qa_with_assertions,
        # R18
        test_compliance_no_license,
        test_compliance_has_license,
        test_compliance_pii,
        # R19
        test_support_vague_error,
        test_support_specific_error,
        test_support_no_issue_template,
        # R20
        test_pm_no_metrics,
        test_pm_no_journey,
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
        print("[OK] All Multi-Role tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
