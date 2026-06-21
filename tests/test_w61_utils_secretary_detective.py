"""W61 utils+secretary+detective 真方法级."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

# utils
def test_utils_logger():
    from mg.utils.logger import get_logger
    log = get_logger("test_w61")
    assert log is not None
    log.info("W61 test")
    print("  [OK] utils.logger: get_logger + log")


def test_utils_encoding():
    from mg.utils.encoding import safe_str, safe_repr, safe_print, MGConsole
    s = safe_str("hello \u4e2d\u6587")
    assert "hello" in s
    r = safe_repr({"a": 1})
    assert "a" in r
    c = MGConsole()
    assert c is not None
    print("  [OK] utils.encoding: safe_str/repr + MGConsole")


def test_utils_performance_ttl():
    from mg.utils.performance import TTLCache
    c = TTLCache(max_size=10, ttl_seconds=60)
    c.set("k", "v")
    assert c.get("k") == "v"
    print("  [OK] utils.performance: TTLCache set/get")


def test_utils_performance_profiler():
    from mg.utils.performance import Profiler, profile_timer
    p = Profiler()
    assert p is not None
    print("  [OK] utils.performance: Profiler")


def test_utils_performance_pipeline():
    from mg.utils.performance import Pipeline
    p = Pipeline()
    assert p is not None
    print("  [OK] utils.performance: Pipeline")


def test_utils_performance_parallel_map():
    from mg.utils.performance import parallel_map
    result = parallel_map(lambda x: x * 2, [1, 2, 3])
    assert sorted(result) == [2, 4, 6]
    print("  [OK] utils.performance: parallel_map")


def test_utils_stream_writer():
    from mg.utils.stream import StreamWriter, StreamEvent, StreamType
    w = StreamWriter()
    assert w is not None
    e = StreamEvent(type=StreamType.TEXT, data="hello")
    assert e.data == "hello"
    print("  [OK] utils.stream: StreamWriter + Event")


def test_utils_stream_progress():
    from mg.utils.stream import LiveProgress, ProgressState
    p = LiveProgress(total=100)
    assert p is not None
    s = ProgressState(current=50, total=100)
    assert s.current == 50
    print("  [OK] utils.stream: LiveProgress + ProgressState")


# secretary
def test_secretary_task():
    from mg.secretary.task import Task, TaskState, TaskStep
    t = Task(id="t1", name="test", intent="do something")
    assert t.id == "t1"
    assert t.state == TaskState.PENDING
    print("  [OK] secretary.task: Task + TaskState")


def test_secretary_task_manager():
    from mg.secretary.task_manager import TaskManager
    m = TaskManager()
    assert m is not None
    print("  [OK] secretary.task_manager: TaskManager")


def test_secretary_executor():
    from mg.secretary.executor import TaskExecutor
    e = TaskExecutor()
    assert e is not None
    print("  [OK] secretary.executor: TaskExecutor")


def test_secretary_intent_parser():
    from mg.secretary.intent_parser import IntentParser, ParsedIntent
    p = IntentParser()
    assert p is not None
    print("  [OK] secretary.intent_parser: IntentParser")


def test_secretary_progress_event():
    from mg.secretary.progress import ProgressEvent, ChannelType
    e = ProgressEvent(task_id="t1", event_type="step", progress=0.5, message="hi")
    assert e.progress == 0.5
    print("  [OK] secretary.progress: ProgressEvent")


def test_secretary_vertical_miner():
    from mg.secretary.vertical_miner import VerticalMiner
    m = VerticalMiner()
    assert m is not None
    print("  [OK] secretary.vertical_miner: VerticalMiner")


# detective
def test_detective_base():
    from mg.detective.base import (
        BaseDetective, StealthProfile, StealthLevel, DetectionResult, DetectionType,
    )
    p = StealthProfile(level=StealthLevel.MEDIUM)
    assert p.level == StealthLevel.MEDIUM
    print("  [OK] detective.base: StealthProfile + Level")


def test_detective_fingerprint():
    from mg.detective.fingerprint import FingerprintManager, BrowserProfile
    m = FingerprintManager()
    assert m is not None
    p = BrowserProfile(
        name="chrome",
        user_agent="UA",
        viewport=(1920, 1080),
        timezone="Asia/Shanghai",
        locale="zh-CN",
        languages=["zh"],
        platform="Win32",
        webgl_vendor="v",
        webgl_renderer="r",
    )
    assert p.name == "chrome"
    print("  [OK] detective.fingerprint: Manager + Profile")


def test_detective_virtual_signal():
    from mg.detective.virtual_signal import VirtualSignalSimulator, MousePoint
    s = VirtualSignalSimulator()
    assert s is not None
    p = MousePoint(x=100, y=200, t=0.0)
    assert p.x == 100
    print("  [OK] detective.virtual_signal: Simulator + MousePoint")


def test_detective_captcha():
    from mg.detective.captcha import CaptchaSolver, CaptchaResult
    s = CaptchaSolver()
    assert s is not None
    r = CaptchaResult(captcha_type="image", solution="ABCD", confidence=0.95, extra={})
    assert r.solution == "ABCD"
    print("  [OK] detective.captcha: Solver + Result")


def test_detective_proxy():
    from mg.detective.proxy import ProxyPool, ProxyInfo
    p = ProxyPool()
    assert p is not None
    pi = ProxyInfo(host="1.1.1.1", port=8080)
    assert pi.host == "1.1.1.1"
    print("  [OK] detective.proxy: Pool + Info")


def test_detective_anti_detect():
    from mg.detective.anti_detect import AntiDetectEngine
    e = AntiDetectEngine()
    assert e is not None
    print("  [OK] detective.anti_detect: Engine")


def test_detective_wechat():
    from mg.detective.wechat import WechatStealth
    w = WechatStealth()
    assert w is not None
    print("  [OK] detective.wechat: WechatStealth")


def main() -> int:
    tests = [
        # utils (8)
        test_utils_logger, test_utils_encoding,
        test_utils_performance_ttl, test_utils_performance_profiler,
        test_utils_performance_pipeline, test_utils_performance_parallel_map,
        test_utils_stream_writer, test_utils_stream_progress,
        # secretary (6)
        test_secretary_task, test_secretary_task_manager, test_secretary_executor,
        test_secretary_intent_parser, test_secretary_progress_event,
        test_secretary_vertical_miner,
        # detective (7)
        test_detective_base, test_detective_fingerprint,
        test_detective_virtual_signal, test_detective_captcha,
        test_detective_proxy, test_detective_anti_detect, test_detective_wechat,
    ]
    print("=" * 60)
    print("MG W61 utils+secretary+detective (21 测试)")
    print("=" * 60)
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W61 utils+secretary+detective tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
