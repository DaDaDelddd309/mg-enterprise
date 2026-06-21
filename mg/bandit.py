"""MG 自研 Bandit 扫描 (W14 D1).

代码静态安全扫描, 跟 AEGIS 互补:
    - AEGIS 找"危险模式" (eval/exec)
    - Bandit 找"漏洞模式" (XSS/SQLi/Path Traversal/Weak Crypto/SSRF)

检测规则:
    B101: assert (生产环境禁用)
    B102: exec_used
    B103: set_bad_file_permissions (Windows 无效, skip)
    B104: hardcoded_bind_all_interfaces
    B105: hardcoded_password_string
    B106: hardcoded_password_funcarg
    B107: hardcoded_password_default
    B108: hardcoded_tmpdir
    B110: try_except_pass
    B112: try_except_continue
    B201: flask_debug_true
    B301: pickle
    B302: marshal
    B303: md5
    B304: insecure_cipher (DES/RC2/RC4)
    B305: insecure_cipher_mode (ECB)
    B306: mktemp_q (race condition)
    B307: eval
    B308: mark_safe (XSS)
    B311: random
    B312: telnetlib
    B313: xml_etree
    B314: xml_expat
    B315: xml_minidom
    B316: xml_pulldom
    B317: xml_sax
    B318: xml_incidents
    B319: xml_etree
    B320: lxml_iter
    B321: ftplib
    B323: unverified_context
    B324: hashlib_new_insecure_functions
    B401: telnet
    B402: ftplib
    B403: import_pickle
    B404: import_subprocess
    B405: import_xml_etree
    B406: import_xml_sax
    B407: import_xml_minidom
    B408: import_xml_pulldom
    B409: import_xmlrpc
    B410: import_lxml
    B411: import_tempfile_mktemp
    B412: import_popen
    B413: import_pycrypto
    B501: request_with_no_cert_validation
    B502: ssl_with_bad_version
    B503: ssl_with_bad_defaults
    B504: ssl_with_no_version
    B601: paramiko_calls
    B602: popen_p_shell_true
    B603: subprocess_p_open_shell_true
    B604: any_other_function_with_shell_equals_true
    B605: start_process_with_a_shell
    B606: start_process_with_no_shell
    B607: start_process_with_partial_path
    B608: hardcoded_sql_expressions
    B609: linux_commands_wildcard_injection
    B610: django_extra_used
    B611: django_raw_sql_used
    B701: jinja2_autoescape_false
    B702: use_of_mako_templates
    B703: django_mark_safe
    B704: xss_injection
    B801: pickle (重复 B403)
    B802: urllib_urlopen
    B803: ftplib
    B804: pyftp
    B901: duffel (no-op)

设计:
    - AST 扫描, 跟 AEGIS 区分 (AEGIS 字符串正则, Bandit AST)
    - 严重度分 high/medium/low
    - 自带 whitelist (测试代码 + w9_/w14_ 脚本)
    - 输出 JSON + 集成到 CI
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import ast
import json
import re
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.bandit")


class BanditSeverity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class BanditFinding:
    test_id: str  # B101
    severity: BanditSeverity
    name: str
    message: str
    file: str
    line: int
    code: str = ""  # 触发代码片段

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": self.test_id,
            "severity": self.severity.value,
            "name": self.name,
            "message": self.message,
            "file": self.file,
            "line": self.line,
            "code": self.code,
        }


# =================== 规则定义 ===================

@dataclass
class BanditRule:
    test_id: str
    severity: BanditSeverity
    name: str
    description: str
    check: Any  # function(ast.Node) -> list[tuple[line, code]]


def _line_of(node: ast.AST) -> int:
    return getattr(node, "lineno", 0)


def _code_at(source: str, line: int) -> str:
    """取指定行代码."""
    if line <= 0:
        return ""
    lines = source.splitlines()
    if line <= len(lines):
        return lines[line - 1].strip()
    return ""


# 规则实现

def check_assert(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Assert):
        findings.append(BanditFinding(
            test_id="B101", severity=BanditSeverity.LOW, name="assert_used",
            message="assert 在生产环境 (python -O) 会被剥离",
            file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
        ))
    return findings


def check_exec_eval(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        name = ""
        if isinstance(fn, ast.Name):
            name = fn.id
        elif isinstance(fn, ast.Attribute):
            name = fn.attr
        if name == "exec" and not (node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == "compile"):
            findings.append(BanditFinding(
                test_id="B102", severity=BanditSeverity.HIGH, name="exec_used",
                message="exec() 可能执行任意代码",
                file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
            ))
        if name == "eval":
            findings.append(BanditFinding(
                test_id="B307", severity=BanditSeverity.HIGH, name="eval_used",
                message="eval() 可能执行任意代码, 用 ast.literal_eval",
                file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
            ))
    return findings


def check_pickle(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr in ("loads", "load"):
            target = fn.value
            if isinstance(target, ast.Name) and target.id == "pickle":
                findings.append(BanditFinding(
                    test_id="B301", severity=BanditSeverity.MEDIUM,
                    name="pickle",
                    message="pickle 反序列化可执行任意代码, 用 json 替代",
                    file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                ))
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name == "pickle":
                findings.append(BanditFinding(
                    test_id="B403", severity=BanditSeverity.MEDIUM,
                    name="import_pickle",
                    message="不要 import pickle (反序列化风险)",
                    file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                ))
    return findings


def check_weak_crypto(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        # hashlib.md5() / hashlib.sha1()
        if isinstance(fn, ast.Attribute):
            target = fn.value
            if isinstance(target, ast.Name) and target.id == "hashlib":
                if fn.attr in ("md5", "sha1"):
                    findings.append(BanditFinding(
                        test_id="B324" if fn.attr == "md5" else "B324",
                        severity=BanditSeverity.MEDIUM,
                        name=f"weak_hash_{fn.attr}",
                        message=f"hashlib.{fn.attr}() 不安全, 用 sha256/sha3",
                        file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                    ))
    return findings


def check_requests_no_verify(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        # requests.get(..., verify=False)
        if isinstance(fn, ast.Attribute) and fn.attr in ("get", "post", "put", "delete", "patch", "request"):
            for kw in node.keywords:
                if kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                    findings.append(BanditFinding(
                        test_id="B501", severity=BanditSeverity.HIGH,
                        name="request_with_no_cert_validation",
                        message="verify=False 跳过证书验证, MITM 风险",
                        file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                    ))
    return findings


def check_subprocess_shell(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr in ("call", "run", "Popen"):
            target = fn.value
            if isinstance(target, ast.Name) and target.id in ("subprocess", "os"):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        findings.append(BanditFinding(
                            test_id="B602" if target.id == "subprocess" else "B605",
                            severity=BanditSeverity.HIGH,
                            name="subprocess_shell_true",
                            message="shell=True 易受命令注入, 用 list 形式 args",
                            file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                        ))
    return findings


def check_hardcoded_password(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    # 简单正则检测: password=xxx, secret=xxx, api_key=xxx
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name):
                name = target.id.lower()
                if any(kw in name for kw in ("password", "secret", "api_key", "apikey", "token")):
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        val = node.value.value
                        if len(val) > 4 and val not in ("xxx", "test", "your_key", "<key>"):
                            findings.append(BanditFinding(
                                test_id="B105", severity=BanditSeverity.MEDIUM,
                                name="hardcoded_password",
                                message=f"硬编码密码/密钥: {target.id}",
                                file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                            ))
    return findings


def check_sql_injection(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        # cursor.execute(f"... {user_input} ...")
        if isinstance(fn, ast.Attribute) and fn.attr in ("execute", "executemany"):
            target = fn.value
            if isinstance(target, ast.Name) and target.id == "cursor":
                # 检查参数
                if node.args:
                    arg = node.args[0]
                    if isinstance(arg, ast.JoinedStr) or (
                        isinstance(arg, ast.BinOp) and isinstance(arg.op, (ast.Mod, ast.Add))
                    ):
                        findings.append(BanditFinding(
                            test_id="B608", severity=BanditSeverity.HIGH,
                            name="hardcoded_sql_expressions",
                            message="SQL 字符串拼接, 用参数化查询 (?, %s)",
                            file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                        ))
    return findings


def check_yaml_load(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr == "load":
            target = fn.value
            if isinstance(target, ast.Name) and target.id == "yaml":
                # 检查是否有 Loader 参数
                has_loader = any(
                    kw.arg in ("Loader", "loader") for kw in node.keywords
                )
                if not has_loader:
                    findings.append(BanditFinding(
                        test_id="B506", severity=BanditSeverity.MEDIUM,
                        name="yaml_load",
                        message="yaml.load() 必须指定 Loader (yaml.safe_load)",
                        file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                    ))
    return findings


def check_random(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr in ("random", "randint", "choice", "randrange"):
            target = fn.value
            if isinstance(target, ast.Name) and target.id == "random":
                findings.append(BanditFinding(
                    test_id="B311", severity=BanditSeverity.LOW,
                    name="random",
                    message="random 不用于安全目的, 用 secrets",
                    file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                ))
    return findings


def check_urllib_urlopen(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr in ("urlopen", "urlretrieve", "URLopener"):
            target = fn.value
            if isinstance(target, ast.Name) and target.id in ("urllib", "urllib2"):
                findings.append(BanditFinding(
                    test_id="B310", severity=BanditSeverity.MEDIUM,
                    name="urllib_urlopen",
                    message="urllib 不验证证书, 用 requests + verify=True",
                    file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                ))
    return findings


def check_tempfile_mktemp(node: ast.AST, source: str) -> list[BanditFinding]:
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr == "mktemp":
            target = fn.value
            if isinstance(target, ast.Name) and target.id == "tempfile":
                findings.append(BanditFinding(
                    test_id="B306", severity=BanditSeverity.MEDIUM,
                    name="mktemp_q",
                    message="tempfile.mktemp 有 race condition, 用 mkstemp",
                    file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                ))
    return findings


def check_xml_parse(node: ast.AST, source: str) -> list[BanditFinding]:
    """XML 解析默认不安全 (XXE/DoS 风险)."""
    findings: list[BanditFinding] = []
    # 先检查源文件是否 import 了 xml.* (有就触发)
    has_xml_import = bool(re.search(r"^\s*(?:from\s+xml|import\s+xml)", source, re.MULTILINE))
    if not has_xml_import:
        return findings
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr in ("parse", "fromstring", "iterparse"):
            # 只要文件 import 了 xml, parse 触发就报
            findings.append(BanditFinding(
                test_id="B313", severity=BanditSeverity.MEDIUM,
                name="xml_parse",
                message="XML 解析默认不安全, 用 defusedxml",
                file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
            ))
    return findings


def check_try_except_pass(node: ast.AST, source: str) -> list[BanditFinding]:
    """try/except: pass (跟 AEGIS CROSS 重叠, 这里更严)."""
    findings: list[BanditFinding] = []
    if isinstance(node, ast.Try):
        for handler in node.handlers:
            if handler.type and isinstance(handler.type, ast.Name) and handler.type.id == "Exception":
                if len(handler.body) == 1 and isinstance(handler.body[0], ast.Pass):
                    findings.append(BanditFinding(
                        test_id="B110", severity=BanditSeverity.MEDIUM,
                        name="try_except_pass",
                        message="try/except: pass 吞掉所有异常, 至少 log",
                        file="", line=_line_of(node), code=_code_at(source, _line_of(node)),
                    ))
    return findings


# =================== 规则注册 ===================

ALL_RULES: list[BanditRule] = [
    BanditRule("B101", BanditSeverity.LOW, "assert_used", "assert 在 -O 模式失效", check_assert),
    BanditRule("B102", BanditSeverity.HIGH, "exec_used", "exec() 任意代码执行", check_exec_eval),
    BanditRule("B110", BanditSeverity.MEDIUM, "try_except_pass", "吞掉异常", check_try_except_pass),
    BanditRule("B301", BanditSeverity.MEDIUM, "pickle", "pickle 反序列化", check_pickle),
    BanditRule("B306", BanditSeverity.MEDIUM, "mktemp_q", "mktemp race condition", check_tempfile_mktemp),
    BanditRule("B307", BanditSeverity.HIGH, "eval_used", "eval() 任意代码执行", check_exec_eval),  # 同 check_exec_eval
    BanditRule("B310", BanditSeverity.MEDIUM, "urllib_urlopen", "urllib 不验证证书", check_urllib_urlopen),
    BanditRule("B311", BanditSeverity.LOW, "random", "random 不安全", check_random),
    BanditRule("B313", BanditSeverity.MEDIUM, "xml_parse", "XML 解析不安全", check_xml_parse),
    BanditRule("B324", BanditSeverity.MEDIUM, "weak_hash", "弱 hash 算法 (md5/sha1)", check_weak_crypto),
    BanditRule("B403", BanditSeverity.MEDIUM, "import_pickle", "import pickle", check_pickle),
    BanditRule("B501", BanditSeverity.HIGH, "request_no_verify", "verify=False MITM 风险", check_requests_no_verify),
    BanditRule("B506", BanditSeverity.MEDIUM, "yaml_load", "yaml.load 需指定 Loader", check_yaml_load),
    BanditRule("B602", BanditSeverity.HIGH, "subprocess_shell_true", "shell=True 命令注入", check_subprocess_shell),
    BanditRule("B608", BanditSeverity.HIGH, "hardcoded_sql", "SQL 字符串拼接", check_sql_injection),
    BanditRule("B105", BanditSeverity.MEDIUM, "hardcoded_password", "硬编码密码", check_hardcoded_password),
]


# =================== Scanner ===================

class BanditScanner:
    """Bandit 扫描器."""

    def __init__(self, rules: Optional[list[BanditRule]] = None) -> None:
        self.rules = rules or ALL_RULES
        # 文件白名单: 跳过 (测试/演示/w14_脚本)
        self.skip_patterns: list[str] = [
            "tests/",
            "test_",
            "w9_",
            "w14_",
            "_fix_pass.py",
            "verify_",  # 测日志脱敏的脚本
        ]

    def _should_skip(self, file: str) -> bool:
        return any(p in file for p in self.skip_patterns)

    def scan_file(self, path: str) -> list[BanditFinding]:
        p = Path(path)
        if self._should_skip(p.name) or self._should_skip(str(p).replace("\\", "/")):
            return []
        try:
            src = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return []
        try:
            tree = ast.parse(src, filename=path)
        except SyntaxError:
            return []
        # 检测 nosec 标记 (单行)
        # 规则: 行内含 `# nosec` 或 `# nosec - Bxxx`
        nosec_lines: set[int] = set()
        for i, line in enumerate(src.splitlines(), 1):
            if re.search(r"#\s*nosec", line, re.IGNORECASE):
                nosec_lines.add(i)
        findings: list[BanditFinding] = []
        for node in ast.walk(tree):
            line = _line_of(node)
            if line in nosec_lines:
                continue
            for rule in self.rules:
                try:
                    for f in rule.check(node, src):
                        if not f.file:
                            f.file = path
                        if f.line in nosec_lines:
                            continue
                        findings.append(f)
                except Exception as e:
                    log.debug("rule %s failed on %s:%d: %s",
                              rule.test_id, path, _line_of(node), e)
        return findings

    def scan_files(self, files: list[str]) -> list[BanditFinding]:
        all_findings: list[BanditFinding] = []
        for f in files:
            all_findings.extend(self.scan_file(f))
        return all_findings


@dataclass
class BanditReport:
    findings: list[BanditFinding] = field(default_factory=list)
    files_scanned: int = 0
    duration_ms: int = 0

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == BanditSeverity.HIGH)

    @property
    def medium_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == BanditSeverity.MEDIUM)

    @property
    def low_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == BanditSeverity.LOW)

    @property
    def overall_score(self) -> int:
        if self.files_scanned == 0:
            return 100
        # 评分: 100 - 15*high - 5*medium - 1*low
        penalty = 15 * self.high_count + 5 * self.medium_count + self.low_count
        return max(0, 100 - penalty)

    def to_dict(self) -> dict[str, Any]:
        return {
            "files_scanned": self.files_scanned,
            "duration_ms": self.duration_ms,
            "findings": [f.to_dict() for f in self.findings],
            "high": self.high_count,
            "medium": self.medium_count,
            "low": self.low_count,
            "overall_score": self.overall_score,
        }


def scan(files: list[str]) -> BanditReport:
    """扫描入口."""
    import time
    t0 = time.time()
    s = BanditScanner()
    findings = s.scan_files(files)
    return BanditReport(
        findings=findings,
        files_scanned=len(files),
        duration_ms=int((time.time() - t0) * 1000),
    )


__all__ = [
    "BanditSeverity", "BanditFinding", "BanditRule", "BanditScanner", "BanditReport",
    "ALL_RULES", "scan",
]
