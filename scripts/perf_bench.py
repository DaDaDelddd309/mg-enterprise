"""MG 性能基准 (W13 D2).

跑一组关键指标, 写历史, 用于回归检测.

指标:
    1. 模块 import time (mg.* 关键模块)
    2. 函数运行时间 (特定核心操作)
    3. CLI 启动时间 (mg --help)
    4. 内存使用 (psutil)

不依赖外部 profiling 库 (cProfile 慢, 噪音大), 用最简 time.perf_counter().
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))


@dataclass
class PerfMetric:
    """单个性能指标."""
    name: str
    value_ms: float
    threshold_ms: float
    category: str  # "import" | "function" | "cli" | "memory"
    passed: bool
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value_ms": round(self.value_ms, 3),
            "threshold_ms": self.threshold_ms,
            "category": self.category,
            "passed": self.passed,
            "extra": self.extra,
        }


# ============== 基准测试 ==============

def bench_import_time() -> list[PerfMetric]:
    """测量关键模块 import 时间."""
    metrics: list[PerfMetric] = []
    targets = [
        ("mg", 500),
        ("mg.core", 200),
        ("mg.aegis", 300),
        ("mg.im_lark", 400),
        ("mg.im_slack", 400),
        ("mg.voice_wake", 500),
        ("mg.webrtc", 500),
        ("mg.whisper_local", 500),
        ("mg.llm_review", 500),
    ]
    for mod_name, threshold_ms in targets:
        # 删缓存, 保证冷启动
        for k in list(sys.modules):
            if k == mod_name or k.startswith(mod_name + "."):
                del sys.modules[k]
        t0 = time.perf_counter()
        try:
            __import__(mod_name)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            passed = elapsed_ms <= threshold_ms
        except Exception as e:
            elapsed_ms = threshold_ms * 2
            passed = False
            metrics.append(PerfMetric(
                name=f"import:{mod_name}", value_ms=elapsed_ms,
                threshold_ms=threshold_ms, category="import", passed=False,
                extra={"error": str(e)},
            ))
            continue
        metrics.append(PerfMetric(
            name=f"import:{mod_name}", value_ms=elapsed_ms,
            threshold_ms=threshold_ms, category="import", passed=passed,
        ))
    return metrics


def bench_function_time() -> list[PerfMetric]:
    """测量关键函数运行时间."""
    metrics: list[PerfMetric] = []
    # 测试 1: AEGIS 红蓝 (无文件, 看初始化时间)
    try:
        from mg.aegis.redblue import AegisCore
        t0 = time.perf_counter()
        core = AegisCore()
        elapsed = (time.perf_counter() - t0) * 1000
        metrics.append(PerfMetric(
            name="fn:aegis_init", value_ms=elapsed, threshold_ms=100,
            category="function", passed=elapsed <= 100,
        ))
    except Exception as e:
        metrics.append(PerfMetric(
            name="fn:aegis_init", value_ms=0, threshold_ms=100,
            category="function", passed=False, extra={"error": str(e)},
        ))
    # 测试 2: WakeTrainer 默认实例
    try:
        from mg.wake_train import WakeWord, WakeWordTrainer
        t0 = time.perf_counter()
        w = WakeWordTrainer(WakeWord(name="perf"))
        elapsed = (time.perf_counter() - t0) * 1000
        metrics.append(PerfMetric(
            name="fn:wake_trainer_init", value_ms=elapsed, threshold_ms=50,
            category="function", passed=elapsed <= 50,
        ))
    except Exception as e:
        metrics.append(PerfMetric(
            name="fn:wake_trainer_init", value_ms=0, threshold_ms=50,
            category="function", passed=False, extra={"error": str(e)},
        ))
    # 测试 3: JitterBuffer 1000 push
    try:
        from mg.webrtc import JitterBuffer, RTPPacket
        from mg.voice_wake import generate_tone_pcm
        jb = JitterBuffer()
        payload = generate_tone_pcm(440, 1)  # 1ms
        t0 = time.perf_counter()
        for i in range(1000):
            jb.push(RTPPacket(seq=i, ts_ms=i, payload=payload))
        elapsed = (time.perf_counter() - t0) * 1000
        metrics.append(PerfMetric(
            name="fn:jitter_1000_push", value_ms=elapsed, threshold_ms=200,
            category="function", passed=elapsed <= 200,
        ))
    except Exception as e:
        metrics.append(PerfMetric(
            name="fn:jitter_1000_push", value_ms=0, threshold_ms=200,
            category="function", passed=False, extra={"error": str(e)},
        ))
    # 测试 4: DiffParser 解析大 diff
    try:
        from mg.llm_review import DiffParser
        # 构造大 diff (100 files, 10 hunks each)
        big = "\n".join([f"diff --git a/f{i}.py b/f{i}.py\n@@ -1,1 +1,2 @@\n+x{i}\n+line2" for i in range(100)])
        p = DiffParser()
        t0 = time.perf_counter()
        files = p.parse(big)
        elapsed = (time.perf_counter() - t0) * 1000
        metrics.append(PerfMetric(
            name="fn:diff_parser_100_files", value_ms=elapsed, threshold_ms=500,
            category="function", passed=elapsed <= 500,
            extra={"files_parsed": len(files)},
        ))
    except Exception as e:
        metrics.append(PerfMetric(
            name="fn:diff_parser_100_files", value_ms=0, threshold_ms=500,
            category="function", passed=False, extra={"error": str(e)},
        ))
    return metrics


def bench_cli_startup() -> list[PerfMetric]:
    """CLI 启动时间."""
    metrics: list[PerfMetric] = []
    # 测 `python -c "import mg"` 冷启动
    env = dict(os.environ)
    env["PYTHONPATH"] = str(BASE)
    env["NO_COLOR"] = "1"
    try:
        t0 = time.perf_counter()
        r = subprocess.run(
            [sys.executable, "-c", "import mg"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, cwd=str(BASE), timeout=10,
        )
        elapsed = (time.perf_counter() - t0) * 1000
        passed = elapsed <= 3000 and r.returncode == 0
        metrics.append(PerfMetric(
            name="cli:cold_import", value_ms=elapsed, threshold_ms=3000,
            category="cli", passed=passed,
            extra={"returncode": r.returncode},
        ))
    except Exception as e:
        metrics.append(PerfMetric(
            name="cli:cold_import", value_ms=0, threshold_ms=3000,
            category="cli", passed=False, extra={"error": str(e)},
        ))
    return metrics


def bench_memory() -> list[PerfMetric]:
    """内存使用."""
    metrics: list[PerfMetric] = []
    try:
        import os
        import psutil
        process = psutil.Process(os.getpid())
        rss_mb = process.memory_info().rss / 1024 / 1024
        passed = rss_mb < 500  # 500MB
        metrics.append(PerfMetric(
            name="memory:rss", value_ms=rss_mb, threshold_ms=500,
            category="memory", passed=passed,
            extra={"rss_mb": round(rss_mb, 1)},
        ))
    except ImportError:
        # psutil not available, skip
        pass
    except Exception as e:
        metrics.append(PerfMetric(
            name="memory:rss", value_ms=0, threshold_ms=500,
            category="memory", passed=False, extra={"error": str(e)},
        ))
    return metrics


# ============== 主流程 ==============

@dataclass
class PerfReport:
    """完整 perf 报告."""
    metrics: list[PerfMetric] = field(default_factory=list)
    timestamp_ms: int = 0
    duration_ms: int = 0
    python_version: str = ""
    passed: int = 0
    failed: int = 0

    @property
    def overall_score(self) -> int:
        if not self.metrics:
            return 100
        # 评分: 通过比例 * 100
        return int(self.passed * 100 / len(self.metrics))

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp_ms": self.timestamp_ms,
            "duration_ms": self.duration_ms,
            "python_version": self.python_version,
            "metrics": [m.to_dict() for m in self.metrics],
            "passed": self.passed,
            "failed": self.failed,
            "overall_score": self.overall_score,
        }


def run_benchmarks() -> PerfReport:
    """跑全部基准."""
    t0 = time.time()
    metrics: list[PerfMetric] = []
    for fn in [bench_import_time, bench_function_time, bench_cli_startup, bench_memory]:
        try:
            metrics.extend(fn())
        except Exception as e:
            metrics.append(PerfMetric(
                name=f"bench:{fn.__name__}", value_ms=0, threshold_ms=0,
                category="error", passed=False, extra={"error": str(e)},
            ))
    return PerfReport(
        metrics=metrics,
        timestamp_ms=int(time.time() * 1000),
        duration_ms=int((time.time() - t0) * 1000),
        python_version=sys.version,
        passed=sum(1 for m in metrics if m.passed),
        failed=sum(1 for m in metrics if not m.passed),
    )


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="MG 性能基准")
    parser.add_argument("--output", help="JSON 输出路径")
    parser.add_argument("--min-score", type=int, default=80)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    r = run_benchmarks()
    print(f"Performance: {r.passed}/{len(r.metrics)} passed, score={r.overall_score}/100")
    print(f"Duration: {r.duration_ms}ms")
    # 详情
    by_cat: dict[str, list[PerfMetric]] = {}
    for m in r.metrics:
        by_cat.setdefault(m.category, []).append(m)
    for cat, items in by_cat.items():
        passed = sum(1 for m in items if m.passed)
        print(f"  {cat:10} {passed}/{len(items)} passed")
    for m in r.metrics:
        if not m.passed:
            print(f"  [FAIL] {m.name}: {m.value_ms:.1f}ms > {m.threshold_ms}ms")
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(r.to_dict(), f, indent=2, ensure_ascii=False)
        print(f"Report: {args.output}")
    if not args.quiet and r.overall_score < args.min_score:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
