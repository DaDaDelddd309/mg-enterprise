"""
W20: Self-Healing.
CI fail -> 自动定位 -> 生成 patch -> re-run CI, 循环直到 PASS 或 max.

Usage:
    from mg.heal import Healer, HealConfig
    h = Healer(project_dir=Path("."))
    result = h.heal()
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from .autofix import generate_patches, Patch, PatchStatus
from .llm_patch import LLMPatchGenerator


class HealStatus(str, Enum):
    HEALED = "healed"          # 修到 PASS
    PARTIAL = "partial"        # 部分修, 但还没 PASS
    FAILED = "failed"          # max 轮达到
    UNCHANGED = "unchanged"    # 已经没有可修的
    ERROR = "error"


@dataclass
class HealConfig:
    """Heal 配置."""
    max_rounds: int = 3
    ci_command: str = "python scripts/ci_gate.py"
    ci_json_path: str = "outputs/qa_r3/ci_gate.json"
    min_score: int = 80
    apply_patches: bool = True
    use_llm: bool = True


@dataclass
class HealRound:
    """单轮 heal 结果."""
    round_num: int
    ci_score: int
    ci_pass: bool
    failed_stages: list[str] = field(default_factory=list)
    findings_count: int = 0
    patches_generated: int = 0
    patches_applied: int = 0
    duration_ms: int = 0
    notes: str = ""


@dataclass
class HealResult:
    """整体 heal 结果."""
    status: HealStatus
    rounds: list[HealRound] = field(default_factory=list)
    initial_score: int = 0
    final_score: int = 0
    total_applied: int = 0
    duration_ms: int = 0
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "rounds": [r.__dict__ for r in self.rounds],
            "initial_score": self.initial_score,
            "final_score": self.final_score,
            "total_applied": self.total_applied,
            "duration_ms": self.duration_ms,
            "message": self.message,
        }


def parse_ci_score(ci_json: Path) -> tuple[int, bool, list[str]]:
    """从 ci_gate.json 解析 (score, pass, failed_stages)."""
    if not ci_json.exists():
        return 0, False, ["ci_json_not_found"]
    try:
        data = json.loads(ci_json.read_text(encoding="utf-8"))
    except Exception as e:
        return 0, False, [f"ci_json_parse_error: {e}"]
    score = int(data.get("overall_score", 0))
    passed = bool(data.get("overall_pass", False))
    failed = [
        s.get("stage", "")
        for s in data.get("stages", [])
        if not s.get("passed", True)
    ]
    return score, passed, failed


def collect_findings(ci_json: Path, project_dir: Path) -> list[dict]:
    """从 ci_gate.json + bandit 收集 findings."""
    out: list[dict] = []
    if not ci_json.exists():
        return out
    try:
        data = json.loads(ci_json.read_text(encoding="utf-8"))
    except Exception:
        return out
    for stage in data.get("stages", []):
        for f in stage.get("details", {}).get("findings", []):
            out.append({
                "file": f.get("file", ""),
                "line": f.get("line", 0),
                "test_id": f.get("test_id", f.get("rule_id", "X000")),
                "title": f.get("title", ""),
                "code": f.get("code", ""),
            })
    return out


def apply_patch_safe(patch: Patch, project_dir: Path) -> bool:
    """应用 patch (原子写, 同 W15)."""
    from .autofix import PatchApplier
    ap = PatchApplier(project_dir=project_dir)
    return ap.apply(patch) if hasattr(ap, "apply") else False


def run_ci(cmd: str, project_dir: Path, timeout: int = 600) -> tuple[int, bool]:
    """跑 CI 命令, 返回 (score, pass)."""
    try:
        # 安全: shell=True 改为 list 形式 (B602 修复)
        r = subprocess.run(
            cmd if isinstance(cmd, list) else cmd.split(),  # nosec B602
            shell=False, cwd=project_dir,
            capture_output=True, timeout=timeout, text=True,
        )
    except subprocess.TimeoutExpired:
        return 0, False
    ci_json = project_dir / "outputs" / "qa_r3" / "ci_gate.json"
    score, ok, _ = parse_ci_score(ci_json)
    return score, ok


class Healer:
    """Self-healing 主类."""

    def __init__(
        self,
        project_dir: Path,
        config: HealConfig | None = None,
        llm_runner: Any = None,
    ) -> None:
        self.project_dir = Path(project_dir)
        self.config = config or HealConfig()
        self.llm = LLMPatchGenerator(runner=llm_runner) if self.config.use_llm else None

    def heal(self) -> HealResult:
        """跑 heal 循环."""
        t0 = time.time()
        result = HealResult(status=HealStatus.ERROR, message="not started")
        ci_json = self.project_dir / self.config.ci_json_path
        # 初始状态
        init_score, init_pass, init_failed = parse_ci_score(ci_json)
        result.initial_score = init_score
        if init_pass and init_score >= self.config.min_score:
            result.status = HealStatus.HEALED
            result.final_score = init_score
            result.message = "already passing"
            result.duration_ms = int((time.time() - t0) * 1000)
            return result
        # 跑循环
        cur_score = init_score
        for rnd in range(1, self.config.max_rounds + 1):
            rt0 = time.time()
            # 1. 收集 findings
            findings = collect_findings(ci_json, self.project_dir)
            if not findings:
                # 跑 CI 看是否过
                score, ok = run_ci(self.config.ci_command, self.project_dir)
                if ok:
                    result.status = HealStatus.HEALED
                    result.final_score = score
                    result.message = f"passed at round {rnd} without patches"
                    break
                result.status = HealStatus.UNCHANGED
                result.final_score = score
                result.message = "no findings, but CI still fails"
                break
            # 2. 生成 patch
            ps = generate_patches(findings)
            # 3. 补 LLM patch (W19)
            llm_count = 0
            if self.llm:
                for f in findings:
                    code = f.get("code", "")
                    if not code:
                        continue
                    p = self.llm.generate(
                        f["file"], f["line"], f.get("title", ""), code,
                    )
                    if p:
                        llm_count += 1
            # 4. 应用 patch
            applied = 0
            if self.config.apply_patches:
                for p in ps.patches:
                    if p.status == PatchStatus.AUTO_APPLYABLE:
                        if apply_patch_safe(p, self.project_dir):
                            applied += 1
            # 5. 跑 CI
            new_score, new_pass = run_ci(self.config.ci_command, self.project_dir)
            cur_score = new_score
            result.rounds.append(HealRound(
                round_num=rnd,
                ci_score=new_score,
                ci_pass=new_pass,
                failed_stages=[s for s in parse_ci_score(ci_json)[2]],
                findings_count=len(findings),
                patches_generated=len(ps.patches),
                patches_applied=applied,
                duration_ms=int((time.time() - rt0) * 1000),
                notes=f"llm_proposals={llm_count}",
            ))
            result.total_applied += applied
            if new_pass and new_score >= self.config.min_score:
                result.status = HealStatus.HEALED
                result.final_score = new_score
                result.message = f"healed at round {rnd}"
                break
        else:
            # max rounds reached
            result.status = HealStatus.FAILED if not result.rounds else HealStatus.PARTIAL
            result.final_score = cur_score
            result.message = f"max rounds ({self.config.max_rounds}) reached, score={cur_score}"
        result.duration_ms = int((time.time() - t0) * 1000)
        return result
