"""W8 阶段总结 - 真实能力下沉 (Wake Word + Whisper + WebRTC)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path


W8_TESTS = [
    ("D1 Wake Word", "tests/test_wake_train.py"),
    ("D2 Whisper Local", "tests/test_whisper_local.py"),
    ("D3-D4 WebRTC", "tests/test_webrtc.py"),
]


def run_test(name: str, path: str) -> dict:
    t0 = time.time()
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).parent.parent)
    env["NO_COLOR"] = "1"
    try:
        r = subprocess.run(
            [sys.executable, path],
            capture_output=True, text=True, timeout=120,
            encoding="utf-8", errors="replace",
            env=env, cwd=str(Path(__file__).parent.parent),
        )
        elapsed = int((time.time() - t0) * 1000)
        passed = r.stdout.count("PASS")
        failed = r.stdout.count("FAIL")
        return {
            "name": name, "path": path,
            "passed": passed, "failed": failed, "total": passed + failed,
            "elapsed_ms": elapsed, "returncode": r.returncode,
            "all_passed": r.returncode == 0 and failed == 0,
        }
    except subprocess.TimeoutExpired:
        return {"name": name, "path": path, "passed": 0, "failed": 1, "total": 1,
                "elapsed_ms": 120_000, "returncode": -1, "all_passed": False, "error": "TIMEOUT"}
    except Exception as e:
        return {"name": name, "path": path, "passed": 0, "failed": 1, "total": 1,
                "elapsed_ms": 0, "returncode": -1, "all_passed": False, "error": str(e)}


def main() -> None:
    print("=" * 60)
    print("W8 阶段总结 - Wake Word + Whisper + WebRTC")
    print("=" * 60)
    results = []
    for name, path in W8_TESTS:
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
    print(f"W8 总计: {total_passed}/{total_tests} tests passed, {total_ms}ms")
    print("=" * 60)
    summary = {
        "week": "W8",
        "topic": "真实能力下沉 - Wake Word 训练 + Whisper 本地 + WebRTC P2P",
        "results": results,
        "totals": {
            "passed": total_passed, "failed": total_failed,
            "total": total_tests, "elapsed_ms": total_ms,
            "all_passed": total_failed == 0,
        },
        "deliverables": {
            "modules": [
                "mg/wake_train.py (W8 D1) - 训练器 + DTW + Porcupine fallback",
                "mg/whisper_local.py (W8 D2) - faster/openai/cpp + 批量转写",
                "mg/webrtc.py (W8 D3-D4) - 信令 + PeerConnection + JitterBuffer + ICE/TURN",
            ],
            "tests": [
                "tests/test_wake_train.py (18)",
                "tests/test_whisper_local.py (16)",
                "tests/test_webrtc.py (26)",
            ],
        },
        "milestones": {
            "W1": "LiteLLM + AEGIS + Tianji + WebSearch + Git",
            "W2": "Cron + Undo + Hooks + PlanMode + Deploy + License",
            "W3": "Feedback + MCP + Skill + i18n + UX + Interactive + Metrics",
            "W4": "Python SDK + Daemon + Pairing + TypeScript SDK",
            "W5": "SSE + 视频工厂 + 飞书/钉钉/企微",
            "W6": "Telegram/Discord/Slack + Voice Wake + 移动端框架",
            "W7": "React Native 完整 App (iOS + Android)",
            "W8": "Wake Word 训练 + Whisper large-v3 + WebRTC P2P",
        },
    }
    out_path = Path("outputs/qa_r3/w8_stage_summary.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\nReport: {out_path}")
    if total_failed == 0:
        print("\n[OK] W8 全部测试通过")
    else:
        print(f"\n[FAIL] {total_failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
