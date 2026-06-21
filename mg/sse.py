"""MG SSE Streaming (W5 D1).

Server-Sent Events (SSE) 流式端点 - 跟 OpenAI / Anthropic streaming API 兼容.

设计原则 (国际第一梯队):
    - GET endpoint (HTTP, 简单, 跨域友好)
    - text/event-stream 格式 (跟 Web 标准)
    - event: / data: / id: 字段 (跟标准 SSE)
    - 心跳 (15s 间隔, 防 proxy timeout)
    - 自动重连 (Last-Event-ID 支持)
    - 跟 Hooks / AEGIS 集成

Event 类型:
    - start: 任务开始
    - progress: 进度更新 (可带 percent / message)
    - data: 数据片段 (流式输出片段)
    - hook: hook 触发事件
    - log: 日志行
    - error: 错误
    - done: 任务完成 (带完整 result)

用法 (curl):
    curl -N http://localhost:7890/v1/stream/operators/shell/run?command=echo&args=hi

用法 (browser):
    const es = new EventSource('/v1/stream/operators/shell/run?command=echo&args=hi');
    es.addEventListener('data', (e) => console.log(e.data));
    es.addEventListener('done', (e) => { es.close(); });

用法 (Python SDK - 跟现有 MGClient 集成):
    from mg_sdk import MGClient
    for event in client.stream_operator('shell', command=['echo', 'hi']):
        print(event)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncIterator, Optional

try:
    from fastapi import Request
    from fastapi.responses import StreamingResponse
except ImportError:
    pass

from mg.utils.logger import get_logger

log = get_logger("mg.sse")


# ============================================================
# Event types
# ============================================================


@dataclass
class SSEEvent:
    """SSE 事件."""
    event: str  # event name
    data: Any
    id: str = ""
    retry: Optional[int] = None

    def encode(self) -> str:
        """编码成 SSE 格式."""
        lines: list[str] = []
        if self.id:
            lines.append(f"id: {self.id}")
        if self.event:
            lines.append(f"event: {self.event}")
        if self.retry is not None:
            lines.append(f"retry: {self.retry}")
        # data 必为 string 或可序列化
        if isinstance(self.data, str):
            data_str = self.data
        else:
            data_str = json.dumps(self.data, ensure_ascii=False, default=str)
        # 多行 data 需要每行加 "data: "
        for line in data_str.split("\n"):
            lines.append(f"data: {line}")
        lines.append("")  # 空行结束
        lines.append("")
        return "\n".join(lines)


@dataclass
class SSEConfig:
    """SSE 配置."""
    heartbeat_interval: float = 15.0
    max_duration_sec: float = 3600.0
    include_hooks: bool = True
    include_metrics: bool = True
    buffer_size: int = 1024


# ============================================================
# Event bus (in-process broadcast to all SSE subscribers)
# ============================================================


@dataclass
class SSEEventBus:
    """事件总线 (跨 SSE 客户端广播)."""

    subscribers: dict[str, asyncio.Queue[SSEEvent]] = field(default_factory=dict)
    history: list[SSEEvent] = field(default_factory=list)
    max_history: int = 100
    _lock: Optional[asyncio.Lock] = None

    def __post_init__(self) -> None:
        if self._lock is None:
            self._lock = asyncio.Lock()

    async def subscribe(
        self,
        client_id: str,
        from_event_id: Optional[str] = None,
    ) -> asyncio.Queue[SSEEvent]:
        """订阅事件."""
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            q: asyncio.Queue[SSEEvent] = asyncio.Queue(maxsize=1000)
            self.subscribers[client_id] = q
            # 重发历史 (from_event_id 之后)
            if from_event_id:
                idx = 0
                for i, ev in enumerate(self.history):
                    if ev.id == from_event_id:
                        idx = i + 1
                        break
                for ev in self.history[idx:]:
                    try:
                        q.put_nowait(ev)
                    except asyncio.QueueFull:
                        pass
            log.info(f"SSE subscribe: {client_id} (total={len(self.subscribers)})")
            return q

    def unsubscribe(self, client_id: str) -> None:
        self.subscribers.pop(client_id, None)
        log.info(f"SSE unsubscribe: {client_id}")

    def publish(self, event: SSEEvent) -> None:
        """发布事件 (同步, fire-and-forget)."""
        if not event.id:
            event.id = uuid.uuid4().hex[:12]
        # 保存到历史
        self.history.append(event)
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]
        # 推给所有订阅者
        for q in list(self.subscribers.values()):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                # 满了就 drop (避免阻塞)
                log.warning("SSE subscriber queue full, dropping event")


_bus = SSEEventBus()


def get_event_bus() -> SSEEventBus:
    return _bus


# ============================================================
# SSE Response builder
# ============================================================


async def sse_generator(
    request: "Request",
    subscribe_id: str,
    heartbeat: float = 15.0,
    max_duration: float = 3600.0,
) -> AsyncIterator[bytes]:
    """SSE 响应生成器 (FastAPI).

    用法:
        @app.get("/v1/stream/...")
        async def stream(request: Request):
            return StreamingResponse(
                sse_generator(request, subscribe_id),
                media_type="text/event-stream",
            )
    """
    from_event_id = request.headers.get("Last-Event-ID")
    bus = get_event_bus()
    q = await bus.subscribe(subscribe_id, from_event_id)
    start = time.time()
    last_heartbeat = start
    try:
        # 立即发一个 start 事件
        yield SSEEvent(
            event="start",
            data={"subscribed_at": datetime.now().isoformat(), "subscribe_id": subscribe_id},
        ).encode().encode("utf-8")
        while True:
            # 检查 client 是否断开
            if await request.is_disconnected():
                log.info(f"SSE client disconnected: {subscribe_id}")
                break
            # 检查超时
            if time.time() - start > max_duration:
                log.info(f"SSE max duration reached: {subscribe_id}")
                yield SSEEvent(
                    event="done",
                    data={"reason": "max_duration", "duration": time.time() - start},
                ).encode().encode("utf-8")
                break
            # 等待事件 (timeout 用于 heartbeat)
            try:
                event = await asyncio.wait_for(q.get(), timeout=heartbeat)
                yield event.encode().encode("utf-8")
                last_heartbeat = time.time()
                if event.event == "done":
                    break
            except asyncio.TimeoutError:
                # 发心跳
                yield SSEEvent(
                    event="heartbeat",
                    data={"ts": datetime.now().isoformat(), "elapsed": round(time.time() - start, 2)},
                ).encode().encode("utf-8")
                last_heartbeat = time.time()
    except asyncio.CancelledError:
        log.info(f"SSE cancelled: {subscribe_id}")
    finally:
        bus.unsubscribe(subscribe_id)


# ============================================================
# Operator streaming (W5 D1 主功能)
# ============================================================


async def stream_operator_execution(
    operator_name: str,
    args: dict[str, Any],
    config: Optional[SSEConfig] = None,
) -> AsyncIterator[SSEEvent]:
    """流式执行 operator (生成 SSEEvent)."""
    config = config or SSEConfig()
    start = time.time()
    # start event
    yield SSEEvent(
        event="start",
        data={"operator": operator_name, "args": args, "ts": datetime.now().isoformat()},
    )
    try:
        from mg.operators import register_all
        ops = register_all()
        if operator_name not in ops:
            yield SSEEvent(
                event="error",
                data={"error": f"Operator not found: {operator_name}", "code": "OPERATOR_NOT_FOUND"},
            )
            return
        op_cls = ops[operator_name]
        op = op_cls()
        # progress: 准备
        yield SSEEvent(event="progress", data={"phase": "starting", "percent": 10})
        # hook: PRE_TOOL
        try:
            from mg.hooks import emit, HookEvent
            hook_result = emit(HookEvent.PRE_TOOL, {"tool": operator_name, "args": args})
            if config.include_hooks:
                yield SSEEvent(
                    event="hook",
                    data={"phase": "pre", "cancelled": hook_result.cancelled, "reason": hook_result.reason},
                )
            if hook_result.cancelled:
                yield SSEEvent(
                    event="done",
                    data={"success": False, "error": f"cancelled by hook: {hook_result.reason}"},
                )
                return
        except Exception as e:
            log.warning(f"Hook error (non-fatal): {e}")
        # 执行
        yield SSEEvent(event="progress", data={"phase": "executing", "percent": 30})
        method = getattr(op, "execute", None)
        if method is None:
            yield SSEEvent(
                event="error",
                data={"error": f"Operator {operator_name} has no execute()", "code": "INVALID_OPERATOR"},
            )
            return
        # 调 execute (在 thread pool, 不阻塞 event loop)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, lambda: method(**args))
        yield SSEEvent(event="progress", data={"phase": "completed", "percent": 90})
        # data event
        if hasattr(result, "data") and result.data is not None:
            yield SSEEvent(event="data", data={"chunk": result.data})
        # hook: POST_TOOL
        if config.include_hooks:
            try:
                from mg.hooks import emit, HookEvent
                emit(HookEvent.POST_TOOL, {"tool": operator_name, "result": {
                    "success": result.success,
                    "duration_ms": result.duration_ms,
                }})
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        # done
        yield SSEEvent(
            event="done",
            data={
                "success": result.success,
                "error": result.error,
                "duration_ms": (time.time() - start) * 1000,
                "operator": operator_name,
            },
        )
    except Exception as e:
        log.error(f"Stream operator failed: {e}")
        yield SSEEvent(
            event="error",
            data={"error": f"{type(e).__name__}: {e}", "code": "EXECUTION_ERROR"},
        )


# ============================================================
# Daemon 集成
# ============================================================


def register_sse_endpoints(app: Any) -> None:
    """注册 SSE 端点到 FastAPI app."""
    try:
        from fastapi import Request, Query
        from fastapi.responses import StreamingResponse
    except ImportError:
        log.warning("FastAPI not installed, SSE endpoints not registered")
        return

    @app.get("/v1/stream/operators/{name}/run")
    async def stream_run_operator(
        name: str,
        request: Request,
        body: Optional[dict[str, Any]] = None,
    ) -> Any:
        """流式执行 operator (SSE)."""
        body = body or {}
        async def event_gen() -> "AsyncIterator[bytes]":
            async for ev in stream_operator_execution(name, body):
                yield ev.encode().encode("utf-8")
        return StreamingResponse(
            event_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",  # nginx: 不缓冲
                "Connection": "keep-alive",
            },
        )

    @app.get("/v1/stream/events")
    async def stream_events(
        request: Request,
        subscribe_id: Optional[str] = None,
    ) -> Any:
        """全局事件流 (所有 operator/workflow/hook)."""
        sid = subscribe_id or uuid.uuid4().hex[:8]
        return StreamingResponse(
            sse_generator(request, sid, heartbeat=15.0, max_duration=3600.0),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/v1/stream/health")
    async def stream_health() -> dict[str, Any]:
        """SSE 健康检查 (非流式)."""
        bus = get_event_bus()
        return {
            "status": "ok",
            "subscribers": len(bus.subscribers),
            "history_size": len(bus.history),
        }

    log.info("SSE endpoints registered")


# ============================================================
# Convenience
# ============================================================


def publish_event(event_name: str, data: Any) -> None:
    """发布事件 (供其他模块调, e.g. hook 触发时)."""
    get_event_bus().publish(SSEEvent(event=event_name, data=data))


__all__ = [
    "SSEEvent",
    "SSEConfig",
    "SSEEventBus",
    "sse_generator",
    "stream_operator_execution",
    "register_sse_endpoints",
    "publish_event",
    "get_event_bus",
]
