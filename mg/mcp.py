"""MG MCP (Model Context Protocol) - 自研版 (W3 D1).

为什么要自研:
    - 摆脱 MiniMax Matrix MCP 依赖 (用户电脑可独立运行)
    - 完全控制协议: 跨平台 + 离线 + 内置安全
    - JSON-RPC 2.0 兼容 (跟 Anthropic MCP 协议一致)
    - stdio + TCP 双 transport
    - 零外部依赖 (纯 stdlib JSON + asyncio)

协议 (MCP 风格):
    Request:  {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {...}}
    Response: {"jsonrpc": "2.0", "id": 1, "result": {...}}
    Error:    {"jsonrpc": "2.0", "id": 1, "error": {"code": -32601, "message": "..."}}

3 个核心 RPC:
    - tools/list: 列出可用工具
    - tools/call: 调用工具
    - server/info: 服务器信息

设计原则:
    - 服务端: 暴露 operator (注册的所有 operator)
    - 客户端: 调用远端 / 嵌入式 operator
    - 错误: 标准 JSON-RPC 错误码 + 自定义扩展
    - 认证: 可选 token (生产环境用)
    - 跨进程: stdio pipe
    - 跨网络: TCP / Unix socket
    - 嵌入: 直接调用 (同进程)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional, Union

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

log = get_logger("mg.mcp")


# ============================================================
# JSON-RPC 2.0 错误码
# ============================================================


class JsonRpcError:
    """标准 JSON-RPC 错误码."""
    PARSE_ERROR = -32700
    INVALID_REQUEST = -32600
    METHOD_NOT_FOUND = -32601
    INVALID_PARAMS = -32602
    INTERNAL_ERROR = -32603

    # 自定义扩展
    TOOL_NOT_FOUND = -32001
    TOOL_EXECUTION_FAILED = -32002
    AUTH_REQUIRED = -32003
    RATE_LIMITED = -32004


# ============================================================
# 协议消息
# ============================================================


@dataclass
class JsonRpcRequest:
    """JSON-RPC 请求."""
    method: str
    params: dict[str, Any] = field(default_factory=dict)
    id: Union[str, int, None] = None
    jsonrpc: str = "2.0"

    def to_dict(self) -> dict[str, Any]:
        return {"jsonrpc": self.jsonrpc, "id": self.id, "method": self.method, "params": self.params}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JsonRpcRequest":
        return cls(
            method=data["method"],
            params=data.get("params", {}),
            id=data.get("id"),
        )


@dataclass
class JsonRpcResponse:
    """JSON-RPC 响应."""
    id: Union[str, int, None]
    result: Any = None
    error: Optional[dict[str, Any]] = None
    jsonrpc: str = "2.0"

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"jsonrpc": self.jsonrpc, "id": self.id}
        if self.error is not None:
            d["error"] = self.error
        else:
            d["result"] = self.result
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JsonRpcResponse":
        return cls(
            id=data.get("id"),
            result=data.get("result"),
            error=data.get("error"),
        )


# ============================================================
# Transport 抽象
# ============================================================


class Transport:
    """Transport 抽象 (stdio / tcp / 嵌入)."""
    async def send(self, data: str) -> None: ...
    async def recv(self) -> Optional[str]: ...
    async def close(self) -> None: ...


class StdioTransport(Transport):
    """stdio transport (跟子进程通信)."""

    def __init__(self, command: list[str], env: Optional[dict[str, str]] = None):
        self.command = command
        self.env = env
        self.proc: Optional[subprocess.Popen] = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        full_env = os.environ.copy()
        if self.env:
            full_env.update(self.env)
        self.proc = await asyncio.create_subprocess_exec(
            *self.command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=full_env,
        )

    async def send(self, data: str) -> None:
        if self.proc is None:
            await self.start()
        async with self._lock:
            assert self.proc is not None
            self.proc.stdin.write((data + "\n").encode("utf-8"))
            await self.proc.stdin.drain()

    async def recv(self) -> Optional[str]:
        if self.proc is None:
            return None
        line = await self.proc.stdout.readline()
        if not line:
            return None
        return line.decode("utf-8").rstrip("\n")

    async def close(self) -> None:
        if self.proc:
            self.proc.terminate()
            await self.proc.wait()
            self.proc = None


class TcpTransport(Transport):
    """TCP transport."""

    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        self.reader, self.writer = await asyncio.open_connection(self.host, self.port)

    async def send(self, data: str) -> None:
        if self.writer is None:
            await self.start()
        async with self._lock:
            assert self.writer is not None
            self.writer.write((data + "\n").encode("utf-8"))
            await self.writer.drain()

    async def recv(self) -> Optional[str]:
        if self.reader is None:
            return None
        line = await self.reader.readline()
        if not line:
            return None
        return line.decode("utf-8").rstrip("\n")

    async def close(self) -> None:
        if self.writer:
            self.writer.close()
            await self.writer.wait_closed()
            self.writer = None
            self.reader = None


# ============================================================
# 嵌入式 client (同进程, 零网络)
# ============================================================


class EmbeddedTransport(Transport):
    """嵌入式 transport (直接调用, 同进程)."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._closed = False

    async def send(self, data: str) -> None:
        # 直接处理 (即时响应)
        await self._queue.put(data)

    async def recv(self) -> Optional[str]:
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=30.0)
        except asyncio.TimeoutError:
            return None

    async def close(self) -> None:
        self._closed = True


# ============================================================
# MCP Server
# ============================================================


@dataclass
class MCPServer:
    """MCP Server (暴露 operator 给 client)."""

    name: str = "mg-mgx"
    version: str = "1.0.0"
    auth_token: Optional[str] = None
    operators: dict[str, Any] = field(default_factory=dict)  # name -> operator class
    stats: dict[str, int] = field(default_factory=lambda: {
        "requests": 0, "errors": 0, "tools_called": 0,
    })

    def __post_init__(self) -> None:
        if not self.operators:
            try:
                from mg.operators import register_all
                self.operators = register_all()
            except Exception as e:
                log.warning(f"Failed to auto-load operators: {e}")

    def handle_request(self, raw: str) -> str:
        """处理一条 JSON-RPC 请求, 返回响应 JSON 字符串."""
        self.stats["requests"] += 1
        try:
            data = json.loads(raw)
            req = JsonRpcRequest.from_dict(data)
        except json.JSONDecodeError as e:
            return json.dumps(JsonRpcResponse(
                id=None, error={"code": JsonRpcError.PARSE_ERROR, "message": f"Parse error: {e}"}
            ).to_dict())
        # 认证
        if self.auth_token and req.params.get("token") != self.auth_token:
            return json.dumps(JsonRpcResponse(
                id=req.id, error={"code": JsonRpcError.AUTH_REQUIRED, "message": "auth token required"}
            ).to_dict())
        # 派发
        try:
            if req.method == "server/info":
                result = self._server_info()
            elif req.method == "tools/list":
                result = self._tools_list()
            elif req.method == "tools/call":
                result = self._tools_call(req.params)
            else:
                return json.dumps(JsonRpcResponse(
                    id=req.id, error={"code": JsonRpcError.METHOD_NOT_FOUND, "message": f"Unknown method: {req.method}"}
                ).to_dict())
            return json.dumps(JsonRpcResponse(id=req.id, result=result).to_dict(), ensure_ascii=False)
        except Exception as e:
            self.stats["errors"] += 1
            return json.dumps(JsonRpcResponse(
                id=req.id, error={"code": JsonRpcError.INTERNAL_ERROR, "message": f"{type(e).__name__}: {e}"}
            ).to_dict(), ensure_ascii=False)

    def _server_info(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "operators": list(self.operators.keys()),
            "stats": self.stats,
            "protocol": "MCP/2.0",
        }

    def _tools_list(self) -> dict[str, Any]:
        """列出所有 operator (as tools)."""
        tools = []
        for name, op_class in self.operators.items():
            desc = getattr(op_class, "description", "")
            version = getattr(op_class, "version", "1.0.0")
            tools.append({
                "name": name,
                "description": desc,
                "version": version,
            })
        return {"tools": tools, "count": len(tools)}

    def _tools_call(self, params: dict[str, Any]) -> dict[str, Any]:
        """调用 operator."""
        self.stats["tools_called"] += 1
        name = params.get("name", "")
        args = params.get("arguments", {})
        if name not in self.operators:
            return {
                "success": False,
                "error": f"Tool not found: {name}",
                "error_code": JsonRpcError.TOOL_NOT_FOUND,
            }
        op_class = self.operators[name]
        op = op_class()
        method = getattr(op, "execute", None)
        if method is None:
            return {
                "success": False,
                "error": f"Tool {name} has no execute()",
                "error_code": JsonRpcError.TOOL_EXECUTION_FAILED,
            }
        try:
            result = method(**args)
            return {
                "success": result.success,
                "data": result.data if hasattr(result, "data") else None,
                "error": result.error if hasattr(result, "error") else None,
                "duration_ms": result.duration_ms if hasattr(result, "duration_ms") else 0,
            }
        except Exception as e:
            self.stats["errors"] += 1
            return {
                "success": False,
                "error": f"{type(e).__name__}: {e}",
                "error_code": JsonRpcError.TOOL_EXECUTION_FAILED,
            }


# ============================================================
# MCP Client
# ============================================================


@dataclass
class MCPClient:
    """MCP Client."""

    transport: Transport
    server_name: str = "unknown"
    server_version: str = "0.0.0"
    timeout: float = 30.0
    auth_token: Optional[str] = None
    _req_id: int = 0

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    async def list_tools(self) -> dict[str, Any]:
        """列出远端 tools."""
        req = JsonRpcRequest(method="tools/list", id=self._next_id())
        if self.auth_token:
            req.params["token"] = self.auth_token
        return await self._call(req)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """调用远端 tool."""
        req = JsonRpcRequest(
            method="tools/call",
            id=self._next_id(),
            params={"name": name, "arguments": arguments},
        )
        if self.auth_token:
            req.params["token"] = self.auth_token
        return await self._call(req)

    async def server_info(self) -> dict[str, Any]:
        """获取服务器信息."""
        req = JsonRpcRequest(method="server/info", id=self._next_id())
        return await self._call(req)

    async def _call(self, req: JsonRpcRequest) -> dict[str, Any]:
        """发送请求 + 等待响应."""
        await self.transport.send(json.dumps(req.to_dict(), ensure_ascii=False))
        raw = await asyncio.wait_for(self.transport.recv(), timeout=self.timeout)
        if raw is None:
            return {"success": False, "error": "no response"}
        resp = JsonRpcResponse.from_dict(json.loads(raw))
        if resp.error:
            return {"success": False, "error": resp.error.get("message"), "code": resp.error.get("code")}
        return resp.result or {}


# ============================================================
# 嵌入式 server (in-process, 无网络)
# ============================================================


@dataclass
class InProcessMCP:
    """进程内 MCP (server + client 通过 asyncio queue 直连)."""

    server: MCPServer = field(default_factory=MCPServer)
    client: Optional[MCPClient] = None
    _transport: Optional[EmbeddedTransport] = None

    def __post_init__(self) -> None:
        self._transport = EmbeddedTransport()
        self.client = MCPClient(transport=self._transport)
        self._transport_sink: asyncio.Queue[str] = asyncio.Queue()

    async def _route(self) -> None:
        """后台 task: 接收 client -> server -> 回 client."""
        while True:
            try:
                raw = await asyncio.wait_for(self._transport._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            if raw is None:
                break
            # server 处理
            response = self.server.handle_request(raw)
            # 放回 client
            await self._transport_sink.put(response)

    async def call(self, method: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """直接调用 (in-process, 不走序列化)."""
        params = params or {}
        # 构造伪 request
        req = JsonRpcRequest(method=method, params=params, id=1)
        response = self.server.handle_request(json.dumps(req.to_dict(), ensure_ascii=False))
        return json.loads(response).get("result", {})


# ============================================================
# CLI 入口
# ============================================================


async def _serve_stdio() -> None:
    """stdio 模式服务 (read stdin, write stdout)."""
    server = MCPServer()
    loop = asyncio.get_event_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await loop.connect_read_pipe(lambda: protocol, sys.stdin)
    print(f"[MCP] Server {server.name} v{server.version} ready (stdio)", file=sys.stderr)
    while True:
        try:
            line = await reader.readline()
            if not line:
                break
            raw = line.decode("utf-8").rstrip("\n")
            response = server.handle_request(raw)
            sys.stdout.write(response + "\n")
            sys.stdout.flush()
        except Exception as e:
            log.error(f"stdio server error: {e}")


async def _serve_tcp(host: str, port: int) -> None:
    """TCP 模式服务."""
    server = MCPServer()
    async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                raw = line.decode("utf-8").rstrip("\n")
                response = server.handle_request(raw)
                writer.write((response + "\n").encode("utf-8"))
                await writer.drain()
        except Exception as e:
            log.error(f"TCP handler error: {e}")
        finally:
            writer.close()
            await writer.wait_closed()
    server_inst = await asyncio.start_server(handler, host, port)
    print(f"[MCP] Server {server.name} v{server.version} listening on {host}:{port}", file=sys.stderr)
    async with server_inst:
        await server_inst.serve_forever()


def main() -> None:
    """CLI 入口."""
    import argparse
    parser = argparse.ArgumentParser(description="MG MCP server")
    parser.add_argument("--transport", choices=["stdio", "tcp"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7890)
    parser.add_argument("--auth-token", default=None)
    args = parser.parse_args()
    if args.transport == "stdio":
        asyncio.run(_serve_stdio())
    else:
        asyncio.run(_serve_tcp(args.host, args.port))


__all__ = [
    "JsonRpcRequest",
    "JsonRpcResponse",
    "JsonRpcError",
    "Transport",
    "StdioTransport",
    "TcpTransport",
    "EmbeddedTransport",
    "MCPServer",
    "MCPClient",
    "InProcessMCP",
    "main",
]
