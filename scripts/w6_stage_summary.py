"""W6 阶段总结脚本 - 跑全部 W6 测试 + 输出 JSON 报告."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path


W6_TESTS = [
    ("D1 Telegram", "tests/test_im_telegram.py"),
    ("D2 Discord", "tests/test_im_discord.py"),
    ("D3 Slack", "tests/test_im_slack.py"),
    ("D4 Voice Wake", "tests/test_voice_wake.py"),
    ("D5 Mobile", "tests/test_mobile.py"),
]


def run_test(name: str, path: str) -> dict:
    """跑单个测试, 返回结果."""
    t0 = time.time()
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).parent.parent)
    env["NO_COLOR"] = "1"
    try:
        r = subprocess.run(
            [sys.executable, path],
            capture_output=True, text=True, timeout=60,
            encoding="utf-8", errors="replace",
            env=env, cwd=str(Path(__file__).parent.parent),
        )
        elapsed = int((time.time() - t0) * 1000)
        passed = r.stdout.count("PASS")
        failed = r.stdout.count("FAIL")
        total = passed + failed
        return {
            "name": name,
            "path": path,
            "passed": passed,
            "failed": failed,
            "total": total,
            "elapsed_ms": elapsed,
            "returncode": r.returncode,
            "all_passed": r.returncode == 0 and failed == 0,
        }
    except Exception as e:
        return {
            "name": name, "path": path,
            "passed": 0, "failed": 1, "total": 1, "elapsed_ms": 0,
            "returncode": -1, "all_passed": False, "error": str(e),
        }


def main() -> None:
    print("=" * 60)
    print("W6 阶段总结 - 国际 IM + Voice Wake + 移动端")
    print("=" * 60)
    results = []
    for name, path in W6_TESTS:
        print(f"\n>>> {name}: {path}")
        r = run_test(name, path)
        results.append(r)
        status = "OK" if r["all_passed"] else "FAIL"
        print(f"  {status}: {r['passed']}/{r['total']} passed, {r['elapsed_ms']}ms")
    total_passed = sum(r["passed"] for r in results)
    total_failed = sum(r["failed"] for r in results)
    total_tests = sum(r["total"] for r in results)
    total_ms = sum(r["elapsed_ms"] for r in results)
    print()
    print("=" * 60)
    print(f"W6 总计: {total_passed}/{total_tests} tests passed, {total_ms}ms")
    print("=" * 60)
    summary = {
        "week": "W6",
        "topic": "国际 IM (Telegram/Discord/Slack) + Voice Wake + 移动端",
        "results": results,
        "totals": {
            "passed": total_passed,
            "failed": total_failed,
            "total": total_tests,
            "elapsed_ms": total_ms,
            "all_passed": total_failed == 0,
        },
        "deliverables": {
            "modules": [
                "mg/im_telegram.py",
                "mg/im_discord.py",
                "mg/im_slack.py",
                "mg/voice_wake.py",
                "mg/mobile.py",
            ],
            "tests": [
                "tests/test_im_telegram.py",
                "tests/test_im_discord.py",
                "tests/test_im_slack.py",
                "tests/test_voice_wake.py",
                "tests/test_mobile.py",
            ],
        },
        "milestones": {
            "W1": "核心骨架 (LiteLLM + AEGIS + Tianji + WebSearch + Git)",
            "W2": "Cron / Undo / Hooks / PlanMode / Deploy / License",
            "W3": "Feedback / i18n / UX / Interactive / Metrics / Skills / MCP",
            "W4": "Python SDK + Daemon + Pairing + TypeScript SDK",
            "W5": "SSE + 视频工厂 + 飞书/钉钉/企微",
            "W6": "Telegram/Discord/Slack + Voice Wake + 移动端",
        },
    }
    out_path = Path("outputs/qa_r3/w6_stage_summary.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\nReport: {out_path}")
    if total_failed == 0:
        print("\n[OK] W6 全部测试通过")
    else:
        print(f"\n[FAIL] {total_failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
