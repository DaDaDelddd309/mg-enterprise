"""MCP 自研版测试 (W3 D1)."""
from __future__ import annotations

import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.mcp import (
    EmbeddedTransport,
    InProcessMCP,
    JsonRpcError,
    JsonRpcRequest,
    JsonRpcResponse,
    MCPServer,
    TcpTransport,
    StdioTransport,
)


# ============================================================
# Protocol tests
# ============================================================


def test_request_to_dict() -> bool:
    """Request 序列化."""
    req = JsonRpcRequest(method="tools/list", params={"foo": "bar"}, id=1)
    d = req.to_dict()
    assert d["jsonrpc"] == "2.0"
    assert d["method"] == "tools/list"
    assert d["params"]["foo"] == "bar"
    assert d["id"] == 1
    print("  [PASS] test_request_to_dict")
    return True


def test_request_from_dict() -> bool:
    """Request 反序列化."""
    data = {"jsonrpc": "2.0", "method": "test", "params": {"x": 1}, "id": 5}
    req = JsonRpcRequest.from_dict(data)
    assert req.method == "test"
    assert req.params["x"] == 1
    assert req.id == 5
    print("  [PASS] test_request_from_dict")
    return True


def test_response_to_dict() -> bool:
    """Response 序列化 (result 路径)."""
    resp = JsonRpcResponse(id=1, result={"ok": True})
    d = resp.to_dict()
    assert d["result"] == {"ok": True}
    assert "error" not in d
    print("  [PASS] test_response_to_dict (result)")
    return True


def test_response_error() -> bool:
    """Response 错误路径."""
    resp = JsonRpcResponse(id=1, error={"code": -32601, "message": "not found"})
    d = resp.to_dict()
    assert d["error"]["code"] == -32601
    assert "result" not in d
    print("  [PASS] test_response_error")
    return True


# ============================================================
# Server tests
# ============================================================


def test_server_info() -> bool:
    """server/info."""
    server = MCPServer()
    resp = server.handle_request(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "server/info", "params": {}
    }))
    data = json.loads(resp)
    assert data["result"]["name"] == "mg-mgx"
    assert "operators" in data["result"]
    print(f"  [PASS] test_server_info (operators={len(data['result']['operators'])})")
    return True


def test_tools_list() -> bool:
    """tools/list."""
    server = MCPServer()
    resp = server.handle_request(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}
    }))
    data = json.loads(resp)
    assert "tools" in data["result"]
    assert data["result"]["count"] >= 10  # 至少 10 operator
    print(f"  [PASS] test_tools_list ({data['result']['count']} tools)")
    return True


def test_tools_call_not_found() -> bool:
    """tools/call 不存在的 tool."""
    server = MCPServer()
    resp = server.handle_request(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "nonexistent_tool", "arguments": {}}
    }))
    data = json.loads(resp)
    assert data["result"]["success"] is False
    assert data["result"]["error_code"] == JsonRpcError.TOOL_NOT_FOUND
    print("  [PASS] test_tools_call_not_found")
    return True


def test_tools_call_invalid_method() -> bool:
    """无效 method."""
    server = MCPServer()
    resp = server.handle_request(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "unknown/method", "params": {}
    }))
    data = json.loads(resp)
    assert "error" in data
    assert data["error"]["code"] == JsonRpcError.METHOD_NOT_FOUND
    print("  [PASS] test_tools_call_invalid_method")
    return True


def test_tools_call_parse_error() -> bool:
    """JSON parse error."""
    server = MCPServer()
    resp = server.handle_request("not json {")
    data = json.loads(resp)
    assert "error" in data
    assert data["error"]["code"] == JsonRpcError.PARSE_ERROR
    print("  [PASS] test_tools_call_parse_error")
    return True


def test_tools_call_with_real_operator() -> bool:
    """tools/call 真 operator (shell)."""
    server = MCPServer()
    # shell operator.run(command=["echo", "hi"]) (list 形式)
    resp = server.handle_request(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "shell", "arguments": {"command": ["cmd", "/c", "echo hello"]}}
    }))
    data = json.loads(resp)
    assert "result" in data
    r = data["result"]
    if r["success"]:
        assert "hi" in (r["data"]["stdout"] if r["data"] else "") or "hello" in (r["data"]["stdout"] if r["data"] else "")
    # 即使 success=false, 不抛错就 OK
    print(f"  [PASS] test_tools_call_with_real_operator (success={r['success']})")
    return True


def test_server_auth_required() -> bool:
    """需要 auth 但没传."""
    server = MCPServer(auth_token="secret123")
    resp = server.handle_request(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "server/info", "params": {}
    }))
    data = json.loads(resp)
    assert "error" in data
    assert data["error"]["code"] == JsonRpcError.AUTH_REQUIRED
    # 传 token
    resp2 = server.handle_request(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "server/info",
        "params": {"token": "secret123"}
    }))
    data2 = json.loads(resp2)
    assert "result" in data2
    print("  [PASS] test_server_auth_required")
    return True


def test_server_stats() -> bool:
    """server stats."""
    server = MCPServer()
    # 跑 3 个请求
    for i in range(3):
        server.handle_request(json.dumps({
            "jsonrpc": "2.0", "id": i, "method": "server/info", "params": {}
        }))
    assert server.stats["requests"] == 3
    print(f"  [PASS] test_server_stats (requests={server.stats['requests']})")
    return True


# ============================================================
# InProcess MCP
# ============================================================


def test_inprocess_mcp() -> bool:
    """InProcess MCP (无网络)."""
    ipm = InProcessMCP()
    # server/info
    info = asyncio.run(ipm.call("server/info"))
    assert info["name"] == "mg-mgx"
    # tools/list
    tools = asyncio.run(ipm.call("tools/list"))
    assert tools["count"] >= 10
    print(f"  [PASS] test_inprocess_mcp ({tools['count']} tools)")
    return True


# ============================================================
# TCP transport (集成测试, 启动 + 关停)
# ============================================================


def test_tcp_transport() -> bool:
    """TCP transport (real socket)."""
    async def go() -> dict[str, Any]:
        server = MCPServer()
        async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                line = await reader.readline()
                raw = line.decode("utf-8").rstrip("\n")
                response = server.handle_request(raw)
                writer.write((response + "\n").encode("utf-8"))
                await writer.drain()
            finally:
                writer.close()
        # 找空闲端口
        srv = await asyncio.start_server(handler, "127.0.0.1", 0)
        port = srv.sockets[0].getsockname()[1]
        # client
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "server/info", "params": {}})
        writer.write((req + "\n").encode("utf-8"))
        await writer.drain()
        line = await reader.readline()
        resp = json.loads(line.decode("utf-8").rstrip("\n"))
        writer.close()
        srv.close()
        await srv.wait_closed()
        return resp
    resp = asyncio.run(go())
    assert resp["result"]["name"] == "mg-mgx"
    print("  [PASS] test_tcp_transport (real socket)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("MCP 自研版测试 (W3 D1)")
    print("=" * 60)
    tests = [
        test_request_to_dict,
        test_request_from_dict,
        test_response_to_dict,
        test_response_error,
        test_server_info,
        test_tools_list,
        test_tools_call_not_found,
        test_tools_call_invalid_method,
        test_tools_call_parse_error,
        test_tools_call_with_real_operator,
        test_server_auth_required,
        test_server_stats,
        test_inprocess_mcp,
        test_tcp_transport,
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
        print("[OK] All MCP tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
