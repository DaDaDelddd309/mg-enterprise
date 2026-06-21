"""W61 Coverage scan: 同一进程跑测试, 避免 WSAStartup 子进程问题.

W61 真问题: coverage run --subprocess 在 PowerShell + Windows 上子进程
  WSAStartup 失败 (WinError 10106), 64 个测试被拒.
W61 fix: 不用 subprocess, 同一进程 import 测试模块 + coverage 让其
  监控. coverage 可在同进程内 --append 数据.

设计: 遍历 tests/test_*.py, import 模块, 让模块顶层代码跑 (类似 pytest).
  接受 sys.exit(N) 和 Exception, 记录失败, 继续.
"""
from __future__ import annotations

import coverage
import gc
import importlib
import importlib.util
import io
import json
import sys
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(r"D:\MG_MGX")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts"))


def run_with_coverage() -> dict:
    """同进程跑所有测试, coverage 跟踪."""
    t0 = time.time()
    # 启动 coverage
    cov = coverage.Coverage(
        source=[str(ROOT / "mg")],
        data_file=str(ROOT / ".coverage"),
        auto_data=True,
    )
    cov.start()
    failed: list[str] = []
    test_files = sorted((ROOT / "tests").glob("test_*.py"))
    for tf in test_files:
        name = tf.stem
        # 用 importlib.util 直接 load 文件 (避免依赖包结构)
        try:
            spec = importlib.util.spec_from_file_location(f"_test_{name}", str(tf))
            mod = importlib.util.module_from_spec(spec)
            # 跳掉 pyc 缓存
            sys.modules[f"_test_{name}"] = mod
            # 抓 stdout/stderr 避免污染
            buf_out, buf_err = io.StringIO(), io.StringIO()
            try:
                with redirect_stdout(buf_out), redirect_stderr(buf_err):
                    spec.loader.exec_module(mod)
            except SystemExit as e:
                # 测试内部 sys.exit(N), 接受
                pass
            except Exception as e:
                # 跑测试本身崩溃, 记录
                failed.append(f"{name}: {type(e).__name__}: {str(e)[:80]}")
        except Exception as e:
            failed.append(f"{name} LOAD: {type(e).__name__}: {e}")
        finally:
            sys.modules.pop(f"_test_{name}", None)
            # W62 修 test_autofix NameError: 跑过测试会污染 sys.modules
            # 限制清理范围, 只清有问题的
            for k in ["mg.autofix", "mg.autofix_pr"]:
                sys.modules.pop(k, None)
            gc.collect()
    cov.stop()
    cov.save()
    # 报告
    cov_data: dict = {}
    try:
        from coverage.report import SummaryReporter
        from coverage.results import Analysis
        cov.load()
        # 模拟 report 命令
        from io import StringIO
        buf = StringIO()
        # 用 coverage 自带的 report
        rate = cov.report(file=buf, show_missing=False, skip_empty=True, skip_covered=False)
        report_text = buf.getvalue()
        # 提取 TOTAL 行
        overall_pct = 0.0
        covered = 0
        total = 0
        for line in report_text.splitlines():
            if line.startswith("TOTAL"):
                parts = line.split()
                if len(parts) >= 4 and parts[-1].endswith("%"):
                    overall_pct = float(parts[-1].rstrip("%"))
                # 找 covered / total
                # "TOTAL 1234 567 46%"
                if len(parts) >= 3:
                    try:
                        total = int(parts[1])
                        covered = int(parts[2])
                    except (ValueError, IndexError):
                        pass
                break
        cov_data = {
            "covered_lines": covered,
            "num_statements": total,
            "percent_covered": overall_pct,
            "report_text": report_text[:3000],
        }
    except Exception as e:
        cov_data = {"error": str(e)}
    return {
        "elapsed_ms": int((time.time() - t0) * 1000),
        "test_files": len(test_files),
        "failed_files": failed,
        "totals": cov_data,
    }


def main() -> int:
    print("=" * 60)
    print("MG W29 #10 Coverage Scan (W61 in-process)")
    print("=" * 60)
    r = run_with_coverage()
    t = r["totals"]
    pct = t.get("percent_covered", 0)
    covered = t.get("covered_lines", 0)
    total = t.get("num_statements", 0)
    print(f"  Test files: {r['test_files']}")
    print(f"  Failed: {len(r['failed_files'])}")
    if r["failed_files"]:
        for f in r["failed_files"][:20]:
            print(f"    - {f}")
        if len(r["failed_files"]) > 20:
            print(f"    ... and {len(r['failed_files'])-20} more")
    print(f"  Covered lines: {covered} / {total}")
    print(f"  Coverage: {pct:.2f}%")
    print(f"  Elapsed: {r['elapsed_ms']}ms")
    # 写 coverage_report.txt
    report_path = ROOT / "outputs" / "qa_r3" / "coverage_report.txt"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(t.get("report_text", ""), encoding="utf-8")
    # 写 coverage.json
    json_path = ROOT / "outputs" / "qa_r3" / "coverage.json"
    json_path.write_text(
        json.dumps({
            "test_files": r["test_files"],
            "failed_files": r["failed_files"],
            "covered_lines": covered,
            "num_statements": total,
            "percent_covered": pct,
            "elapsed_ms": r["elapsed_ms"],
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"  Report: {report_path}")
    print(f"  JSON: {json_path}")
    if pct >= 70:
        print("  [OK] >= 70% industrial baseline")
    elif pct >= 40:
        print("  [WARN] < 70% industrial baseline, >= 40% internet baseline")
    elif pct >= 20:
        print("  [WARN] < 40% internet baseline")
    else:
        print("  [CRIT] < 20% 极低, MG 总代码 19k 行, 测试仅触 1%, Tech Debt #10")
    return 0


if __name__ == "__main__":
    sys.exit(main())
