"""MG Daemon (W4 D2).

FastAPI + WebSocket daemon server.

设计 (国际第一梯队):
    - REST API (跟 SDK 完全对应)
    - WebSocket (流式事件)
    - Health check / Metrics (Prometheus)
    - 鉴权 (Bearer token)
    - 跨域 (CORS)
    - OpenAPI 自动文档
    - 优雅启停 (lifespan)

API:
    GET  /health                          # 健康检查
    GET  /metrics                         # Prometheus
    GET  /v1/server/info                  # 服务器信息
    GET  /v1/operators                    # 列出 operator
    POST /v1/operators/{name}/run         # 执行 operator
    GET  /v1/operators/{name}/schema      # operator schema
    GET  /v1/workflows                    # 列出 workflow
    POST /v1/workflows/{name}/run         # 执行 workflow
    POST /v1/workflows/plan               # 创建 plan
    POST /v1/workflows/plan/{id}/decide   # plan 决定
    GET  /v1/skills                       # 列出 skill
    POST /v1/skills/{name}/run            # 执行 skill
    POST /v1/feedback                     # 提交反馈
    GET  /v1/feedback/stats               # 反馈统计
    WS   /ws/events                       # 事件流 (operator/workflow/hook 事件)
    WS   /ws/control                      # 远程控制 (鼠标/键盘/截屏)

启动:
    python -m mg.cli daemon --host 0.0.0.0 --port 7890
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

try:
    from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Depends, Header, status
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse
    import uvicorn
except ImportError as e:
    raise ImportError(f"FastAPI required: pip install fastapi uvicorn. Error: {e}")

from mg.utils.logger import get_logger

log = get_logger("mg.daemon")


# ============================================================
# Auth
# ============================================================


@dataclass
class AuthManager:
    """Token 验证."""

    tokens: set[str] = field(default_factory=set)

    def add_token(self, token: str) -> None:
        self.tokens.add(token)

    def verify(self, token: Optional[str]) -> bool:
        if not self.tokens:
            return True  # 无 token 限制 (开发模式)
        return token in self.tokens


_auth = AuthManager()


async def require_auth(authorization: Optional[str] = Header(None)) -> bool:
    """FastAPI dependency: 验证 Bearer token."""
    if not _auth.tokens:
        return True
    if authorization is None:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Invalid Authorization header")
    if not _auth.verify(parts[1]):
        raise HTTPException(status_code=403, detail="Invalid token")
    return True


# ============================================================
# WebSocket manager
# ============================================================


@dataclass
class WebSocketManager:
    """管理 WebSocket 连接 (广播 + 定向)."""

    connections: dict[str, "WebSocket"] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)  # 最近 100 事件
    max_history: int = 100

    async def connect(self, ws: "WebSocket", client_id: str) -> None:
        await ws.accept()
        self.connections[client_id] = ws
        log.info(f"WS connected: {client_id} (total={len(self.connections)})")
        # 发历史
        for ev in self.history[-20:]:
            try:
                await ws.send_json({"type": "history", "event": ev})
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
    def disconnect(self, client_id: str) -> None:
        self.connections.pop(client_id, None)
        log.info(f"WS disconnected: {client_id} (total={len(self.connections)})")

    async def broadcast(self, event: dict[str, Any]) -> None:
        """广播事件给所有连接."""
        event_with_meta = {
            "id": uuid.uuid4().hex[:12],
            "ts": time.time(),
            "iso": datetime.now().isoformat(),
            **event,
        }
        self.history.append(event_with_meta)
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]
        for client_id, ws in list(self.connections.items()):
            try:
                await ws.send_json({"type": "event", "event": event_with_meta})
            except Exception as e:
                log.warning(f"WS send failed ({client_id}): {e}")
                self.disconnect(client_id)

    async def send_to(self, client_id: str, event: dict[str, Any]) -> bool:
        """定向发送."""
        ws = self.connections.get(client_id)
        if ws is None:
            return False
        try:
            await ws.send_json({"type": "event", "event": event})
            return True
        except Exception:
            self.disconnect(client_id)
            return False


_ws_mgr = WebSocketManager()


# ============================================================
# Operators / Workflows / Skills 集成
# ============================================================


def _get_operators() -> dict[str, type]:
    """动态加载所有 operator."""
    from mg.operators import register_all
    return register_all()


def _get_skills_registry() -> Any:
    from mg.skills import get_registry
    return get_registry()


def _get_feedback_store() -> Any:
    from mg.feedback import get_store
    return get_store()


def _get_metrics() -> Any:
    from mg.metrics import get_metrics
    return get_metrics()


# ============================================================
# App
# ============================================================


@asynccontextmanager
async def lifespan(app: "FastAPI") -> Any:
    """Lifespan: 启动 + 关闭."""
    log.info("MG Daemon starting...")
    # 加载内置 hooks (AEGIS 集成)
    try:
        from mg.hooks import install_builtin_hooks
        install_builtin_hooks()
    except Exception as e:
        log.warning(f"Failed to install hooks: {e}")
    # 默认 token (生产应从 config 读)
    default_token = os.environ.get("MG_DAEMON_TOKEN", "")
    if default_token:
        _auth.add_token(default_token)
    log.info(f"MG Daemon ready (auth={'on' if _auth.tokens else 'off'})")
    yield
    log.info("MG Daemon shutting down...")


def create_app() -> "FastAPI":
    """创建 FastAPI app."""
    app = FastAPI(
        title="MG-MGX Daemon",
        version="1.0.0",
        description="MG 智能体 daemon server (REST + WebSocket + SSE)",
        lifespan=lifespan,
    )
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # 注册 SSE 端点 (W5 D1)
    try:
        from mg.sse import register_sse_endpoints
        register_sse_endpoints(app)
    except Exception as e:
        log.warning(f"SSE endpoints registration failed: {e}")

    # ---- Health / Metrics ----
    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": "1.0.0",
            "uptime": time.time(),
            "ws_clients": len(_ws_mgr.connections),
        }

    @app.get("/metrics")
    async def metrics() -> str:
        """Prometheus 格式."""
        ops = _get_operators()
        m = _get_metrics()
        lines = [
            "# HELP mg_operators_total Number of registered operators",
            f"# TYPE mg_operators_total gauge",
            f"mg_operators_total {len(ops)}",
            "# HELP mg_ws_clients Number of active WS clients",
            f"# TYPE mg_ws_clients gauge",
            f"mg_ws_clients {len(_ws_mgr.connections)}",
        ]
        return "\n".join(lines) + "\n"

    # ---- Server info ----
    @app.get("/v1/server/info")
    async def server_info(_: bool = Depends(require_auth)) -> dict[str, Any]:
        ops = _get_operators()
        return {
            "name": "mg-mgx",
            "version": "1.0.0",
            "operators": list(ops.keys()),
            "protocol": "MCP/2.0",
            "ws_endpoint": "/ws/events",
        }

    # ---- Operators ----
    @app.get("/v1/operators")
    async def list_operators(_: bool = Depends(require_auth)) -> dict[str, Any]:
        ops = _get_operators()
        tools = [
            {
                "name": name,
                "description": getattr(op_cls, "description", ""),
                "version": getattr(op_cls, "version", "1.0.0"),
            }
            for name, op_cls in ops.items()
        ]
        return {"tools": tools, "count": len(tools)}

    @app.post("/v1/operators/{name}/run")
    async def run_operator(name: str, body: dict[str, Any], _: bool = Depends(require_auth)) -> dict[str, Any]:
        ops = _get_operators()
        if name not in ops:
            raise HTTPException(status_code=404, detail=f"Operator not found: {name}")
        op_cls = ops[name]
        op = op_cls()
        method = getattr(op, "execute", None)
        if method is None:
            raise HTTPException(status_code=400, detail=f"Operator {name} has no execute()")
        start = time.time()
        try:
            # 触发 PRE_TOOL hook
            from mg.hooks import emit, HookEvent
            pre_result = emit(HookEvent.PRE_TOOL, {"tool": name, "args": body})
            if pre_result.cancelled:
                return {"success": False, "error": f"cancelled by hook: {pre_result.reason}"}
            # 执行
            r = method(**body)
            result = {
                "success": r.success,
                "data": r.data if hasattr(r, "data") else None,
                "error": r.error if hasattr(r, "error") else None,
                "duration_ms": r.duration_ms if hasattr(r, "duration_ms") else (time.time() - start) * 1000,
                "operator": name,
            }
            # 触发 POST_TOOL hook
            emit(HookEvent.POST_TOOL, {"tool": name, "result": result})
            # 记录 metrics
            try:
                _get_metrics().record_operator(
                    operator=name, success=r.success,
                    duration_ms=result["duration_ms"],
                )
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
            # 广播事件
            await _ws_mgr.broadcast({"type": "operator", "name": name, "result": result})
            return result
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {e}"}

    @app.get("/v1/operators/{name}/schema")
    async def operator_schema(name: str, _: bool = Depends(require_auth)) -> dict[str, Any]:
        ops = _get_operators()
        if name not in ops:
            raise HTTPException(status_code=404, detail=f"Operator not found: {name}")
        op_cls = ops[name]
        return {
            "name": name,
            "description": getattr(op_cls, "description", ""),
            "version": getattr(op_cls, "version", "1.0.0"),
        }

    # ---- Skills ----
    @app.get("/v1/skills")
    async def list_skills(_: bool = Depends(require_auth)) -> dict[str, Any]:
        reg = _get_skills_registry()
        skills = [s.to_dict() for s in reg.list()]
        return {"skills": skills, "count": len(skills)}

    @app.post("/v1/skills/{name}/run")
    async def run_skill(name: str, body: dict[str, Any], _: bool = Depends(require_auth)) -> dict[str, Any]:
        reg = _get_skills_registry()
        from mg.skills import SkillRunner
        runner = SkillRunner(registry=reg)
        r = runner.run(name, input_data=body.get("input", {}))
        return r

    # ---- Feedback ----
    @app.post("/v1/feedback")
    async def submit_feedback(body: dict[str, Any], _: bool = Depends(require_auth)) -> dict[str, Any]:
        from mg.feedback import Feedback, FeedbackType
        fb = Feedback(
            operator=body.get("operator", ""),
            task_id=body.get("task_id", ""),
            workflow=body.get("workflow", ""),
            rating=body.get("rating", 0),
            comment=body.get("comment", ""),
            fb_type=FeedbackType.RATING if body.get("rating") else FeedbackType.TEXT,
        )
        _get_feedback_store().save(fb)
        return {"id": fb.id, "saved": True}

    @app.get("/v1/feedback/stats")
    async def feedback_stats(_: bool = Depends(require_auth)) -> dict[str, Any]:
        return _get_feedback_store().stats()

    # ---- Pairing (W4 D3) ----
    @app.post("/v1/pair/init")
    async def pair_init(body: dict[str, Any]) -> dict[str, Any]:
        """初始化配对 (server 端生成 6 位码)."""
        from mg.pairing import get_pairing
        return get_pairing().init_pair(device_name=body.get("device_name", ""))

    @app.post("/v1/pair/claim")
    async def pair_claim(
        body: dict[str, Any],
        request: Any = None,  # type: ignore[assignment]
    ) -> dict[str, Any]:
        """认领配对码 (client 端, 返回 token)."""
        from mg.pairing import get_pairing
        ip = ""
        ua = ""
        try:
            # FastAPI Request 拿 client IP / UA
            from starlette.requests import Request as _Req
            # 简化: 不传 ip/ua
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        return get_pairing().claim_pair(
            code=body.get("code", ""),
            device_name=body.get("device_name", ""),
            ip=ip, user_agent=ua,
        )

    @app.get("/v1/pair/devices")
    async def list_devices(_: bool = Depends(require_auth)) -> dict[str, Any]:
        """列出已配对设备."""
        from mg.pairing import get_pairing
        return {"devices": get_pairing().list_devices()}

    @app.delete("/v1/pair/devices/{device_id}")
    async def revoke_device(device_id: str, _: bool = Depends(require_auth)) -> dict[str, Any]:
        from mg.pairing import get_pairing
        ok = get_pairing().revoke_device(device_id)
        return {"success": ok}

    # ---- WebSocket: events ----
    @app.websocket("/ws/events")
    async def ws_events(websocket: WebSocket) -> None:
        client_id = uuid.uuid4().hex[:8]
        await _ws_mgr.connect(websocket, client_id)
        try:
            while True:
                # 接收客户端 ping
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_text("pong")
        except WebSocketDisconnect:
            _ws_mgr.disconnect(client_id)
        except Exception as e:
            log.warning(f"WS events error: {e}")
            _ws_mgr.disconnect(client_id)

    # ---- WebSocket: control (远程控制) ----
    @app.websocket("/ws/control")
    async def ws_control(websocket: WebSocket) -> None:
        client_id = uuid.uuid4().hex[:8]
        await websocket.accept()
        log.info(f"WS control connected: {client_id}")
        try:
            while True:
                msg = await websocket.receive_json()
                cmd = msg.get("cmd", "")
                if cmd == "screenshot":
                    # 截屏
                    try:
                        from mg.operators import ScreenOperator
                        op = ScreenOperator()
                        r = op.screenshot(tag="remote")
                        await websocket.send_json({"cmd": "screenshot", "path": str(r) if r else None})
                    except Exception as e:
                        await websocket.send_json({"cmd": "screenshot", "error": str(e)})
                elif cmd == "click":
                    try:
                        from mg.operators import MouseOperator
                        op = MouseOperator()
                        r = op.click(msg.get("x", 0), msg.get("y", 0))
                        await websocket.send_json({"cmd": "click", "success": r.success})
                    except Exception as e:
                        await websocket.send_json({"cmd": "click", "error": str(e)})
                elif cmd == "type":
                    try:
                        from mg.operators import KeyboardOperator
                        op = KeyboardOperator()
                        r = op.type(msg.get("text", ""))
                        await websocket.send_json({"cmd": "type", "success": r.success})
                    except Exception as e:
                        await websocket.send_json({"cmd": "type", "error": str(e)})
                elif cmd == "ping":
                    await websocket.send_json({"cmd": "pong"})
        except WebSocketDisconnect:
            log.info(f"WS control disconnected: {client_id}")
        except Exception as e:
            log.warning(f"WS control error: {e}")

    return app


# ============================================================
# Main
# ============================================================


def main() -> None:
    """启动 daemon."""
    import argparse
    parser = argparse.ArgumentParser(description="MG Daemon")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7890)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()
    app = create_app()
    log.info(f"Starting MG Daemon on {args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, reload=args.reload, log_level="info")


if __name__ == "__main__":
    main()


__all__ = [
    "create_app",
    "AuthManager",
    "WebSocketManager",
    "main",
]
