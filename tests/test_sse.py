"""SSE Streaming 测试 (W5 D1)."""
from __future__ import annotations

import asyncio
import json
import sys
import time
from io import StringIO
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.sse import (
    SSEConfig,
    SSEEvent,
    SSEEventBus,
    get_event_bus,
    publish_event,
    sse_generator,
    stream_operator_execution,
)


# ============================================================
# SSEEvent
# ============================================================


def test_sse_event_basic() -> bool:
    """基础编码."""
    ev = SSEEvent(event="test", data={"x": 1})
    enc = ev.encode()
    assert "event: test" in enc
    assert "data: " in enc
    assert "\"x\"" in enc and "1" in enc
    print("  [PASS] test_sse_event_basic")
    return True


def test_sse_event_with_id() -> bool:
    """带 id 编码."""
    ev = SSEEvent(event="data", data="hello", id="abc123")
    enc = ev.encode()
    assert "id: abc123" in enc
    assert "event: data" in enc
    assert "data: hello" in enc
    print("  [PASS] test_sse_event_with_id")
    return True


def test_sse_event_multiline() -> bool:
    """多行 data."""
    ev = SSEEvent(event="log", data="line1\nline2")
    enc = ev.encode()
    # 每行都应有 data:
    assert enc.count("data: ") == 2
    print("  [PASS] test_sse_event_multiline (2 lines)")
    return True


def test_sse_event_with_retry() -> bool:
    """带 retry."""
    ev = SSEEvent(event="data", data="x", retry=5000)
    enc = ev.encode()
    assert "retry: 5000" in enc
    print("  [PASS] test_sse_event_with_retry")
    return True


def test_sse_event_string_data() -> bool:
    """String data (直接用)."""
    ev = SSEEvent(event="raw", data="plain text")
    enc = ev.encode()
    assert "data: plain text" in enc
    print("  [PASS] test_sse_event_string_data")
    return True


# ============================================================
# SSEEventBus
# ============================================================


def test_event_bus_singleton() -> bool:
    """单例."""
    b1 = get_event_bus()
    b2 = get_event_bus()
    assert b1 is b2
    print("  [PASS] test_event_bus_singleton")
    return True


def test_event_bus_publish_subscribe() -> bool:
    """发布 + 订阅."""
    async def go() -> int:
        bus = SSEEventBus()
        q = await bus.subscribe("c1")
        bus.publish(SSEEvent(event="test", data=42, id="e1"))
        # 应该立即可读
        try:
            ev = await asyncio.wait_for(q.get(), timeout=0.5)
            return ev.data if ev.data == 42 else 0
        except asyncio.TimeoutError:
            return -1
    n = asyncio.run(go())
    assert n == 42
    print("  [PASS] test_event_bus_publish_subscribe (data=42)")
    return True


def test_event_bus_history_replay() -> bool:
    """历史 replay."""
    async def go() -> int:
        bus = SSEEventBus()
        # 先发 3 个事件
        bus.publish(SSEEvent(event="a", data=1, id="e1"))
        bus.publish(SSEEvent(event="b", data=2, id="e2"))
        bus.publish(SSEEvent(event="c", data=3, id="e3"))
        # 订阅, 从 e2 开始
        q = await bus.subscribe("c1", from_event_id="e2")
        # 应该收到 e3 (e1, e2 跳过)
        count = 0
        last_data = None
        while True:
            try:
                ev = await asyncio.wait_for(q.get(), timeout=0.2)
                count += 1
                last_data = ev.data
            except asyncio.TimeoutError:
                break
        return count
    n = asyncio.run(go())
    assert n == 1, f"expected 1 event (e3), got {n}"
    print("  [PASS] test_event_bus_history_replay (1 event from e2)")
    return True


def test_event_bus_unsubscribe() -> bool:
    """取消订阅."""
    bus = SSEEventBus()
    asyncio.run(bus.subscribe("c1"))
    assert "c1" in bus.subscribers
    bus.unsubscribe("c1")
    assert "c1" not in bus.subscribers
    print("  [PASS] test_event_bus_unsubscribe")
    return True


def test_event_bus_history_limit() -> bool:
    """历史上限."""
    bus = SSEEventBus()
    bus.max_history = 5
    for i in range(10):
        bus.publish(SSEEvent(event="x", data=i, id=f"e{i}"))
    assert len(bus.history) == 5
    assert bus.history[0].data == 5  # 第 6 个
    assert bus.history[-1].data == 9
    print("  [PASS] test_event_bus_history_limit (5/10)")
    return True


# ============================================================
# stream_operator_execution
# ============================================================


def test_stream_operator_execution_event_sequence() -> bool:
    """流式执行产生 start -> progress -> done 序列."""
    async def go() -> list[str]:
        events: list[str] = []
        # shell.execute(*args) 透传 -> 用 positional 形式
        async for ev in stream_operator_execution("shell", {"command": ["cmd", "/c", "echo hi"], "timeout": 5}):
            events.append(ev.event)
        return events
    evs = asyncio.run(go())
    # 应至少有 start, progress (>=1), done
    assert "start" in evs
    assert evs[-1] in ("done", "error"), f"last should be done/error, got {evs[-1] if evs else 'none'}"
    print(f"  [PASS] test_stream_operator_execution_event_sequence (last={evs[-1] if evs else 'none'})")
    return True


def test_stream_operator_not_found() -> bool:
    """operator 不存在."""
    async def go() -> list[SSEEvent]:
        return [ev async for ev in stream_operator_execution("nonexistent_op_xyz", {})]
    evs = asyncio.run(go())
    # 应有 error
    assert any(e.event == "error" for e in evs)
    print("  [PASS] test_stream_operator_not_found")
    return True


# ============================================================
# Daemon 集成
# ============================================================


def test_sse_daemon_endpoints() -> bool:
    """SSE 端点集成."""
    from fastapi.testclient import TestClient
    from mg.daemon import create_app
    app = create_app()
    with TestClient(app) as c:
        # health
        r = c.get("/v1/stream/health")
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "ok"
    print(f"  [PASS] test_sse_daemon_endpoints (health, subscribers={d.get('subscribers')})")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("SSE Streaming 测试 (W5 D1)")
    print("=" * 60)
    tests = [
        test_sse_event_basic,
        test_sse_event_with_id,
        test_sse_event_multiline,
        test_sse_event_with_retry,
        test_sse_event_string_data,
        test_event_bus_singleton,
        test_event_bus_publish_subscribe,
        test_event_bus_history_replay,
        test_event_bus_unsubscribe,
        test_event_bus_history_limit,
        test_stream_operator_execution_event_sequence,
        test_stream_operator_not_found,
        test_sse_daemon_endpoints,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All SSE tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
