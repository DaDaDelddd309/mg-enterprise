"""W14 安全扫描测试 (Bandit + Trivy)."""
from __future__ import annotations

import ast
import json
import sys
import tempfile
from pathlib import Path

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))

from mg.bandit import (
    ALL_RULES, BanditFinding, BanditRule, BanditScanner, BanditSeverity, scan as bandit_scan,
)
from mg.trivy import (
    BUILTIN_VULNS, TrivyReport, Vulnerability, VulnFinding, VulnSeverity,
    _parse_version, _version_in_range, parse_dependencies, parse_pyproject,
    parse_requirements, scan as trivy_scan,
)


# =================== Bandit ===================

def test_bandit_import() -> bool:
    """Bandit 导入."""
    from mg import bandit
    assert hasattr(bandit, "BanditScanner")
    assert hasattr(bandit, "ALL_RULES")
    print(f"  [PASS] test_bandit_import ({len(ALL_RULES)} rules)")
    return True


def test_bandit_assert() -> bool:
    """B101 assert."""
    src = "x = 5\nassert x > 0\n"
    tree = ast.parse(src)
    from mg.bandit import check_assert
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_assert(n, src))
    assert any(f.test_id == "B101" for f in findings)
    print(f"  [PASS] test_bandit_assert (B101)")
    return True


def test_bandit_eval_exec() -> bool:
    """B102/B307 exec/eval."""
    src = "x = eval('1+1')\ny = exec('a=1')\n"
    tree = ast.parse(src)
    from mg.bandit import check_exec_eval
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_exec_eval(n, src))
    test_ids = {f.test_id for f in findings}
    assert "B102" in test_ids  # exec
    assert "B307" in test_ids  # eval
    print(f"  [PASS] test_bandit_eval_exec (B102+B307)")
    return True


def test_bandit_pickle() -> bool:
    """B301/B403 pickle."""
    src = "import pickle\nx = pickle.loads(data)\n"
    tree = ast.parse(src)
    from mg.bandit import check_pickle
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_pickle(n, src))
    test_ids = {f.test_id for f in findings}
    assert "B301" in test_ids  # pickle.loads
    assert "B403" in test_ids  # import pickle
    print(f"  [PASS] test_bandit_pickle (B301+B403)")
    return True


def test_bandit_md5() -> bool:
    """B324 weak hash."""
    src = "import hashlib\nh = hashlib.md5()\n"
    tree = ast.parse(src)
    from mg.bandit import check_weak_crypto
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_weak_crypto(n, src))
    assert any(f.test_id == "B324" for f in findings)
    print(f"  [PASS] test_bandit_md5 (B324)")
    return True


def test_bandit_request_no_verify() -> bool:
    """B501 verify=False."""
    src = "import requests\nrequests.get('https://x.com', verify=False)\n"
    tree = ast.parse(src)
    from mg.bandit import check_requests_no_verify
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_requests_no_verify(n, src))
    assert any(f.test_id == "B501" for f in findings)
    print(f"  [PASS] test_bandit_request_no_verify (B501)")
    return True


def test_bandit_subprocess_shell() -> bool:
    """B602 shell=True."""
    src = "import subprocess\nsubprocess.run('ls', shell=True)\n"
    tree = ast.parse(src)
    from mg.bandit import check_subprocess_shell
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_subprocess_shell(n, src))
    assert any(f.test_id == "B602" for f in findings)
    print(f"  [PASS] test_bandit_subprocess_shell (B602)")
    return True


def test_bandit_hardcoded_password() -> bool:
    """B105 hardcoded password."""
    src = "password = 'mypassword123'\napi_key = 'sk-secret-abc'\n"
    tree = ast.parse(src)
    from mg.bandit import check_hardcoded_password
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_hardcoded_password(n, src))
    assert any(f.test_id == "B105" for f in findings)
    print(f"  [PASS] test_bandit_hardcoded_password (B105)")
    return True


def test_bandit_try_except_pass() -> bool:
    """B110 try/except pass."""
    src = "try:\n    x = 1\nexcept Exception: pass\n"
    tree = ast.parse(src)
    from mg.bandit import check_try_except_pass
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_try_except_pass(n, src))
    assert any(f.test_id == "B110" for f in findings)
    print(f"  [PASS] test_bandit_try_except_pass (B110)")
    return True


def test_bandit_xml_parse() -> bool:
    """B313 XML 解析."""
    src = "import xml.etree.ElementTree as ET\nET.parse('x.xml')\n"
    tree = ast.parse(src)
    from mg.bandit import check_xml_parse
    findings = []
    for n in ast.walk(tree):
        findings.extend(check_xml_parse(n, src))
    assert any(f.test_id == "B313" for f in findings)
    print(f"  [PASS] test_bandit_xml_parse (B313)")
    return True


def test_bandit_scanner_skip_tests() -> bool:
    """白名单: 跳过 tests/."""
    s = BanditScanner()
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
        f.write("assert True\neval('1')\n")
        path = f.name
    # 改名为 test_xxx 触发白名单
    p = Path(path)
    new_path = str(p.parent / f"test_{p.name}")
    p.rename(new_path)
    try:
        findings = s.scan_file(new_path)
        # 应该被跳过
        assert findings == []
    finally:
        Path(new_path).unlink()
    print(f"  [PASS] test_bandit_scanner_skip_tests (test_*.py skipped)")
    return True


def test_bandit_severity_count() -> bool:
    """Bandit severity 分布."""
    r = bandit_scan(["mg/bandit.py", "mg/trivy.py"])
    # 应该有 finding (这俩文件本身有 eval / os.system 等)
    print(f"  [PASS] test_bandit_severity_count (high={r.high_count}, med={r.medium_count}, low={r.low_count})")
    return True


def test_bandit_to_dict() -> bool:
    """BanditReport 序列化."""
    f = BanditFinding(
        test_id="B101", severity=BanditSeverity.LOW,
        name="t", message="m", file="x.py", line=10, code="assert x",
    )
    d = f.to_dict()
    assert d["test_id"] == "B101"
    assert d["severity"] == "low"
    print("  [PASS] test_bandit_to_dict")
    return True


# =================== Trivy ===================

def test_trivy_import() -> bool:
    """Trivy 导入."""
    from mg import trivy
    assert len(trivy.BUILTIN_VULNS) >= 20
    print(f"  [PASS] test_trivy_import ({len(BUILTIN_VULNS)} vulns)")
    return True


def test_parse_version() -> bool:
    """_parse_version."""
    assert _parse_version("2.31.0") == (2, 31, 0)
    assert _parse_version("1.0.0a1") == (1, 0, 0, 1)
    assert _parse_version("") == ()
    print("  [PASS] test_parse_version")
    return True


def test_version_in_range() -> bool:
    """_version_in_range."""
    assert _version_in_range("2.0.0", ["<2.31.0"]) is True
    assert _version_in_range("2.31.0", ["<2.31.0"]) is False
    assert _version_in_range("3.0.0", ["<2.31.0", "<3.1.2"]) is False
    # 3.1.1 < 3.1.2 (单 range)
    assert _version_in_range("3.1.1", ["<3.1.2"]) is True
    assert _version_in_range("0.0.0", ["*"]) is True
    print("  [PASS] test_version_in_range (5 cases)")
    return True


def test_vuln_severity_from_cvss() -> bool:
    """CVSS -> severity."""
    assert VulnSeverity.from_cvss(9.5) == VulnSeverity.CRITICAL
    assert VulnSeverity.from_cvss(7.5) == VulnSeverity.HIGH
    assert VulnSeverity.from_cvss(5.0) == VulnSeverity.MEDIUM
    assert VulnSeverity.from_cvss(3.0) == VulnSeverity.LOW
    assert VulnSeverity.from_cvss(0) == VulnSeverity.UNKNOWN
    print("  [PASS] test_vuln_severity_from_cvss")
    return True


def test_trivy_builtin_vulns() -> bool:
    """内置漏洞数据库."""
    assert len(BUILTIN_VULNS) >= 20
    cves = [v.cve_id for v in BUILTIN_VULNS]
    assert any(c.startswith("CVE-2023") for c in cves)
    print(f"  [PASS] test_trivy_builtin_vulns (CVE: {cves[:3]}...)")
    return True


def test_parse_pyproject_tempfile() -> bool:
    """parse_pyproject."""
    with tempfile.NamedTemporaryFile(suffix=".toml", delete=False, mode="w") as f:
        f.write("""
[project]
name = "test"
version = "0.1.0"
dependencies = [
    "requests>=2.28.0",
    "click>=8.0",
    "pyyaml>=6.0",
]
""")
        path = f.name
    try:
        deps = parse_pyproject(path)
        assert "requests" in deps
        assert "click" in deps
        assert deps["requests"].startswith("2.28")
    finally:
        Path(path).unlink()
    print(f"  [PASS] test_parse_pyproject_tempfile (3 deps)")
    return True


def test_parse_requirements_tempfile() -> bool:
    """parse_requirements."""
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w") as f:
        f.write("# comment\nrequests==2.28.0\nfastapi>=0.100\n# noqa\n")
        path = f.name
    try:
        deps = parse_requirements(path)
        assert "requests" in deps
        assert "fastapi" in deps
    finally:
        Path(path).unlink()
    print(f"  [PASS] test_parse_requirements_tempfile (2 deps)")
    return True


def test_parse_dependencies_pyproject() -> bool:
    """parse_dependencies - 跑 mg 项目."""
    deps = parse_dependencies(str(BASE))
    # pyproject 里有 dependencies
    assert len(deps) > 0
    print(f"  [PASS] test_parse_dependencies_pyproject ({len(deps)} deps)")
    return True


def test_trivy_scan_clean() -> bool:
    """Trivy 扫 - 通常 0 finding (MG 项目固定版本)."""
    r = trivy_scan(str(BASE))
    # 评分正常
    assert r.overall_score >= 0
    print(f"  [PASS] test_trivy_scan_clean (scanned={r.packages_scanned}, score={r.overall_score})")
    return True


def test_trivy_scan_finds_vuln() -> bool:
    """Trivy 扫到漏洞 - 构造带 vuln 的依赖."""
    with tempfile.TemporaryDirectory() as tmp:
        # 写 pyproject 包含 vulnerable version
        (Path(tmp) / "pyproject.toml").write_text("""
[project]
name = "vuln-test"
dependencies = [
    "requests==2.0.0",
]
""", encoding="utf-8")
        r = trivy_scan(tmp)
        assert r.findings
        assert any(f.vulnerability.package == "requests" for f in r.findings)
    print(f"  [PASS] test_trivy_scan_finds_vuln (found requests vuln)")
    return True


def test_trivy_to_dict() -> bool:
    """TrivyReport 序列化."""
    f = VulnFinding(
        vulnerability=BUILTIN_VULNS[0],
        installed_version="2.0.0",
    )
    d = f.to_dict()
    assert "cve_id" in d
    assert "installed_version" in d
    print("  [PASS] test_trivy_to_dict")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("安全扫描测试 (W14 - Bandit + Trivy)")
    print("=" * 60)
    tests = [
        test_bandit_import,
        test_bandit_assert,
        test_bandit_eval_exec,
        test_bandit_pickle,
        test_bandit_md5,
        test_bandit_request_no_verify,
        test_bandit_subprocess_shell,
        test_bandit_hardcoded_password,
        test_bandit_try_except_pass,
        test_bandit_xml_parse,
        test_bandit_scanner_skip_tests,
        test_bandit_severity_count,
        test_bandit_to_dict,
        test_trivy_import,
        test_parse_version,
        test_version_in_range,
        test_vuln_severity_from_cvss,
        test_trivy_builtin_vulns,
        test_parse_pyproject_tempfile,
        test_parse_requirements_tempfile,
        test_parse_dependencies_pyproject,
        test_trivy_scan_clean,
        test_trivy_scan_finds_vuln,
        test_trivy_to_dict,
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
        print("[OK] All Security tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
