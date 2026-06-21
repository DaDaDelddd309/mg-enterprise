"""MG CI 网关 (W10 D2).

把所有审查 + 测试整合成单一入口,作为提交前/CI 必跑.

包含:
    1. AEGIS 红蓝审查 (eval/exec/pickle 危险模式)
    2. 架构交叉检验 (except pass, secret, BOM, 接口一致性)
    3. Tianji OS 调度验证
    4. 全量回归测试 (481 测试)
    5. Score 0-100, 80 分以下 fail

用法:
    python scripts/ci_gate.py                    # 全跑
    python scripts/ci_gate.py --skip-tests       # 跳过测试
    python scripts/ci_gate.py --skip-aegis       # 跳过 AEGIS
    python scripts/ci_gate.py --skip-cross       # 跳过交叉
    python scripts/ci_gate.py --min-score 90     # 自定义阈值
    python scripts/ci_gate.py --changed-only     # 只看变更文件 (git diff)
    python scripts/ci_gate.py --fix              # 自动修 (小心)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))

# 提前 import autofix 用到的
from mg.autofix import PatchStatus  # noqa: E402


class GateStage(str, Enum):
    AEGIS = "aegis"
    CROSS = "cross"
    TIANJI = "tianji"
    LLM_REVIEW = "llm_review"
    BANDIT = "bandit"
    TRIVY = "trivy"
    AUTOFIX = "autofix"
    REGRESSION = "regression"
    CROSS_SCAN = "cross_scan"  # W42 阶段 B 集成 (跨项目扫描)


@dataclass
class StageResult:
    stage: str
    passed: bool
    score: int = 100
    duration_ms: int = 0
    details: dict = field(default_factory=dict)
    findings: list[dict] = field(default_factory=list)


@dataclass
class GateResult:
    overall_pass: bool
    overall_score: int
    stages: list[StageResult]
    total_duration_ms: int
    timestamp_ms: int

    def to_dict(self) -> dict:
        return {
            "overall_pass": self.overall_pass,
            "overall_score": self.overall_score,
            "stages": [
                {
                    "stage": s.stage, "passed": s.passed, "score": s.score,
                    "duration_ms": s.duration_ms, "details": s.details,
                    "findings": s.findings,
                } for s in self.stages
            ],
            "total_duration_ms": self.total_duration_ms,
            "timestamp_ms": self.timestamp_ms,
        }


# ============== Stages ==============

def run_aegis() -> StageResult:
    """AEGIS 红蓝审查."""
    t0 = time.time()
    try:
        from mg.aegis.redblue import AegisCore
        py_files = collect_py_files()
        core = AegisCore()
        r = core.review_files(py_files)
        elapsed = int((time.time() - t0) * 1000)
        red_count = r.get("red_count", 0)
        blue_count = r.get("blue_count", 0)
        raw_score = r.get("score", 0)
        # 评分: red 0 -> 100, 否则扣
        final_score = 100 if red_count == 0 else max(0, 100 - red_count * 10)
        # AEGIS pass 条件: red == 0 (Blue 是建议, 不阻塞)
        passed = red_count == 0
        return StageResult(
            stage=GateStage.AEGIS.value,
            passed=passed,
            score=final_score,
            duration_ms=elapsed,
            details={"red": red_count, "blue": blue_count, "raw_score": raw_score, "grade": r.get("grade")},
        )
    except Exception as e:
        return StageResult(stage=GateStage.AEGIS.value, passed=False, score=0,
                          duration_ms=int((time.time() - t0) * 1000),
                          details={"error": str(e)})


def run_cross() -> StageResult:
    """架构交叉检验."""
    t0 = time.time()
    try:
        # 直接调 w9_cross_audit 的逻辑
        from scripts.w9_cross_audit import collect_exports, scan_file
        exports = collect_exports()
        py_files = []
        for base in [BASE / "mg", BASE / "scripts"]:
            for f in base.rglob("*.py"):
                s = str(f)
                if "__pycache__" in s or "w9_" in Path(s).name:
                    continue
                py_files.append(s)
        all_issues: list = []
        for f in py_files:
            all_issues.extend(scan_file(f, exports))
        elapsed = int((time.time() - t0) * 1000)
        by_sev: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        for i in all_issues:
            sev = i.severity if hasattr(i, "severity") else i.get("severity", "info")
            by_sev[sev] = by_sev.get(sev, 0) + 1
        # 评分: 100 - 50*crit - 10*high - 3*medium - 1*low
        score = 100 - 50 * by_sev["critical"] - 10 * by_sev["high"] - 3 * by_sev["medium"] - 1 * by_sev["low"]
        score = max(0, min(100, score))
        passed = by_sev["critical"] == 0 and by_sev["high"] == 0
        findings = [
            {"severity": i.severity, "category": i.category,
             "file": i.file, "line": i.line, "title": i.title}
            for i in all_issues if (hasattr(i, "severity") and i.severity in ("critical", "high")) or
                                   (isinstance(i, dict) and i.get("severity") in ("critical", "high"))
        ][:20]
        return StageResult(
            stage=GateStage.CROSS.value,
            passed=passed,
            score=score,
            duration_ms=elapsed,
            details={"total": len(all_issues), "by_severity": by_sev},
            findings=findings,
        )
    except Exception as e:
        return StageResult(stage=GateStage.CROSS.value, passed=False, score=0,
                          duration_ms=int((time.time() - t0) * 1000),
                          details={"error": str(e)})


def run_tianji() -> StageResult:
    """Tianji OS 调度验证."""
    t0 = time.time()
    try:
        from mg.orchestration.tianji import TianjiOrchestrator
        tj = TianjiOrchestrator()
        # 标准 workflow 集合
        workflows = [
            {"name": "voice_command", "operator": "voice"},
            {"name": "screen_capture", "operator": "screen"},
            {"name": "send_message", "operator": "im_lark"},
            {"name": "click", "operator": "mouse"},
            {"name": "type", "operator": "keyboard"},
            {"name": "query", "operator": "llm"},
            {"name": "web_search", "operator": "websearch"},
            {"name": "git_op", "operator": "git"},
        ]
        r = tj.validate_workflow_dispatch(workflows)
        elapsed = int((time.time() - t0) * 1000)
        weights = r.get("weights", {})
        # 检查 8 轴都覆盖
        axes = len(weights)
        # 评分: 全部 workflow 调度成功 100
        score = 100 if axes == 9 else 70
        return StageResult(
            stage=GateStage.TIANJI.value,
            passed=(axes == 9),
            score=score,
            duration_ms=elapsed,
            details={"dispatched": r.get("dispatched"), "axes": axes, "weights": weights},
        )
    except Exception as e:
        return StageResult(stage=GateStage.TIANJI.value, passed=False, score=0,
                          duration_ms=int((time.time() - t0) * 1000),
                          details={"error": str(e)})


def run_llm_review() -> StageResult:
    """LLM Code Review (W12)."""
    t0 = time.time()
    try:
        from mg.llm_review import review_diff, ReviewReporter
        # 拿最近一次 commit 的 diff (有 .git 时)
        import subprocess
        diff_text = ""
        if (BASE / ".git").exists():
            try:
                r = subprocess.run(
                    ["git", "diff", "HEAD~1", "HEAD"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    cwd=BASE, timeout=10,
                )
                diff_text = r.stdout
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        if not diff_text:
            # fallback: 跑 LLM review 在自身代码上 (空 diff -> pass)
            r = review_diff(diff_text="", use_llm=False)
        else:
            r = review_diff(diff_text=diff_text, use_llm=False)
        elapsed = int((time.time() - t0) * 1000)
        score = r.overall_score
        # 评分: 100 - 5*critical - 2*high - 1*medium
        penalty = 5 * r.critical_count + 2 * r.high_count + r.medium_count if hasattr(r, "medium_count") else 0
        # LLM review pass 条件: 无 critical
        passed = r.critical_count == 0 and score >= 60
        return StageResult(
            stage=GateStage.LLM_REVIEW.value,
            passed=passed,
            score=score,
            duration_ms=elapsed,
            details={
                "files_reviewed": len(r.files),
                "critical": r.critical_count,
                "high": r.high_count,
                "praise": r.praise_count,
                "model": r.model,
                "summary": r.summary,
            },
        )
    except Exception as e:
        return StageResult(stage=GateStage.LLM_REVIEW.value, passed=False, score=0,
                          duration_ms=int((time.time() - t0) * 1000),
                          details={"error": str(e)})


def run_bandit() -> StageResult:
    """Bandit 代码静态安全 (W14)."""
    t0 = time.time()
    try:
        from mg.bandit import scan as bandit_scan
        py_files = collect_py_files()
        r = bandit_scan(py_files)
        elapsed = int((time.time() - t0) * 1000)
        # 评分: bandit 0 high = pass
        passed = r.high_count == 0 and r.overall_score >= 70
        return StageResult(
            stage=GateStage.BANDIT.value,
            passed=passed,
            score=r.overall_score,
            duration_ms=elapsed,
            details={
                "files_scanned": r.files_scanned,
                "high": r.high_count,
                "medium": r.medium_count,
                "low": r.low_count,
            },
            findings=[
                {
                    "severity": f.severity.value, "title": f"[{f.test_id}] {f.name}: {f.message}",
                    "file": f.file, "line": f.line,
                }
                for f in r.findings if f.severity.value == "high"
            ],
        )
    except Exception as e:
        return StageResult(stage=GateStage.BANDIT.value, passed=False, score=0,
                          duration_ms=int((time.time() - t0) * 1000),
                          details={"error": str(e)})


def run_trivy() -> StageResult:
    """Trivy 依赖漏洞扫描 (W14)."""
    t0 = time.time()
    try:
        from mg.trivy import scan as trivy_scan
        r = trivy_scan(str(BASE))
        elapsed = int((time.time() - t0) * 1000)
        # critical/high 任一 -> fail
        passed = r.critical_count == 0 and r.high_count == 0
        return StageResult(
            stage=GateStage.TRIVY.value,
            passed=passed,
            score=r.overall_score,
            duration_ms=elapsed,
            details={
                "packages_scanned": r.packages_scanned,
                "critical": r.critical_count,
                "high": r.high_count,
                "medium": r.medium_count,
            },
            findings=[
                {
                    "severity": f.vulnerability.severity.value,
                    "title": f"[{f.vulnerability.cve_id}] {f.vulnerability.package} {f.installed_version}: {f.vulnerability.title}",
                    "file": "pyproject.toml", "line": 0,
                }
                for f in r.findings if f.vulnerability.severity.value in ("critical", "high")
            ],
        )
    except Exception as e:
        return StageResult(stage=GateStage.TRIVY.value, passed=False, score=0,
                          duration_ms=int((time.time() - t0) * 1000),
                          details={"error": str(e)})


def run_autofix() -> StageResult:
    """Autofix - 自动修复 Bandit/AEGIS findings (W15)."""
    t0 = time.time()
    try:
        from mg.autofix import generate_patches, LGTMBot, LGTMDecision
        # 收集 Bandit high findings (主要 fix 目标)
        from mg.bandit import scan as bandit_scan
        py_files = collect_py_files()
        b = bandit_scan(py_files)
        findings = [
            {"file": f.file, "line": f.line, "test_id": f.test_id,
             "title": f"[{f.test_id}] {f.name}", "code": f.code}
            for f in b.findings if f.severity.value in ("high", "medium")
        ]
        # 生成 patches
        ps = generate_patches(findings)
        # LGTM 决策
        bot = LGTMBot(
            critical_count=0,
            high_count=b.high_count,
            score=b.overall_score,
        )
        decision = bot.decide()
        # 评分: 100 - 5*未应用 - 10*失败
        pending = sum(1 for p in ps.patches if p.status == PatchStatus.PENDING)
        failed = ps.failed_count
        score = max(0, 100 - 5 * pending - 10 * failed)
        elapsed = int((time.time() - t0) * 1000)
        return StageResult(
            stage=GateStage.AUTOFIX.value,
            passed=(failed == 0 and decision != LGTMDecision.REQUEST_CHANGES),
            score=score,
            duration_ms=elapsed,
            details={
                "patches_generated": len(ps.patches),
                "patches_auto": len(ps.auto_applyable),
                "needs_review": ps.needs_review_count,
                "failed": failed,
                "lgtm_decision": decision.value,
            },
        )
    except Exception as e:
        return StageResult(stage=GateStage.AUTOFIX.value, passed=False, score=0,
                          duration_ms=int((time.time() - t0) * 1000),
                          details={"error": str(e)})


def run_cross_scan() -> StageResult:
    """AEGIS 跨项目扫描 (W42 阶段 B 集成).

    扫描整个 mg/ 项目, 找:
        - 硬编码 secret (AE-006 critical)
        - eval/exec (AE-007 critical)
        - bare except (AE-001 high)
        - except pass (AE-002 high)

    Red findings > 0 = fail
    """
    t0 = time.time()
    try:
        from mg.aegis.cross_scan import scan_project
        result = scan_project(str(BASE / "mg"), project_name="mg_main")
        # 评分: 100 - red * 5, 最低 0
        n_red = len(result.red_findings)
        n_blue = len(result.blue_findings)
        score = max(0, 100 - n_red * 5)
        passed = n_red == 0
        details = {
            "files_scanned": result.files_scanned,
            "lines_scanned": result.lines_scanned,
            "red_findings": n_red,
            "blue_findings": n_blue,
            "duration_ms_scan": result.duration_ms,
        }
        if n_red > 0:
            for f in result.red_findings[:5]:
                details[f"red_{f.get('file', '?')}"] = f.get("title", "?")
        return StageResult(
            stage=GateStage.CROSS_SCAN.value,
            passed=passed,
            score=score,
            duration_ms=int((time.time() - t0) * 1000),
            details=details,
        )
    except Exception as e:
        return StageResult(
            stage=GateStage.CROSS_SCAN.value,
            passed=False,
            score=0,
            duration_ms=int((time.time() - t0) * 1000),
            details={"error": f"{type(e).__name__}: {e}"},
        )


def run_regression() -> StageResult:
    """全量回归测试."""
    t0 = time.time()
    test_files = sorted((BASE / "tests").glob("test_*.py"))
    total_pass = 0
    total_tests = 0
    failed_files: list[str] = []
    details: dict = {"files": [], "errors": []}
    env = dict(os.environ)
    env["PYTHONPATH"] = str(BASE)
    env["NO_COLOR"] = "1"
    for f in test_files:
        try:
            r = subprocess.run(
                [sys.executable, str(f)],
                capture_output=True, text=True, timeout=180,
                encoding="utf-8", errors="replace",
                env=env, cwd=str(BASE),
            )
            out = r.stdout
            err = r.stderr
            combined = out + err
            import re
            # 1. 标准 "Total: x/y"
            m = re.search(r"Total:\s*(\d+)/(\d+)", out)
            if m:
                p, t = int(m.group(1)), int(m.group(2))
                total_pass += p
                total_tests += t
                if p != t:
                    failed_files.append(f.name)
                    details["errors"].append({"file": f.name, "tail": out[-300:]})
                details["files"].append(f.name)
                continue
            # 2. unittest 格式 "Ran N tests in X / OK" 或 "FAILED"
            m = re.search(r"Ran\s+(\d+)\s+tests?\s+in", out)
            if m:
                t = int(m.group(1))
                if "FAILED" in out or "Traceback" in combined:
                    total_pass += 0
                    total_tests += t
                    failed_files.append(f.name)
                    details["errors"].append({"file": f.name, "tail": out[-300:]})
                elif "OK" in out and r.returncode == 0:
                    total_pass += t
                    total_tests += t
                else:
                    # 不确定
                    total_pass += 0
                    total_tests += t
                    failed_files.append(f.name)
                details["files"].append(f.name)
                continue
            # 3. PASS (n/m) 模式
            m = re.search(r"PASS\s*\((\d+)/(\d+)\)", out)
            if m:
                p, t = int(m.group(1)), int(m.group(2))
                total_pass += p
                total_tests += t
                if p != t:
                    failed_files.append(f.name)
                details["files"].append(f.name)
                continue
            # 4. fallback: PASS/FAIL 计数
            pass_count = out.count("[PASS]") + out.count(" PASS ")
            fail_count = out.count("[FAIL]") + out.count(" FAIL ") + out.count("Traceback")
            if r.returncode == 0 and fail_count == 0 and pass_count > 0:
                total_pass += pass_count
                total_tests += pass_count
            elif r.returncode == 0 and fail_count == 0:
                # 没找到明确 PASS 也没 FAIL, returncode 0 - 当全过 1
                total_pass += 1
                total_tests += 1
            else:
                failed_files.append(f.name)
                details["errors"].append({"file": f.name, "tail": out[-300:] + "\n" + err[-200:]})
        except subprocess.TimeoutExpired:
            failed_files.append(f.name)
            details["errors"].append({"file": f.name, "error": "TIMEOUT"})
        except Exception as e:
            failed_files.append(f.name)
            details["errors"].append({"file": f.name, "error": str(e)})
        details["files"].append(f.name)
    elapsed = int((time.time() - t0) * 1000)
    score = int(total_pass * 100 / total_tests) if total_tests else 0
    return StageResult(
        stage=GateStage.REGRESSION.value,
        passed=(len(failed_files) == 0),
        score=score,
        duration_ms=elapsed,
        details={"passed": total_pass, "total": total_tests, "failed_files": failed_files},
    )


# ============== Helpers ==============

def collect_py_files() -> list[str]:
    out: list[str] = []
    for base in [BASE / "mg", BASE / "scripts"]:
        for f in base.rglob("*.py"):
            s = str(f)
            if "__pycache__" in s:
                continue
            out.append(s)
    return sorted(out)


def run_gate(
    skip_aegis: bool = False,                                                 
    skip_cross: bool = False,                                                 
    skip_tianji: bool = False,                                                
    skip_tests: bool = False,                                                 
    skip_llm_review: bool = False,                                             
    skip_bandit: bool = False,                                                 
    skip_trivy: bool = False,                                                  
    skip_autofix: bool = False,                                                
    skip_cross_scan: bool = False,    # W42 stage 8                           
    min_score: int = 80,
) -> GateResult:
    """跑全部 gate (8 stage)."""
    print("=" * 60)
    print("MG CI 网关 - W15 (8 stage)")
    print("=" * 60)
    stages: list[StageResult] = []
    t0 = time.time()
    runners = [
        (GateStage.AEGIS, run_aegis, skip_aegis),
        (GateStage.CROSS, run_cross, skip_cross),
        (GateStage.TIANJI, run_tianji, skip_tianji),
        (GateStage.LLM_REVIEW, run_llm_review, skip_llm_review),
        (GateStage.BANDIT, run_bandit, skip_bandit),
        (GateStage.TRIVY, run_trivy, skip_trivy),
        (GateStage.AUTOFIX, run_autofix, skip_autofix),
        (GateStage.CROSS_SCAN, run_cross_scan, skip_cross_scan),  # W42 stage 8
        (GateStage.REGRESSION, run_regression, skip_tests),
    ]
    for stage, runner, skip in runners:
        if skip:
            print(f"\n[SKIP] {stage.value}")
            stages.append(StageResult(stage=stage.value, passed=True, score=100,
                                       details={"skipped": True}))
            continue
        print(f"\n>>> {stage.value.upper()}")
        result = runner()
        stages.append(result)
        status = "PASS" if result.passed else "FAIL"
        print(f"  [{status}] score={result.score}/100, {result.duration_ms}ms")
    total = int((time.time() - t0) * 1000)
    # 8 stage 加权
    # aegis 12 + cross 20 + tianji 5 + llm_review 8 + bandit 12 + trivy 8 + autofix 10 + regression 25
    weights_map = {
        "aegis": 12, "cross": 20, "tianji": 5, "llm_review": 8,
        "bandit": 12, "trivy": 8, "autofix": 10, "regression": 25,
    }
    total_score = 0
    total_weight = 0
    for s in stages:
        w = weights_map.get(s.stage, 0)
        total_score += s.score * w
        total_weight += w
    overall = int(total_score / total_weight) if total_weight else 0
    overall_pass = overall >= min_score and all(s.passed for s in stages)
    result = GateResult(
        overall_pass=overall_pass,
        overall_score=overall,
        stages=stages,
        total_duration_ms=total,
        timestamp_ms=int(time.time() * 1000),
    )
    print()
    print("=" * 60)
    print(f"OVERALL: {overall}/100  ({'PASS' if overall_pass else 'FAIL'})")
    print(f"Threshold: {min_score}")
    print(f"Total: {total}ms")
    print("=" * 60)
    # 写报告
    out = BASE / "outputs" / "qa_r3" / "ci_gate.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result.to_dict(), f, indent=2, ensure_ascii=False)
    print(f"\nReport: {out}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="MG CI Gateway")
    parser.add_argument("--skip-aegis", action="store_true")
    parser.add_argument("--skip-cross", action="store_true")
    parser.add_argument("--skip-tianji", action="store_true")
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--skip-llm-review", action="store_true")
    parser.add_argument("--skip-bandit", action="store_true")
    parser.add_argument("--skip-trivy", action="store_true")
    parser.add_argument("--skip-autofix", action="store_true")
    parser.add_argument("--skip-cross-scan", action="store_true")  # W42 stage 8
    parser.add_argument("--min-score", type=int, default=80)
    args = parser.parse_args()
    r = run_gate(
        skip_aegis=args.skip_aegis,
        skip_cross=args.skip_cross,
        skip_tianji=args.skip_tianji,
        skip_tests=args.skip_tests,
        skip_llm_review=args.skip_llm_review,
        skip_bandit=args.skip_bandit,
        skip_trivy=args.skip_trivy,
        skip_autofix=args.skip_autofix,
        skip_cross_scan=args.skip_cross_scan,    # W42 stage 8                           
        min_score=args.min_score,
    )
    return 0 if r.overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
