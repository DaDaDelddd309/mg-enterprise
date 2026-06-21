#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
W211 Dockerfile 静态分析器 (hadolint 离线替代)
不依赖 Docker daemon, 纯 Python 文本分析
"""
import re
import sys
from pathlib import Path
from typing import List, Tuple

# Best practice 规则集 (hadolint 关键规则)
RULES = {
    "DL3008": ("always pin apt versions", r"apt-get install[^\n]*$"),
    "DL3013": ("always pin pip versions", r"pip install[^\n]+(?!.*==[^\s]+)[^\n]*\n"),
    "DL3015": ("avoid additional packages", None),
    "DL3007": ("don't use :latest", r"FROM[^\n]+:latest"),
    "DL3009": ("delete apt-get lists", r"apt-get install[^\n]+(?!.*rm -rf /var/lib/apt)"),
    "DL3025": ("use JSON format for CMD", None),
    "DL3020": ("use COPY instead of ADD", r"\nADD[ \t]+"),
    "DL4000": ("MAINTAINER deprecated", r"MAINTAINER "),
    "DL3001": ("missing tag for FROM", r"^FROM[ \t]+\S+$"),
    "DL3002": ("last USER shouldn't be root", r"^USER[ \t]+root"),
    "DL3003": ("use WORKDIR to switch", r"cd /"),
    "DL3027": ("don't use apt", r"\napt[ \t]+(?!-get)"),
    "DL3047": ("wget without --progress=dot:giga", None),
    "DL3044": ("use wget without https", None),
    "DL3045": ("COPY to relative destination", r"COPY[ \t]+--chown=\S+[ \t]+\S+[ \t]+/[^\n]+"),
    "DL3046": ("invalid Wget/curl flags", None),
}

SECURITY_RULES = {
    "SEC001": ("non-root USER 缺失", r"^USER "),
    "SEC002": ("HEALTHCHECK 缺失", r"^HEALTHCHECK "),
    "SEC003": ("EXPOSE 缺失", r"^EXPOSE "),
    "SEC004": ("tini/reasonable init 缺失", r"(tini|dumb-init|gosu)"),
    "SEC005": ("secret in ENV", r"ENV[ \t]+.*(?:PASSWORD|SECRET|TOKEN|KEY)=[^\s]+"),
    "SEC006": ("curl in production final", r"^FROM[ \t]+\S+[ \t]+AS[ \t]+final"),
    "SEC007": ("EXPOSE 缺失", r"^EXPOSE "),
}


class DockerfileLinter:
    def __init__(self, path: Path):
        self.path = path
        self.text = path.read_text(encoding="utf-8")
        self.lines = self.text.splitlines()
        self.findings: List[Tuple[str, int, str, str]] = []  # (severity, line, code, message)

    def lint(self) -> dict:
        self._check_best_practices()
        self._check_security()
        self._check_multistage()
        self._analyze_size_estimate()
        return self._report()

    def _check_best_practices(self):
        # DL3007 latest
        for i, line in enumerate(self.lines, 1):
            if re.search(r"FROM[ \t]+\S+:latest", line):
                self.findings.append(("error", i, "DL3007", "不要用 :latest tag"))

        # DL3001 missing tag
        if re.search(r"^FROM[ \t]+\S+$", self.text, re.MULTILINE):
            for i, line in enumerate(self.lines, 1):
                if re.fullmatch(r"FROM[ \t]+\S+", line.strip()):
                    self.findings.append(("warning", i, "DL3001", "FROM 应指定具体 tag"))

        # DL3009 apt lists cleanup
        if "apt-get install" in self.text and "rm -rf /var/lib/apt/lists" not in self.text:
            for i, line in enumerate(self.lines, 1):
                if "apt-get install" in line and not self._next_n_lines_have(i, "rm -rf /var/lib/apt"):
                    self.findings.append(("warning", i, "DL3009", "应清理 apt lists 减小镜像"))

        # DL3020 ADD instead of COPY
        for i, line in enumerate(self.lines, 1):
            if re.match(r"\s*ADD[ \t]+", line) and not line.startswith("#"):
                self.findings.append(("info", i, "DL3020", "优先用 COPY 而非 ADD"))

        # DL4000 MAINTAINER
        for i, line in enumerate(self.lines, 1):
            if line.strip().startswith("MAINTAINER"):
                self.findings.append(("error", i, "DL4000", "MAINTAINER 已废弃, 用 LABEL"))

    def _check_security(self):
        # SEC001 non-root
        if not re.search(r"^USER[ \t]+\w+", self.text, re.MULTILINE):
            self.findings.append(("error", 0, "SEC001", "缺少非 root USER"))

        # SEC002 healthcheck
        if "HEALTHCHECK" not in self.text:
            self.findings.append(("warning", 0, "SEC002", "缺少 HEALTHCHECK"))

        # SEC003 expose
        if not re.search(r"^EXPOSE[ \t]+\d+", self.text, re.MULTILINE):
            self.findings.append(("warning", 0, "SEC003", "缺少 EXPOSE 声明"))

        # SEC004 init system
        if not re.search(r"(tini|dumb-init|gosu)", self.text):
            self.findings.append(("warning", 0, "SEC004", "缺少 init (tini) - 僵尸进程清理"))

        # SEC005 secrets in ENV
        for i, line in enumerate(self.lines, 1):
            if re.search(r"ENV[ \t]+.*(?:PASSWORD|SECRET|TOKEN|API_KEY)=[^\s${}]+", line):
                self.findings.append(("error", i, "SEC005", f"ENV 内疑似硬编码 secret: {line.strip()[:80]}"))

    def _check_multistage(self):
        from_count = len(re.findall(r"^FROM[ \t]", self.text, re.MULTILINE))
        if from_count > 1:
            self.findings.append(("info", 0, "MUL001", f"多阶段构建: {from_count} 阶段"))
        elif from_count == 1:
            self.findings.append(("info", 0, "MUL002", "单阶段构建 - 考虑改多阶段减小镜像"))

        # 检查 COPY --from=
        for i, line in enumerate(self.lines, 1):
            if re.match(r"\s*COPY[ \t]+--from=\w+", line):
                self.findings.append(("info", i, "MUL003", "多阶段 COPY"))

    def _analyze_size_estimate(self) -> int:
        """粗估 base image size"""
        size_map = {
            "python:3.12-slim": 130,
            "python:3.12-alpine": 50,
            "python:3.12": 950,
            "alpine": 7,
            "ubuntu:22.04": 78,
            "debian:bullseye-slim": 80,
        }
        for line in self.lines[:5]:
            m = re.search(r"FROM[ \t]+(\S+)", line)
            if m:
                image = m.group(1).split(" AS ")[0].strip()
                return size_map.get(image, 200)
        return 200

    def _next_n_lines_have(self, current_line: int, pattern: str) -> bool:
        """检查后续 N 行是否有 pattern"""
        window = "\n".join(self.lines[current_line:current_line + 6])
        return pattern in window

    def _report(self) -> dict:
        errors = sum(1 for f in self.findings if f[0] == "error")
        warnings = sum(1 for f in self.findings if f[0] == "warning")
        infos = sum(1 for f in self.findings if f[0] == "info")
        score = max(0, 100 - errors * 15 - warnings * 5)
        return {
            "file": str(self.path),
            "total_findings": len(self.findings),
            "errors": errors,
            "warnings": warnings,
            "info": infos,
            "score": score,
            "grade": "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D",
            "estimated_base_size_mb": self._analyze_size_estimate(),
            "findings": [
                {"severity": f[0], "line": f[1], "code": f[2], "message": f[3]}
                for f in self.findings
            ],
        }


def main():
    if len(sys.argv) < 2:
        paths = [Path("Dockerfile"), Path("build/Dockerfile")]
    else:
        paths = [Path(p) for p in sys.argv[1:]]

    all_reports = []
    for p in paths:
        if p.exists():
            linter = DockerfileLinter(p)
            report = linter.lint()
            all_reports.append(report)
            print(f"\n=== {p} ===")
            print(f"Score: {report['score']}/100  Grade: {report['grade']}")
            print(f"Errors: {report['errors']}  Warnings: {report['warnings']}  Info: {report['info']}")
            print(f"Estimated base: {report['estimated_base_size_mb']}MB")
            for f in report["findings"]:
                sev_icon = {"error": "E", "warning": "W", "info": "I"}[f["severity"]]
                line = f["line"] if f["line"] > 0 else "-"
                print(f"  [{sev_icon}] L{line} {f['code']}: {f['message']}")
        else:
            print(f"[skip] {p} not found")

    # 总结
    if all_reports:
        avg_score = sum(r["score"] for r in all_reports) / len(all_reports)
        total_err = sum(r["errors"] for r in all_reports)
        total_warn = sum(r["warnings"] for r in all_reports)
        print(f"\n=== 总览 ===")
        print(f"文件数: {len(all_reports)}, 平均分: {avg_score:.1f}/100")
        print(f"总错误: {total_err}, 总警告: {total_warn}")
        if avg_score >= 90 and total_err == 0:
            print("[OK] 可推送生产")
            sys.exit(0)
        elif total_err == 0:
            print("[WARN] 可推送但有 warning")
            sys.exit(0)
        else:
            print("[FAIL] 有 error 需修复")
            sys.exit(1)


if __name__ == "__main__":
    main()
