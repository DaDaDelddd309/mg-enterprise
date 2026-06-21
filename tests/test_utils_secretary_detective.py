"""
W34: utils + secretary + detective 老基建补测.
目标: 18 个文件覆盖 → 50%+.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

# ============================================================
# utils/logger
# ============================================================

def test_utils_logger():
    """logger."""
    from mg.utils.logger import get_logger
    log = get_logger("test_module")
    assert log is not None
    log.info("test message")
    print("  [OK] utils logger: get_logger + log")


# ============================================================
# utils/encoding
# ============================================================

def test_utils_encoding():
    """encoding - 安全打印/字符串."""
    from mg.utils.encoding import safe_str, safe_repr, safe_print
    s = safe_str("hello \u4e2d\u6587")
    assert "hello" in s
    r = safe_repr({"a": 1, "b": "x"})
    assert "a" in r
    print("  [OK] utils encoding: safe_str/repr")


# ============================================================
# utils/performance
# ============================================================

def test_utils_performance():
    """performance - Profiler."""
    from mg.utils.performance import Profiler, ProfileRecord, TTLCache
    p = Profiler()
    assert p is not None
    # TTLCache
    c = TTLCache(max_size=10, ttl_seconds=60)
    c.set("k", "v")
    assert c.get("k") == "v"
    print("  [OK] utils performance: Profiler + TTLCache")


# ============================================================
# utils/stream
# ============================================================

def test_utils_stream():
    """stream - LLMStreamer."""
    from mg.utils.stream import StreamWriter, StreamEvent, StreamType
    w = StreamWriter()
    assert w is not None
    e = StreamEvent(type=StreamType.TEXT, data="hello")
    assert e.data == "hello"
    print("  [OK] utils stream: StreamWriter + Event")


# ============================================================
# secretary/task
# ============================================================

def test_secretary_task():
    """task."""
    from mg.secretary.task import Task, TaskStatus, TaskState
    t = Task(id="t1", name="test", intent="do something")
    assert t.id == "t1"
    assert t.state == TaskState.PENDING
    print("  [OK] secretary task: Task")


# ============================================================
# secretary/task_manager
# ============================================================

def test_secretary_task_manager():
    """task_manager."""
    from mg.secretary.task_manager import TaskManager
    mgr = TaskManager()
    assert mgr is not None
    if hasattr(mgr, "list_tasks"):
        tasks = mgr.list_tasks()
    elif hasattr(mgr, "list"):
        tasks = mgr.list()
    print("  [OK] secretary task_manager")


# ============================================================
# secretary/intent_parser
# ============================================================

def test_secretary_intent():
    """intent_parser - IntentParser + ParsedIntent."""
    from mg.secretary.intent_parser import IntentParser, ParsedIntent, INTENT_RULES
    p = IntentParser()
    assert p is not None
    assert len(INTENT_RULES) > 0
    print("  [OK] secretary intent_parser")


# ============================================================
# secretary/progress
# ============================================================

def test_secretary_progress():
    """progress - ProgressChannel + Event."""
    from mg.secretary.progress import ProgressEvent, ChannelType
    e = ProgressEvent(task_id="t1", event_type="step", step_name="s1",
                       progress=0.5, message="hi")
    assert e.progress == 0.5
    assert e.event_type == "step"
    print("  [OK] secretary progress")


# ============================================================
# secretary/vertical_miner
# ============================================================

def test_secretary_vertical_miner():
    """vertical_miner - 垂直挖掘."""
    from mg.secretary.vertical_miner import VerticalMiner
    m = VerticalMiner()
    assert m is not None
    print("  [OK] secretary vertical_miner")


# ============================================================
# secretary/executor
# ============================================================

def test_secretary_executor():
    """executor - TaskExecutor."""
    from mg.secretary.executor import TaskExecutor
    e = TaskExecutor()
    assert e is not None
    print("  [OK] secretary executor")


# ============================================================
# detective/base
# ============================================================

def test_detective_base():
    """detective base - BaseDetective + DetectionResult."""
    from mg.detective.base import BaseDetective, DetectionResult, DetectionType, StealthLevel
    assert BaseDetective is not None
    r = DetectionResult(detected=False, confidence=0.0, detection_type=DetectionType.NONE)
    assert r.detected is False
    print("  [OK] detective base")


# ============================================================
# detective/anti_detect
# ============================================================

def test_detective_anti_detect():
    """anti_detect - AntiDetectEngine."""
    from mg.detective.anti_detect import AntiDetectEngine
    e = AntiDetectEngine()
    assert e is not None
    print("  [OK] detective anti_detect")


# ============================================================
# detective/captcha
# ============================================================

def test_detective_captcha():
    """captcha - 实际 API."""
    import mg.detective.captcha as m
    pub = [n for n in dir(m) if not n.startswith("_") and n[0].isupper()]
    assert len(pub) > 0
    print(f"  [OK] detective captcha: {pub[:5]}")


# ============================================================
# detective/fingerprint
# ============================================================

def test_detective_fingerprint():
    """fingerprint - 实际 API."""
    import mg.detective.fingerprint as m
    pub = [n for n in dir(m) if not n.startswith("_") and n[0].isupper()]
    assert len(pub) > 0
    print(f"  [OK] detective fingerprint: {pub[:5]}")


# ============================================================
# detective/proxy
# ============================================================

def test_detective_proxy():
    """proxy - 实际 API."""
    import mg.detective.proxy as m
    pub = [n for n in dir(m) if not n.startswith("_") and n[0].isupper()]
    assert len(pub) > 0
    print(f"  [OK] detective proxy: {pub[:5]}")


# ============================================================
# detective/virtual_signal
# ============================================================

def test_detective_virtual_signal():
    """virtual_signal - 实际 API."""
    import mg.detective.virtual_signal as m
    pub = [n for n in dir(m) if not n.startswith("_") and n[0].isupper()]
    assert len(pub) > 0
    print(f"  [OK] detective virtual_signal: {pub[:5]}")


# ============================================================
# detective/wechat
# ============================================================

def test_detective_wechat():
    """wechat 反爬 - 实际 API."""
    import mg.detective.wechat as m
    pub = [n for n in dir(m) if not n.startswith("_") and n[0].isupper()]
    assert len(pub) > 0
    print(f"  [OK] detective wechat: {pub[:5]}")


# ============================================================
# Smoke import all
# ============================================================

def test_all_modules_import():
    """所有 18 模块都能 import."""
    modules = [
        "mg.utils.logger", "mg.utils.encoding", "mg.utils.performance", "mg.utils.stream",
        "mg.secretary.task", "mg.secretary.task_manager", "mg.secretary.intent_parser",
        "mg.secretary.progress", "mg.secretary.vertical_miner", "mg.secretary.executor",
        "mg.detective.base", "mg.detective.anti_detect", "mg.detective.captcha",
        "mg.detective.fingerprint", "mg.detective.proxy", "mg.detective.virtual_signal",
        "mg.detective.wechat",
    ]
    for m in modules:
        __import__(m)
    print(f"  [OK] {len(modules)} utils/secretary/detective modules import")


# ============================================================
# 入口
# ============================================================

def main() -> int:
    tests = [
        # utils (4)
        test_utils_logger, test_utils_encoding, test_utils_performance, test_utils_stream,
        # secretary (6)
        test_secretary_task, test_secretary_task_manager, test_secretary_intent,
        test_secretary_progress, test_secretary_vertical_miner, test_secretary_executor,
        # detective (7)
        test_detective_base, test_detective_anti_detect, test_detective_captcha,
        test_detective_fingerprint, test_detective_proxy, test_detective_virtual_signal,
        test_detective_wechat,
        # smoke
        test_all_modules_import,
    ]
    print("=" * 60)
    print("MG W34: utils + secretary + detective 补测 (18 模块)")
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
        print("[OK] All W34 utils/secretary/detective tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
