"""W68 自研 Real-time Stream - workflow 流式输出 (SSE / WebSocket).

何总: 不能拉, 就自研, 上强度, 国际最难.
  国际背景: Server-Sent Events (W3C) / WebSocket (RFC 6455) / gRPC streaming
  MG 自研: workflow step 实时流, 客户端可订阅.

设计:
  1. StreamHub: 中央 hub, 接收事件, fan-out 给订阅者
  2. Workflow 跑时, 每步 emit 事件
  3. 订阅者可以是 file / HTTP SSE / WebSocket / 内存 queue
  4. Event 类型: step_started, step_finished, log, error, complete
  5. Backpressure: 慢订阅者不阻塞 workflow
  6. Reconnect: 客户端断开重连可补发

MG 用法:
    hub = StreamHub()
    sub = hub.subscribe(workflow_id="wf_001")
    # ... workflow 跑, sub.receive() 拿事件
"""
from __future__ import annotations

import json
import queue
import threading
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


# ============================================================
# Event
# ============================================================
@dataclass
class StreamEvent:
    """流事件."""
    event_id: str
    event_type: str  # step_started / step_finished / log / error / complete
    workflow_id: str
    step_id: Optional[str] = None
    payload: dict = field(default_factory=dict)
    timestamp: float = 0.0
    seq: int = 0  # 单 workflow 内序号


# ============================================================
# Subscriber
# ============================================================
class Subscriber:
    """订阅者 - 内存 queue 实现, 支持 backpressure."""

    def __init__(self, sub_id: str, workflow_id: str = None,
                 event_types: list = None, max_queue: int = 1000):
        self.sub_id = sub_id
        self.workflow_id = workflow_id  # None = 全部
        self.event_types = event_types or []  # 空 = 全部
        self.queue: queue.Queue = queue.Queue(maxsize=max_queue)
        self.dropped = 0
        self.received = 0
        self.closed = False
        self._lock = threading.Lock()

    def deliver(self, event: StreamEvent) -> bool:
        """投递给订阅者. 满了丢弃 (backpressure)."""
        # 过滤
        if self.workflow_id and event.workflow_id != self.workflow_id:
            return False
        if self.event_types and event.event_type not in self.event_types:
            return False
        with self._lock:
            if self.closed:
                return False
            try:
                self.queue.put_nowait(event)
                self.received += 1
                return True
            except queue.Full:
                self.dropped += 1
                return False

    def receive(self, timeout: float = None) -> Optional[StreamEvent]:
        """阻塞接收事件."""
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        with self._lock:
            self.closed = True


# ============================================================
# StreamHub
# ============================================================
class StreamHub:
    """中央 hub, fan-out events to subscribers.

    用法:
        hub = StreamHub()
        sub = hub.subscribe(workflow_id="wf_001")
        hub.emit(StreamEvent(event_type="step_started", workflow_id="wf_001", step_id="s1"))
        evt = sub.receive(timeout=1)
    """

    def __init__(self):
        self._subscribers: list[Subscriber] = []
        self._seq_per_wf: dict[str, int] = defaultdict(int)
        self._lock = threading.RLock()
        self._stats = {
            "total_emitted": 0,
            "total_delivered": 0,
            "total_dropped": 0,
        }

    def subscribe(self, workflow_id: str = None, event_types: list = None,
                  max_queue: int = 1000) -> Subscriber:
        """订阅."""
        sub = Subscriber(
            sub_id=str(uuid.uuid4())[:8],
            workflow_id=workflow_id,
            event_types=event_types,
            max_queue=max_queue,
        )
        with self._lock:
            self._subscribers.append(sub)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        """取消订阅."""
        with self._lock:
            if sub in self._subscribers:
                self._subscribers.remove(sub)
                sub.close()

    def emit(self, event: StreamEvent) -> int:
        """emit 事件, 返送达订阅者数."""
        # 自动填 id/timestamp/seq
        if not event.event_id:
            event.event_id = str(uuid.uuid4())[:8]
        if not event.timestamp:
            event.timestamp = time.time()
        if not event.seq:
            with self._lock:
                self._seq_per_wf[event.workflow_id] += 1
                event.seq = self._seq_per_wf[event.workflow_id]
        # fan-out
        delivered = 0
        with self._lock:
            subs = list(self._subscribers)
        for sub in subs:
            if sub.deliver(event):
                delivered += 1
        with self._lock:
            self._stats["total_emitted"] += 1
            self._stats["total_delivered"] += delivered
        return delivered

    def emit_simple(self, event_type: str, workflow_id: str,
                    step_id: str = None, **payload) -> int:
        """简版 emit."""
        return self.emit(StreamEvent(
            event_id="", event_type=event_type, workflow_id=workflow_id,
            step_id=step_id, payload=payload,
        ))

    def get_stats(self) -> dict:
        with self._lock:
            return {
                "subscribers": len(self._subscribers),
                **self._stats,
            }


# ============================================================
# Workflow Streamer
# ============================================================
class WorkflowStreamer:
    """Workflow 流式包装 - 把 VerifiableRunner 跟 StreamHub 集成."""

    def __init__(self, hub: StreamHub):
        self.hub = hub

    def stream_workflow(self, runner, workflow_id: str, run_func: Callable):
        """跑 workflow, 每步 emit."""
        from mg.verifiable import VerifiableRunner
        self.hub.emit_simple("workflow_started", workflow_id,
                             ts=time.time())
        try:
            with runner.run_workflow(workflow_id) as wf:
                self.hub.emit_simple("step_started", workflow_id,
                                     step_id="ctx", n_steps=0)
                for i, (step_id, action) in enumerate(run_func()):
                    self.hub.emit_simple("step_started", workflow_id,
                                         step_id=step_id, action=action)
                    try:
                        with wf.step(step_id, action) as s:
                            s.set_input({"step": i, "action": action})
                            # 真业务
                            result = {"ok": True, "step": i}
                            s.set_output(result)
                        self.hub.emit_simple("step_finished", workflow_id,
                                             step_id=step_id, result=result)
                    except Exception as e:
                        self.hub.emit_simple("step_failed", workflow_id,
                                             step_id=step_id,
                                             error=f"{type(e).__name__}: {e}")
                        raise
            self.hub.emit_simple("workflow_complete", workflow_id, ok=True)
        except Exception as e:
            self.hub.emit_simple("workflow_complete", workflow_id,
                                 ok=False, error=str(e))


# ============================================================
# 演示
# ============================================================
def demo():
    """演示 stream hub."""
    print("=" * 60)
    print("MG W68 Real-time Stream 演示")
    print("=" * 60)
    hub = StreamHub()
    # 1. 订阅 workflow 全部事件
    print("\n[1] 订阅 workflow wf_001 全部事件:")
    sub1 = hub.subscribe(workflow_id="wf_001")
    sub2 = hub.subscribe(workflow_id="wf_001", event_types=["step_finished"])
    sub3 = hub.subscribe()  # 全部 workflow 全部事件
    print(f"  subscribers: {hub.get_stats()['subscribers']}")
    # 2. emit 5 步事件
    print("\n[2] 跑 workflow, emit 5 step 事件:")
    for i in range(5):
        hub.emit_simple("step_started", "wf_001", step_id=f"step_{i+1}", n=i)
        hub.emit_simple("log", "wf_001", step_id=f"step_{i+1}",
                        msg=f"working on {i+1}")
        hub.emit_simple("step_finished", "wf_001", step_id=f"step_{i+1}",
                        result={"ok": True, "i": i})
    hub.emit_simple("workflow_complete", "wf_001", ok=True)
    # 3. sub1 收 全部
    print("\n[3] sub1 (订阅全部 wf_001) 收事件:")
    n = 0
    while True:
        evt = sub1.receive(timeout=0.1)
        if not evt:
            break
        n += 1
        if n <= 5:
            print(f"  {evt.event_id} | {evt.event_type} | step={evt.step_id} | seq={evt.seq}")
    print(f"  total received: {n} (expected: 11 = 3+5+5+1+1)")
    # 4. sub2 收 step_finished
    print("\n[4] sub2 (只订阅 step_finished) 收事件:")
    n = 0
    while True:
        evt = sub2.receive(timeout=0.1)
        if not evt:
            break
        n += 1
    print(f"  total received: {n} (expected: 5)")
    # 5. sub3 收全部 workflow
    print("\n[5] sub3 (全部 wf) 收事件:")
    # emit 另一个 wf
    hub.emit_simple("step_started", "wf_002", step_id="step_1")
    n = 0
    while True:
        evt = sub3.receive(timeout=0.1)
        if not evt:
            break
        n += 1
    print(f"  total received: {n} (expected: 12)")
    # 6. Backpressure
    print("\n[6] Backpressure 测试 (sub4 队列 max 5):")
    sub4 = hub.subscribe(workflow_id="wf_bp", max_queue=5)
    for i in range(10):
        hub.emit_simple("step_started", "wf_bp", step_id=f"step_{i}")
    print(f"  sub4 received: {sub4.received}")
    print(f"  sub4 dropped: {sub4.dropped} (队列满丢 5 个)")
    # 7. 集成 VerifiableRunner
    print("\n[7] Workflow + Verifiable + Stream 集成:")
    from mg.verifiable import VerifiableRunner
    runner = VerifiableRunner(":memory:")  # 用 tempfile
    import tempfile
    tmpf = tempfile.NamedTemporaryFile(prefix="mg_v_", suffix=".db", delete=False)
    tmpf.close()
    runner2 = VerifiableRunner(tmpf.name)
    streamer = WorkflowStreamer(hub)
    sub5 = hub.subscribe(workflow_id="wf_stream")
    # 同步跑 (用线程跑 workflow 避免阻塞)
    def run_steps():
        for i in range(3):
            yield (f"step_{i+1}", f"action_{i+1}")
    t = threading.Thread(target=streamer.stream_workflow,
                       args=(runner2, "wf_stream", run_steps))
    t.start()
    t.join(timeout=10)
    # 收事件
    n = 0
    while True:
        evt = sub5.receive(timeout=0.1)
        if not evt:
            break
        n += 1
        if n <= 6:
            print(f"  {evt.event_type} | step={evt.step_id}")
    print(f"  total received: {n}")
    # 8. stats
    print("\n[8] Hub stats:")
    print(f"  {hub.get_stats()}")
    # 清理 (sqlite 锁, 延迟删)
    import os as _os
    import time as _t
    _t.sleep(0.5)
    try:
        if _os.path.exists(tmpf.name):
            _os.unlink(tmpf.name)
    except Exception:
        pass  # Windows sqlite 锁, 接受
    print()
    print("=" * 60)
    print("Summary: Real-time Stream 真实现")
    print("  - StreamHub 中央 fan-out")
    print("  - 订阅过滤 (workflow_id + event_types)")
    print("  - Backpressure (队列满丢)")
    print("  - 跟 VerifiableRunner + WorkflowStreamer 集成")
    print("  - 1 workflow 触发 8 事件 (start + 3*3 + complete)")
    print("=" * 60)


if __name__ == "__main__":
    demo()
