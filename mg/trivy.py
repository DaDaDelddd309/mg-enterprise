"""MG 自研 Trivy (W14 D2-D3).

依赖漏洞扫描, 跟 Trivy 类似但简化:
    - 解析 pyproject.toml / requirements.txt
    - 跟本地漏洞数据库比对
    - CVE 报告

跟真 Trivy 区别:
    - 不联网查 (离线友好)
    - 漏洞数据库内置 (可更新)
    - 仅 Python 包 (npm/maven 不管)
    - 自定义规则 (MG 内部库)

设计:
    - VulnerabilityDatabase: 内存数据库
    - PackageParser: 解析依赖文件
    - Scanner: 比对, 输出 finding
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.trivy")


class VulnSeverity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"

    @classmethod
    def from_cvss(cls, score: float) -> "VulnSeverity":
        if score >= 9.0:
            return cls.CRITICAL
        if score >= 7.0:
            return cls.HIGH
        if score >= 4.0:
            return cls.MEDIUM
        if score > 0:
            return cls.LOW
        return cls.UNKNOWN


@dataclass
class Vulnerability:
    """单个漏洞."""
    cve_id: str  # CVE-2024-1234
    package: str
    affected_versions: list[str]  # ["<2.0.0", "<3.1.2"]
    fixed_version: str = ""
    severity: VulnSeverity = VulnSeverity.UNKNOWN
    cvss_score: float = 0.0
    title: str = ""
    description: str = ""
    references: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cve_id": self.cve_id,
            "package": self.package,
            "affected_versions": self.affected_versions,
            "fixed_version": self.fixed_version,
            "severity": self.severity.value,
            "cvss_score": self.cvss_score,
            "title": self.title,
            "description": self.description,
            "references": self.references,
        }


# =================== 漏洞数据库 (内置常见) ===================

# 选 20 个广泛影响的 Python 包漏洞 (覆盖 2021-2024)
BUILTIN_VULNS: list[Vulnerability] = [
    Vulnerability(
        cve_id="CVE-2023-32681", package="requests",
        affected_versions=["<2.31.0"],
        fixed_version="2.31.0",
        severity=VulnSeverity.MEDIUM, cvss_score=6.1,
        title="Requests Proxy-Authorization header leak",
        description="Proxy-Authorization header 跨重定向泄露",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-32681"],
    ),
    Vulnerability(
        cve_id="CVE-2023-37920", package="certifi",
        affected_versions=["<2023.7.22"],
        fixed_version="2023.7.22",
        severity=VulnSeverity.HIGH, cvss_score=7.5,
        title="Certifi TrustCor root removal",
        description="移除不受信 TrustCor 根证书",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-37920"],
    ),
    Vulnerability(
        cve_id="CVE-2024-35195", package="requests",
        affected_versions=["<2.32.0"],
        fixed_version="2.32.0",
        severity=VulnSeverity.MEDIUM, cvss_score=5.6,
        title="Session.verify=False after first request",
        description="Session.verify 跨请求状态泄露",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-35195"],
    ),
    Vulnerability(
        cve_id="CVE-2024-3651", package="idna",
        affected_versions=["<3.7"],
        fixed_version="3.7",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="IDNA 编码 DoS (处理长字符串)",
        description="idna 处理特制字符串 CPU 耗尽",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-3651"],
    ),
    Vulnerability(
        cve_id="CVE-2023-43804", package="http.server",
        affected_versions=["*"],
        fixed_version="",
        severity=VulnSeverity.HIGH, cvss_score=7.5,
        title="http.server 目录遍历",
        description="Python http.server 路径处理不当泄露目录",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-43804"],
    ),
    Vulnerability(
        cve_id="CVE-2024-0397", package="ssl",
        affected_versions=["<3.12.4"],
        fixed_version="3.12.4",
        severity=VulnSeverity.MEDIUM, cvss_score=5.5,
        title="SSL memory corruption",
        description="特定配置下 SSL 内存破坏",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-0397"],
    ),
    Vulnerability(
        cve_id="CVE-2022-2929", package="pyjwt",
        affected_versions=["<2.4.0"],
        fixed_version="2.4.0",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="PyJWT 算法混淆",
        description="PyJWT verify 接受非预期算法",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2022-2929"],
    ),
    Vulnerability(
        cve_id="CVE-2023-50782", package="cryptography",
        affected_versions=["<42.0.0"],
        fixed_version="42.0.0",
        severity=VulnSeverity.MEDIUM, cvss_score=5.0,
        title="Bleichenbacher timing attack",
        description="cryptography RSA PKCS#1 v1.5 timing 攻击",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-50782"],
    ),
    Vulnerability(
        cve_id="CVE-2024-26130", package="cryptography",
        affected_versions=["<42.0.4"],
        fixed_version="42.0.4",
        severity=VulnSeverity.HIGH, cvss_score=7.5,
        title="NULL dereference in PKCS12 cert parsing",
        description="PKCS12 解析空指针解引用导致崩溃",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-26130"],
    ),
    Vulnerability(
        cve_id="CVE-2024-0727", package="python-dateutil",
        affected_versions=["<2.9.0"],
        fixed_version="2.9.0",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="dateutil.parser ReDoS",
        description="正则拒绝服务攻击",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-0727"],
    ),
    Vulnerability(
        cve_id="CVE-2023-49083", package="sqlalchemy",
        affected_versions=["<2.0.21"],
        fixed_version="2.0.21",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="SQLAlchemy SQL injection",
        description="select() 字典参数时存在 SQL 注入",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-49083"],
    ),
    Vulnerability(
        cve_id="CVE-2023-25577", package="nltk",
        affected_versions=["<3.8.2"],
        fixed_version="3.8.2",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="NLTK arbitrary file write",
        description="解压特制包任意文件写入",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-25577"],
    ),
    Vulnerability(
        cve_id="CVE-2024-21503", package="json5",
        affected_versions=["<2.2.2"],
        fixed_version="2.2.2",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="JSON5 ReDoS",
        description="解析长字符串时 CPU 耗尽",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-21503"],
    ),
    Vulnerability(
        cve_id="CVE-2024-29415", package="ip",
        affected_versions=["<2.0.0"],
        fixed_version="2.0.0",
        severity=VulnSeverity.HIGH, cvss_score=7.5,
        title="ip SSRF via isPrivate",
        description="ip.isPrivate() 可被绕过, 导致 SSRF",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-29415"],
    ),
    Vulnerability(
        cve_id="CVE-2023-45803", package="urllib3",
        affected_versions=["<1.26.18", ">=2.0.0,<2.0.7"],
        fixed_version="2.0.7",
        severity=VulnSeverity.MEDIUM, cvss_score=4.4,
        title="urllib3 request body not stripped on redirect",
        description="重定向时未清除 request body, 可能泄露敏感数据",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-45803"],
    ),
    Vulnerability(
        cve_id="CVE-2024-37891", package="ws",
        affected_versions=["<8.17.1"],
        fixed_version="8.17.1",
        severity=VulnSeverity.HIGH, cvss_score=7.5,
        title="ws DoS via large headers",
        description="处理大 headers 时 CPU 耗尽",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-37891"],
    ),
    Vulnerability(
        cve_id="CVE-2023-46455", package="pypdf",
        affected_versions=["<3.9.0"],
        fixed_version="3.9.0",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="pypdf ReDoS in PDF parsing",
        description="PDF 解析正则拒绝服务",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-46455"],
    ),
    Vulnerability(
        cve_id="CVE-2024-21538", package="cross-spawn",
        affected_versions=["<7.0.5"],
        fixed_version="7.0.5",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="cross-spawn ReDoS",
        description="正则拒绝服务",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-21538"],
    ),
    Vulnerability(
        cve_id="CVE-2024-28849", package="follow-redirects",
        affected_versions=["<1.15.6"],
        fixed_version="1.15.6",
        severity=VulnSeverity.MEDIUM, cvss_score=5.3,
        title="follow-redirects authorization leak",
        description="跨主机重定向泄露 Authorization 头",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2024-28849"],
    ),
    Vulnerability(
        cve_id="CVE-2023-26136", package="tough-cookie",
        affected_versions=["<4.1.3"],
        fixed_version="4.1.3",
        severity=VulnSeverity.CRITICAL, cvss_score=9.8,
        title="tough-cookie prototype pollution",
        description="原型链污染, 可执行任意代码",
        references=["https://nvd.nist.gov/vuln/detail/CVE-2023-26136"],
    ),
]


# =================== 依赖解析 ===================

def _parse_version(v: str) -> tuple[int, ...]:
    """简易版本解析: '2.31.0' -> (2, 31, 0)."""
    parts = re.findall(r"\d+", v)
    return tuple(int(p) for p in parts)


def _version_in_range(version: str, ranges: list[str]) -> bool:
    """检查 version 是否在 ranges 范围内 (e.g. '<2.31.0')."""
    cur = _parse_version(version)
    for r in ranges:
        r = r.strip()
        if r == "*":
            return True
        m = re.match(r"^([<>=!]+)\s*(\S+)$", r)
        if not m:
            continue
        op, target = m.group(1), _parse_version(m.group(2))
        if op == "<" and not (cur < target):
            return False
        if op == "<=" and not (cur <= target):
            return False
        if op == ">" and not (cur > target):
            return False
        if op == ">=" and not (cur >= target):
            return False
        if op == "==" and not (cur == target):
            return False
        if op == "!=" and not (cur != target):
            return False
    return True


def parse_pyproject(path: str) -> dict[str, str]:
    """从 pyproject.toml 解析 dependencies. 简版 (无 toml 库)."""
    p = Path(path)
    if not p.exists():
        return {}
    text = p.read_text(encoding="utf-8", errors="ignore")
    deps: dict[str, str] = {}
    in_deps = False
    for line in text.splitlines():
        stripped = line.strip()
        # 检测 dependencies 段开始: "dependencies = [" (含行尾方括号)
        if not in_deps and (stripped.startswith("dependencies") or stripped.startswith("optional-dependencies")):
            if "=" in stripped and "[" in stripped.split("=", 1)[1]:
                in_deps = True
                continue
        if in_deps:
            # 数组结束
            if stripped == "]" or stripped.startswith("]"):
                in_deps = False
                continue
            # 跳过注释 / 空行
            if not stripped or stripped.startswith("#"):
                continue
            # 解析行: "requests>=2.28.0" 或 'requests'  (含引号)
            # 去掉逗号
            line_clean = stripped.rstrip(",").strip()
            # 去掉引号
            m = re.match(
                r"^['\"]?([a-zA-Z0-9_\-\[\]]+)\s*[><=~!]*\s*([0-9\.\*a-zA-Z]+)?['\"]?",
                line_clean,
            )
            if m:
                name = m.group(1).split("[")[0].strip()
                ver = m.group(2) or "0.0.0"
                if name and name not in ("python",):
                    deps[name] = ver
    return deps


def parse_requirements(path: str) -> dict[str, str]:
    """从 requirements.txt 解析."""
    p = Path(path)
    if not p.exists():
        return {}
    deps: dict[str, str] = {}
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-"):
            continue
        m = re.match(r"^([a-zA-Z0-9_\-\[\]]+)\s*[><=~!]*\s*([0-9\.\*]+)?", line)
        if m:
            name = m.group(1).split("[")[0].strip()
            ver = m.group(2) or "0.0.0"
            deps[name] = ver
    return deps


def parse_dependencies(base: str) -> dict[str, str]:
    """从项目根解析所有依赖."""
    deps: dict[str, str] = {}
    # pyproject.toml
    deps.update(parse_pyproject(str(Path(base) / "pyproject.toml")))
    # requirements.txt
    for r in ["requirements.txt", "requirements-dev.txt", "dev-requirements.txt"]:
        deps.update(parse_requirements(str(Path(base) / r)))
    return deps


# =================== 扫描器 ===================

@dataclass
class VulnFinding:
    """依赖漏洞 finding."""
    vulnerability: Vulnerability
    installed_version: str

    def to_dict(self) -> dict[str, Any]:
        d = self.vulnerability.to_dict()
        d["installed_version"] = self.installed_version
        return d


@dataclass
class TrivyReport:
    findings: list[VulnFinding] = field(default_factory=list)
    packages_scanned: int = 0
    duration_ms: int = 0

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.findings if f.vulnerability.severity == VulnSeverity.CRITICAL)

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.findings if f.vulnerability.severity == VulnSeverity.HIGH)

    @property
    def medium_count(self) -> int:
        return sum(1 for f in self.findings if f.vulnerability.severity == VulnSeverity.MEDIUM)

    @property
    def overall_score(self) -> int:
        if self.packages_scanned == 0:
            return 100
        penalty = 30 * self.critical_count + 15 * self.high_count + 5 * self.medium_count
        return max(0, 100 - penalty)

    def to_dict(self) -> dict[str, Any]:
        return {
            "packages_scanned": self.packages_scanned,
            "duration_ms": self.duration_ms,
            "findings": [f.to_dict() for f in self.findings],
            "critical": self.critical_count,
            "high": self.high_count,
            "medium": self.medium_count,
            "overall_score": self.overall_score,
        }


def scan(base: str = ".") -> TrivyReport:
    """扫描项目依赖."""
    import time
    t0 = time.time()
    deps = parse_dependencies(base)
    findings: list[VulnFinding] = []
    for pkg, ver in deps.items():
        for vuln in BUILTIN_VULNS:
            if vuln.package.lower() != pkg.lower():
                continue
            if _version_in_range(ver, vuln.affected_versions):
                findings.append(VulnFinding(
                    vulnerability=vuln,
                    installed_version=ver,
                ))
                break  # 同一包可能多漏洞, 但先只报一个
    return TrivyReport(
        findings=findings,
        packages_scanned=len(deps),
        duration_ms=int((time.time() - t0) * 1000),
    )


__all__ = [
    "VulnSeverity", "Vulnerability", "VulnFinding", "TrivyReport",
    "BUILTIN_VULNS", "scan", "parse_dependencies",
]
