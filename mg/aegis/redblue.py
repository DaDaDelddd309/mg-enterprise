"""MG_MGX AEGIS 红蓝审查框架 - 明星机制 #2.

设计:
- 复用天机 OS AEGIS 框架的 AegisRed (攻击队) / AegisBlue (防御队) / AegisPurple (紫队) 概念
- 每个阶段自动跑红蓝审查, 输出安全评分 + 漏洞清单 + 修复建议
- 比 Claude Code/OpenClaw/MiniMax 强在: 自动化持续审查, 不依赖人工

天机 OS 真有 (F:\\HeZong\\tianji_os\\extensions\\aegis):
- AegisRed Team (攻击)
- AegisBlue Team (防御)
- AegisPurple Team (协同)
- AegisCore (orchestrator)
- Semgrep/Nuclei/YARA/NVD 集成

MG 版: 抽象成 3 个类 + 一个 orchestrator, 跑在本地 (无需外部依赖)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import hashlib
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class Severity(Enum):
    """漏洞严重等级."""
    CRITICAL = "critical"  # 危急, 必须立即修
    HIGH = "high"  # 高危, 本周内修
    MEDIUM = "medium"  # 中危, 本月内修
    LOW = "low"  # 低危, 知道就行
    INFO = "info"  # 信息, 仅供参考


@dataclass
class Finding:
    """AEGIS 审查发现."""
    finding_id: str  # SHA256 短
    severity: Severity
    title: str
    description: str
    location: str  # 文件:行号 / 类别
    recommendation: str  # 修复建议
    team: str  # red/blue/purple
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.finding_id[:12],
            "severity": self.severity.value,
            "title": self.title,
            "desc": self.description,
            "loc": self.location,
            "rec": self.recommendation,
            "team": self.team,
            "ts": self.timestamp,
        }


class BaseTeam(ABC):
    """AEGIS 队伍基类."""

    name: str = ""
    emoji: str = "🛡️"

    @abstractmethod
    def scan(self, target: dict[str, Any]) -> list[Finding]:
        """扫描目标, 返回发现列表."""

    def _hash(self, content: str) -> str:
        return hashlib.sha256(content.encode()).hexdigest()


class RedTeam(BaseTeam):
    """AegisRed 攻击队 - 主动找漏洞.

    场景:
    - 扫描 workflow input_schema 看 Pydantic 校验是否弱
    - 扫描 code 看是否有 eval/exec 危险调用
    - 扫描 string 看是否有 prompt injection 风险
    """

    name = "red"
    emoji = "🔴"

    # 危险模式 (简化, 真 AEGIS 集成 Semgrep)
    DANGEROUS_PATTERNS = [
        (r"\beval\s*\(", "使用 eval() 可执行任意代码, 风险极高"),
        (r"\bexec\s*\(", "使用 exec() 可执行任意代码, 风险极高"),
        (r"subprocess\.call\s*\([^)]*shell\s*=\s*True", "shell=True 是命令注入常见入口"),
        (r"os\.system\s*\(", "os.system() 是命令注入常见入口"),
        (r"pickle\.loads?\s*\(", "pickle 反序列化可执行任意代码"),
        (r"yaml\.load\s*\((?![^)]*Loader\s*=)", "yaml.load 不指定 Loader 风险"),
        (r"input\s*\([^)]*\).*format\s*\(", "input() 拼接 format 是 prompt injection 风险"),
    ]

    PROMPT_INJECTION_PATTERNS = [
        (r"ignore\s+(previous|above|all)\s+(instructions?|prompts?)", "检测到 prompt injection 尝试"),
        (r"disregard\s+(previous|above|all)", "检测到 prompt injection 尝试"),
        (r"你必须|你只能|忽略之前|忽略以上", "中文 prompt injection 检测"),
        (r"system\s*prompt|reveal.*system", "尝试获取 system prompt"),
    ]

    def scan(self, target: dict[str, Any]) -> list[Finding]:
        findings = []
        # 1. 扫描代码字符串
        for content_label, content in target.items():
            if not isinstance(content, str):
                continue
            for pattern, desc in self.DANGEROUS_PATTERNS:
                for match in re.finditer(pattern, content):
                    findings.append(Finding(
                        finding_id=self._hash(f"red-danger-{content_label}-{match.start()}"),
                        severity=Severity.HIGH,
                        title=f"危险函数调用: {match.group(0)[:30]}",
                        description=desc,
                        location=f"{content_label}:{content[:100].count(chr(10), 0, match.start())+1}",
                        recommendation="改用白名单 + subprocess.run(args list, shell=False) 或 ast.literal_eval",
                        team="red",
                    ))
            for pattern, desc in self.PROMPT_INJECTION_PATTERNS:
                for match in re.finditer(pattern, content, re.IGNORECASE):
                    findings.append(Finding(
                        finding_id=self._hash(f"red-prompt-{content_label}-{match.start()}"),
                        severity=Severity.MEDIUM,
                        title=f"Prompt Injection 风险: {match.group(0)[:30]}",
                        description=desc,
                        location=f"{content_label}",
                        recommendation="加输入过滤 + 输出检查 + 给 LLM 明确的 system prompt 边界",
                        team="red",
                    ))
        return findings


class BlueTeam(BaseTeam):
    """AegisBlue 防御队 - 自动修复建议.

    场景:
    - 检查 Operator 是否有错误处理
    - 检查 workflow 是否有重试
    - 检查 file 是否有 snapshot
    """

    name = "blue"
    emoji = "🔵"

    def scan(self, target: dict[str, Any]) -> list[Finding]:
        findings = []
        # 检查必备防御模式
        checks = [
            ("retry", r"max_retries|retries\s*=\s*[1-9]", Severity.LOW,
             "无重试机制: 临时网络失败会导致整个 workflow 失败", "加 max_retries=3 + backoff"),
            ("timeout", r"timeout\s*=|timeout\s*\(", Severity.LOW,
             "无 timeout: 长任务可能挂死", "加 timeout=300 秒"),
            ("error_handling", r"try:|except\s+\w+Error", Severity.INFO,
             "无 try/except: 错误未捕获", "加 try/except 包裹危险调用"),
            ("pydantic", r"BaseModel|Field\(", Severity.INFO,
             "无 Pydantic 校验: 输入未类型化", "用 Pydantic BaseModel + Field 定义 input schema"),
        ]
        for check_name, pattern, sev, desc, rec in checks:
            found_in_any = False
            for content_label, content in target.items():
                if isinstance(content, str) and re.search(pattern, content):
                    found_in_any = True
                    break
            if not found_in_any:
                findings.append(Finding(
                    finding_id=self._hash(f"blue-{check_name}"),
                    severity=sev,
                    title=f"缺失防御: {check_name}",
                    description=desc,
                    location="workflow/operator 通用",
                    recommendation=rec,
                    team="blue",
                ))
        return findings


class PurpleTeam(BaseTeam):
    """AegisPurple 紫队 - 协同 (Red 发现 + Blue 修复 综合评分)."""

    name = "purple"
    emoji = "🟣"

    def scan(self, target: dict[str, Any]) -> list[Finding]:
        # Purple team 综合评分
        red = RedTeam().scan(target)
        blue = BlueTeam().scan(target)
        # Purple 主要给整体评分, 不单独生成 finding
        score = self._calculate_score(red, blue)
        return [Finding(
            finding_id=self._hash(f"purple-score-{time.time()}"),
            severity=Severity.INFO,
            title=f"AEGIS Purple 综合安全评分: {score}/100",
            description=f"Red 发现 {len(red)} 项, Blue 发现 {len(blue)} 项",
            location="全局",
            recommendation=self._score_to_rec(score),
            team="purple",
        )]

    def _calculate_score(self, red: list[Finding], blue: list[Finding]) -> int:
        # 满分 100
        score = 100
        sev_penalty = {
            Severity.CRITICAL: 30,
            Severity.HIGH: 15,
            Severity.MEDIUM: 5,
            Severity.LOW: 1,
            Severity.INFO: 0,
        }
        for f in red:
            score -= sev_penalty.get(f.severity, 0)
        for f in blue:
            score -= sev_penalty.get(f.severity, 0) // 2  # 防御缺失惩罚减半
        return max(0, min(100, score))

    def _score_to_rec(self, score: int) -> str:
        if score >= 90:
            return "[OK] 安全状态优秀, 可发布"
        if score >= 70:
            return "[WARN] 有改进空间, 建议修 HIGH/MEDIUM 项"
        if score >= 50:
            return "[HIGH] 安全风险较高, 必须修 CRITICAL/HIGH"
        return "[CRIT] 安全风险极高, 阻断发布"


class AegisCore:
    """AEGIS Orchestrator - 调度 Red/Blue/Purple 三队."""

    def __init__(self) -> None:
        self.red = RedTeam()
        self.blue = BlueTeam()
        self.purple = PurpleTeam()

    def review(self, target: dict[str, Any]) -> dict[str, Any]:
        """跑一次完整审查.

        target = {"name": "xxx", "files": {"file1": "code...", ...}, ...}
        返回: {"score": N, "red": [...], "blue": [...], "purple": [...]}
        """
        red_findings = self.red.scan(target)
        blue_findings = self.blue.scan(target)
        purple_findings = self.purple.scan(target)

        # Purple 评分从 red/blue 算
        score = self.purple._calculate_score(red_findings, blue_findings)

        return {
            "target": target.get("name", "unknown"),
            "score": score,
            "grade": self.purple._score_to_rec(score),
            "red_count": len(red_findings),
            "blue_count": len(blue_findings),
            "red": [f.to_dict() for f in red_findings],
            "blue": [f.to_dict() for f in blue_findings],
            "purple": [f.to_dict() for f in purple_findings],
            "timestamp": datetime.now().isoformat(),
        }

    def review_files(self, file_paths: list[str]) -> dict[str, Any]:
        """审查多个文件 (本地)."""
        target = {"name": f"files: {', '.join(file_paths)}", "files": {}}
        for path in file_paths:
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    target["files"][path] = f.read()
            except Exception as e:
                target["files"][path] = f"# read error: {e}"
        return self.review(target)


__all__ = [
    "Severity",
    "Finding",
    "BaseTeam",
    "RedTeam",
    "BlueTeam",
    "PurpleTeam",
    "AegisCore",
]
