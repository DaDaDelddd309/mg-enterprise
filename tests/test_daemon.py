"""MG Daemon 测试 (W4 D2)."""
from __future__ import annotations

import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, r"D:\MG_MGX")

# 必须在 import daemon 前设 env
import os
os.environ.setdefault("MG_DAEMON_TOKEN", "")

from fastapi.testclient import TestClient

from mg.daemon import (
    AuthManager,
    WebSocketManager,
    create_app,
)


# ============================================================
# AuthManager
# ============================================================


def test_auth_no_tokens_dev_mode() -> bool:
    """无 token = 开发模式 (全允许)."""
    a = AuthManager()
    assert a.verify(None) is True
    assert a.verify("anything") is True
    print("  [PASS] test_auth_no_tokens_dev_mode")
    return True


def test_auth_with_token() -> bool:
    """有 token -> 严格验证."""
    a = AuthManager()
    a.add_token("secret")
    assert a.verify(None) is False
    assert a.verify("wrong") is False
    assert a.verify("secret") is True
    print("  [PASS] test_auth_with_token")
    return True


# ============================================================
# WebSocketManager
# ============================================================


def test_ws_manager_connect() -> bool:
    """WS 连接管理."""
    async def go() -> int:
        mgr = WebSocketManager()
        ws = AsyncMock()
        await mgr.connect(ws, "c1")
        return len(mgr.connections)
    n = asyncio.run(go())
    assert n == 1
    print("  [PASS] test_ws_manager_connect")
    return True


def test_ws_manager_broadcast() -> bool:
    """广播."""
    async def go() -> int:
        mgr = WebSocketManager()
        ws1 = AsyncMock()
        ws2 = AsyncMock()
        await mgr.connect(ws1, "c1")
        await mgr.connect(ws2, "c2")
        await mgr.broadcast({"type": "test", "data": 1})
        return len(mgr.history)
    n = asyncio.run(go())
    assert n == 1
    print("  [PASS] test_ws_manager_broadcast (1 event in history)")
    return True


def test_ws_manager_disconnect() -> bool:
    """断开."""
    async def go() -> int:
        mgr = WebSocketManager()
        ws = AsyncMock()
        await mgr.connect(ws, "c1")
        assert len(mgr.connections) == 1
        mgr.disconnect("c1")
        return len(mgr.connections)
    n = asyncio.run(go())
    assert n == 0
    print("  [PASS] test_ws_manager_disconnect")
    return True


def test_ws_manager_history_limit() -> bool:
    """History 上限 100."""
    async def go() -> int:
        mgr = WebSocketManager()
        mgr.max_history = 10
        ws = AsyncMock()
        await mgr.connect(ws, "c1")
        for i in range(20):
            await mgr.broadcast({"type": "test", "i": i})
        return len(mgr.history)
    n = asyncio.run(go())
    assert n == 10, f"history should be capped at 10, got {n}"
    print(f"  [PASS] test_ws_manager_history_limit (capped at 10)")
    return True


# ============================================================
# FastAPI app + REST
# ============================================================


def test_create_app() -> bool:
    """创建 app."""
    app = create_app()
    assert app is not None
    assert app.title == "MG-MGX Daemon"
    print("  [PASS] test_create_app")
    return True


def test_health_endpoint() -> bool:
    """GET /health."""
    app = create_app()
    with TestClient(app) as c:
        r = c.get("/health")
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "ok"
    print("  [PASS] test_health_endpoint")
    return True


def test_metrics_endpoint() -> bool:
    """GET /metrics (Prometheus 格式)."""
    app = create_app()
    with TestClient(app) as c:
        r = c.get("/metrics")
        assert r.status_code == 200
        assert "mg_operators_total" in r.text
        assert "mg_ws_clients" in r.text
    print("  [PASS] test_metrics_endpoint (Prometheus)")
    return True


def test_server_info_endpoint() -> bool:
    """GET /v1/server/info."""
    app = create_app()
    with TestClient(app) as c:
        r = c.get("/v1/server/info")
        assert r.status_code == 200
        d = r.json()
        assert d["name"] == "mg-mgx"
        assert d["version"] == "1.0.0"
        assert len(d["operators"]) >= 10
    print(f"  [PASS] test_server_info_endpoint ({len(d['operators'])} ops)")
    return True


def test_list_operators_endpoint() -> bool:
    """GET /v1/operators."""
    app = create_app()
    with TestClient(app) as c:
        r = c.get("/v1/operators")
        assert r.status_code == 200
        d = r.json()
        assert d["count"] >= 10
        names = [t["name"] for t in d["tools"]]
        assert "shell" in names
        assert "file" in names
    print(f"  [PASS] test_list_operators_endpoint ({d['count']} ops)")
    return True


def test_run_operator_endpoint() -> bool:
    """POST /v1/operators/{name}/run."""
    app = create_app()
    with TestClient(app) as c:
        # shell
        r = c.post("/v1/operators/shell/run", json={"command": ["cmd", "/c", "echo hi"], "timeout": 5})
        assert r.status_code == 200
        d = r.json()
        # success or fail 都行 (环境依赖)
        assert "success" in d
        # 404 不存在
        r2 = c.post("/v1/operators/nonexistent/run", json={})
        assert r2.status_code == 404
    print(f"  [PASS] test_run_operator_endpoint")
    return True


def test_skills_endpoint() -> bool:
    """GET /v1/skills + POST /v1/skills/{name}/run."""
    app = create_app()
    with TestClient(app) as c:
        r = c.get("/v1/skills")
        assert r.status_code == 200
        d = r.json()
        # 至少 3 个 builtin
        assert d["count"] >= 3
        # 跑 python skill
        # 先添加一个 (用 uuid 避免重名)
        from mg.skills import get_registry
        reg = get_registry()
        import uuid as _uuid
        skill_name = f"test-py-{_uuid.uuid4().hex[:8]}"
        reg.add(skill_name, "test", skill_type="python", body="output = input.get('x', 0) * 2")
        r2 = c.post(f"/v1/skills/{skill_name}/run", json={"input": {"x": 21}})
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["success"] is True
        assert d2["data"] == 42
    print("  [PASS] test_skills_endpoint (list + run)")
    return True


def test_feedback_endpoint() -> bool:
    """POST /v1/feedback + GET /v1/feedback/stats."""
    app = create_app()
    with TestClient(app) as c:
        r = c.post("/v1/feedback", json={"operator": "shell", "rating": 5, "comment": "ok"})
        assert r.status_code == 200
        d = r.json()
        assert d["saved"] is True
        assert d["id"]
        # stats
        r2 = c.get("/v1/feedback/stats")
        assert r2.status_code == 200
    print("  [PASS] test_feedback_endpoint (submit + stats)")
    return True


# ============================================================
# Auth via Bearer token
# ============================================================


def test_auth_required_when_set() -> bool:
    """设置 token 后必须带 Authorization."""
    os.environ["MG_DAEMON_TOKEN"] = "mysecret"
    from mg.daemon import _auth
    _auth.add_token("mysecret")
    try:
        app = create_app()
        with TestClient(app) as c:
            # 无 token -> 401
            r = c.get("/v1/server/info")
            assert r.status_code == 401
            # 错 token -> 403
            r2 = c.get("/v1/server/info", headers={"Authorization": "Bearer wrong"})
            assert r2.status_code == 403
            # 对 token -> 200
            r3 = c.get("/v1/server/info", headers={"Authorization": "Bearer mysecret"})
            assert r3.status_code == 200
    finally:
        _auth.tokens.clear()
        os.environ["MG_DAEMON_TOKEN"] = ""
    print("  [PASS] test_auth_required_when_set (401/403/200)")
    return True


def test_health_no_auth_required() -> bool:
    """health/metrics 不要 auth."""
    os.environ["MG_DAEMON_TOKEN"] = "mysecret"
    from mg.daemon import _auth
    _auth.add_token("mysecret")
    try:
        app = create_app()
        with TestClient(app) as c:
            r = c.get("/health")
            assert r.status_code == 200
            r2 = c.get("/metrics")
            assert r2.status_code == 200
    finally:
        _auth.tokens.clear()
        os.environ["MG_DAEMON_TOKEN"] = ""
    print("  [PASS] test_health_no_auth_required (public)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("MG Daemon 测试 (W4 D2)")
    print("=" * 60)
    tests = [
        test_auth_no_tokens_dev_mode,
        test_auth_with_token,
        test_ws_manager_connect,
        test_ws_manager_broadcast,
        test_ws_manager_disconnect,
        test_ws_manager_history_limit,
        test_create_app,
        test_health_endpoint,
        test_metrics_endpoint,
        test_server_info_endpoint,
        test_list_operators_endpoint,
        test_run_operator_endpoint,
        test_skills_endpoint,
        test_feedback_endpoint,
        test_auth_required_when_set,
        test_health_no_auth_required,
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
        print("[OK] All Daemon tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
