"""MG Python SDK 测试 (W4 D1)."""
from __future__ import annotations

import asyncio
import json
import sys
import time
from unittest.mock import MagicMock, patch

sys.path.insert(0, r"D:\MG_MGX")

from mg_sdk import (
    AsyncMGClient,
    MGAuthError,
    MGClient,
    MGError,
    MGNotFoundError,
    MGRateLimitError,
    MGServerError,
    MGTimeoutError,
    OperatorResult,
    ServerInfo,
    WorkflowResult,
    connect,
)


# ============================================================
# Mock helpers
# ============================================================


def _mock_response(
    status_code: int = 200,
    json_data: Optional[dict[str, Any]] = None,
    text: str = "",
) -> MagicMock:
    r = MagicMock()
    r.status_code = status_code
    r.headers = {"content-type": "application/json"}
    r.json.return_value = json_data or {}
    r.text = text or json.dumps(json_data or {})
    return r


# ============================================================
# OperatorResult / ServerInfo
# ============================================================


def test_operator_result_from_dict() -> bool:
    """OperatorResult.from_dict."""
    d = {"success": True, "data": {"x": 1}, "duration_ms": 100, "operator": "shell"}
    r = OperatorResult.from_dict(d)
    assert r.success is True
    assert r.data == {"x": 1}
    assert r.operator == "shell"
    print("  [PASS] test_operator_result_from_dict")
    return True


def test_server_info_from_dict() -> bool:
    """ServerInfo.from_dict."""
    d = {"name": "mg", "version": "1.0.0", "operators": ["shell", "file"], "protocol": "MCP/2.0"}
    si = ServerInfo.from_dict(d)
    assert si.name == "mg"
    assert si.version == "1.0.0"
    assert "shell" in si.operators
    print("  [PASS] test_server_info_from_dict")
    return True


# ============================================================
# Sync client
# ============================================================


def test_client_info() -> bool:
    """client.info()."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(200, {"name": "mg", "version": "1.0.0", "operators": ["shell"]})
    with patch.object(client._client, "request", return_value=mock_resp) as m:
        si = client.info()
        assert si.name == "mg"
        m.assert_called_once()
    client.close()
    print("  [PASS] test_client_info")
    return True


def test_client_operators_list() -> bool:
    """client.operators.list()."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(200, {"tools": [{"name": "shell"}, {"name": "file"}]})
    with patch.object(client._client, "request", return_value=mock_resp):
        ops = client.operators.list()
        assert len(ops) == 2
    client.close()
    print("  [PASS] test_client_operators_list (2 ops)")
    return True


def test_client_operators_run() -> bool:
    """client.operators.run()."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(200, {
        "success": True, "data": {"stdout": "hi"}, "duration_ms": 50, "operator": "shell"
    })
    with patch.object(client._client, "request", return_value=mock_resp):
        r = client.operators.run("shell", command=["echo", "hi"])
        assert r.success is True
        assert r.data["stdout"] == "hi"
    client.close()
    print("  [PASS] test_client_operators_run")
    return True


def test_client_operators_get() -> bool:
    """client.operators.get() 找单个."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(200, {"tools": [
        {"name": "shell", "description": "shell op"},
        {"name": "file", "description": "file op"},
    ]})
    with patch.object(client._client, "request", return_value=mock_resp):
        op = client.operators.get("file")
        assert op["name"] == "file"
        # 找不存在
        try:
            client.operators.get("nonexistent")
            assert False, "应抛错"
        except MGNotFoundError:
            pass
    client.close()
    print("  [PASS] test_client_operators_get")
    return True


def test_client_workflow_run() -> bool:
    """client.workflows.run()."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(200, {
        "success": True, "plan_id": "p1", "data": {"x": 1}, "duration_ms": 100,
    })
    with patch.object(client._client, "request", return_value=mock_resp):
        w = client.workflows.run("deploy")
        assert w.success is True
        assert w.plan_id == "p1"
    client.close()
    print("  [PASS] test_client_workflow_run")
    return True


def test_client_skill_run() -> bool:
    """client.skills.run()."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(200, {"success": True, "data": 42})
    with patch.object(client._client, "request", return_value=mock_resp):
        r = client.skills.run("py-skill", input_data={"x": 21})
        assert r["data"] == 42
    client.close()
    print("  [PASS] test_client_skill_run")
    return True


def test_client_feedback_submit() -> bool:
    """client.feedback.submit()."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(200, {"id": "fb1"})
    with patch.object(client._client, "request", return_value=mock_resp):
        r = client.feedback.submit(operator="shell", rating=5, comment="great")
        assert r["id"] == "fb1"
    client.close()
    print("  [PASS] test_client_feedback_submit")
    return True


def test_client_auth_error() -> bool:
    """401 -> MGAuthError."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(401, {"error": "unauthorized"})
    with patch.object(client._client, "request", return_value=mock_resp):
        try:
            client.info()
            assert False, "应抛错"
        except MGAuthError as e:
            assert e.status_code == 401
    client.close()
    print("  [PASS] test_client_auth_error (401)")
    return True


def test_client_not_found_error() -> bool:
    """404 -> MGNotFoundError."""
    client = MGClient(base_url="http://test:7890")
    mock_resp = _mock_response(404, {"error": "not found"})
    with patch.object(client._client, "request", return_value=mock_resp):
        try:
            client.info()
            assert False, "应抛错"
        except MGNotFoundError:
            pass
    client.close()
    print("  [PASS] test_client_not_found_error (404)")
    return True


def test_client_rate_limit_retry() -> bool:
    """429 + 重试 -> 成功."""
    client = MGClient(base_url="http://test:7890", max_retries=3, retry_delay=0.01)
    rate_resp = _mock_response(429, {"error": "rate limited"})
    ok_resp = _mock_response(200, {"name": "mg", "version": "1.0", "operators": []})
    with patch.object(client._client, "request", side_effect=[rate_resp, ok_resp]) as m:
        si = client.info()
        assert si.name == "mg"
        assert m.call_count == 2
    client.close()
    print("  [PASS] test_client_rate_limit_retry (429 -> 200)")
    return True


def test_client_server_error_retry() -> bool:
    """5xx + 重试."""
    client = MGClient(base_url="http://test:7890", max_retries=2, retry_delay=0.01)
    err_resp = _mock_response(503, {"error": "service unavailable"})
    ok_resp = _mock_response(200, {"name": "mg", "version": "1.0", "operators": []})
    with patch.object(client._client, "request", side_effect=[err_resp, ok_resp]):
        si = client.info()
        assert si.name == "mg"
    client.close()
    print("  [PASS] test_client_server_error_retry (503 -> 200)")
    return True


def test_client_server_error_giveup() -> bool:
    """5xx 持续 -> MGServerError."""
    client = MGClient(base_url="http://test:7890", max_retries=2, retry_delay=0.01)
    err_resp = _mock_response(500, {"error": "boom"})
    with patch.object(client._client, "request", return_value=err_resp):
        try:
            client.info()
            assert False, "应抛错"
        except MGServerError as e:
            assert e.status_code == 500
    client.close()
    print("  [PASS] test_client_server_error_giveup (500)")
    return True


def test_client_context_manager() -> bool:
    """with MGClient() as c:"""
    with MGClient(base_url="http://test:7890") as client:
        mock_resp = _mock_response(200, {"name": "mg", "version": "1.0", "operators": []})
        with patch.object(client._client, "request", return_value=mock_resp):
            si = client.info()
            assert si.name == "mg"
    print("  [PASS] test_client_context_manager (with)")
    return True


def test_connect_helper() -> bool:
    """connect() helper."""
    client = connect(base_url="http://test:1234")
    assert client.base_url == "http://test:1234"
    client.close()
    print("  [PASS] test_connect_helper")
    return True


# ============================================================
# Async client
# ============================================================


def test_async_client_info() -> bool:
    """AsyncMGClient.info()."""
    async def go() -> ServerInfo:
        client = AsyncMGClient(base_url="http://test:7890")
        mock_resp = _mock_response(200, {"name": "mg", "version": "1.0", "operators": ["shell"]})
        with patch.object(client._client, "request", return_value=mock_resp):
            si = await client.info()
        await client.close()
        return si
    si = asyncio.run(go())
    assert si.name == "mg"
    print("  [PASS] test_async_client_info")
    return True


def test_async_client_run() -> bool:
    """AsyncMGClient.operators.run()."""
    async def go() -> OperatorResult:
        client = AsyncMGClient(base_url="http://test:7890")
        mock_resp = _mock_response(200, {"success": True, "data": {}, "duration_ms": 10, "operator": "shell"})
        with patch.object(client._client, "request", return_value=mock_resp):
            r = await client.operators.run("shell", command=["echo"])
        await client.close()
        return r
    r = asyncio.run(go())
    assert r.success is True
    print("  [PASS] test_async_client_run")
    return True


def test_async_context_manager() -> bool:
    """async with AsyncMGClient()."""
    async def go() -> str:
        async with AsyncMGClient(base_url="http://test:7890") as client:
            mock_resp = _mock_response(200, {"name": "mg", "version": "1.0", "operators": []})
            with patch.object(client._client, "request", return_value=mock_resp):
                si = await client.info()
            return si.name
    name = asyncio.run(go())
    assert name == "mg"
    print("  [PASS] test_async_context_manager (async with)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("MG Python SDK 测试 (W4 D1)")
    print("=" * 60)
    tests = [
        test_operator_result_from_dict,
        test_server_info_from_dict,
        test_client_info,
        test_client_operators_list,
        test_client_operators_run,
        test_client_operators_get,
        test_client_workflow_run,
        test_client_skill_run,
        test_client_feedback_submit,
        test_client_auth_error,
        test_client_not_found_error,
        test_client_rate_limit_retry,
        test_client_server_error_retry,
        test_client_server_error_giveup,
        test_client_context_manager,
        test_connect_helper,
        test_async_client_info,
        test_async_client_run,
        test_async_context_manager,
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
        print("[OK] All SDK tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
