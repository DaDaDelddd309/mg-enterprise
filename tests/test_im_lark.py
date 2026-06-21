"""Lark/飞书 集成测试 (W5 D3)."""
from __future__ import annotations

import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, r"D:\MG_MGX")

from mg.im_lark import (
    LarkClient,
    LarkWebhookClient,
    MessageType,
    get_lark_client,
    register_lark_webhook,
)


# ============================================================
# LarkClient
# ============================================================


def test_lark_client_is_configured_false() -> bool:
    """未配置 -> not configured."""
    c = LarkClient()
    assert c.is_configured is False
    print("  [PASS] test_lark_client_is_configured_false")
    return True


def test_lark_client_is_configured_true() -> bool:
    """配置后 -> configured."""
    c = LarkClient(app_id="cli_xxx", app_secret="secret_xxx")
    assert c.is_configured is True
    print("  [PASS] test_lark_client_is_configured_true")
    return True


def test_lark_send_text_not_configured() -> bool:
    """未配置时 send -> fail."""
    c = LarkClient()
    import asyncio
    r = asyncio.run(c.send_text("user_123", "hello"))
    assert r["success"] is False
    assert "not configured" in r["error"]
    print("  [PASS] test_lark_send_text_not_configured")
    return True


def test_lark_send_text_success() -> bool:
    """Mock HTTP 成功发文本."""
    c = LarkClient(app_id="cli_x", app_secret="secret_x")
    # Mock _get_tenant_token
    c._get_tenant_token = AsyncMock(return_value="t-xxx")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"code": 0, "data": {"message_id": "om_123"}}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_text("user_123", "hello"))
        assert r["success"] is True
        assert r["data"]["message_id"] == "om_123"
    print("  [PASS] test_lark_send_text_success (mocked)")
    return True


def test_lark_send_text_api_error() -> bool:
    """API error 透传."""
    c = LarkClient(app_id="cli_x", app_secret="secret_x")
    c._get_tenant_token = AsyncMock(return_value="t-xxx")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"code": 230001, "msg": "invalid token"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_text("u", "x"))
        assert r["success"] is False
        assert r["code"] == 230001
    print("  [PASS] test_lark_send_text_api_error (230001)")
    return True


def test_lark_send_interactive() -> bool:
    """发卡片."""
    c = LarkClient(app_id="cli_x", app_secret="secret_x")
    c._get_tenant_token = AsyncMock(return_value="t-xxx")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"code": 0, "data": {"message_id": "om_card"}}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        card = LarkClient.build_text_card("title", "**bold**", buttons=[{"text": "OK"}])
        r = asyncio.run(c.send_interactive("u", card))
        assert r["success"] is True
    print("  [PASS] test_lark_send_interactive (card)")
    return True


def test_lark_build_text_card() -> bool:
    """build_text_card 构造."""
    card = LarkClient.build_text_card(
        title="My Card",
        content="**Hello** world",
        buttons=[{"text": "OK", "type": "primary", "value": {"action": "ok"}}],
    )
    assert card["header"]["title"]["content"] == "My Card"
    assert card["header"]["template"] == "blue"
    # elements: 1 div + 1 action
    assert len(card["elements"]) == 2
    assert card["elements"][0]["tag"] == "div"
    assert card["elements"][1]["tag"] == "action"
    print("  [PASS] test_lark_build_text_card (2 elements)")
    return True


def test_lark_verify_webhook_signature() -> bool:
    """Webhook 签名验证."""
    sig = LarkClient.verify_webhook_signature(
        timestamp="1234567890",
        nonce="abc123",
        body='{"event":"test"}',
        encrypt_key="mysecret",
    )
    # 重新算一次应一样
    import hashlib
    expected = hashlib.sha256(b"1234567890abc123mysecret{\"event\":\"test\"}").hexdigest()
    assert sig == expected
    print(f"  [PASS] test_lark_verify_webhook_signature ({sig[:12]}...)")
    return True


# ============================================================
# LarkWebhookClient
# ============================================================


def test_webhook_client_not_configured() -> bool:
    """未配置."""
    c = LarkWebhookClient()
    assert c.is_configured is False
    import asyncio
    r = asyncio.run(c.send_text("hi"))
    assert r["success"] is False
    print("  [PASS] test_webhook_client_not_configured")
    return True


def test_webhook_send_text() -> bool:
    """Webhook 发文本."""
    c = LarkWebhookClient(webhook_url="https://open.feishu.cn/hook/xxx")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"StatusCode": 0, "msg": "success"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_text("hello world"))
        assert r["success"] is True
    print("  [PASS] test_webhook_send_text")
    return True


def test_webhook_send_text_with_secret() -> bool:
    """Webhook 发文本 + 签名."""
    c = LarkWebhookClient(
        webhook_url="https://open.feishu.cn/hook/xxx",
        secret="mysecret",
    )
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"StatusCode": 0, "msg": "success"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        # 验证 body 包含 sign + timestamp
        async def check_post(url, json):
            assert "timestamp" in json
            assert "sign" in json
            return mock_resp
        mock_client.post.side_effect = check_post
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_text("hi"))
        assert r["success"] is True
        mock_client.post.assert_called_once()
    print("  [PASS] test_webhook_send_text_with_secret (sign + timestamp)")
    return True


def test_webhook_send_interactive() -> bool:
    """Webhook 发卡片."""
    c = LarkWebhookClient(webhook_url="https://open.feishu.cn/hook/xxx")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"StatusCode": 0}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        card = LarkClient.build_text_card("t", "c")
        r = asyncio.run(c.send_interactive(card))
        assert r["success"] is True
    print("  [PASS] test_webhook_send_interactive")
    return True


def test_get_lark_client_singleton() -> bool:
    """get_lark_client 单例."""
    c1 = get_lark_client()
    c2 = get_lark_client()
    assert c1 is c2
    print("  [PASS] test_get_lark_client_singleton")
    return True


# ============================================================
# Webhook 接收 (FastAPI)
# ============================================================


def test_webhook_url_verification() -> bool:
    """URL verification 挑战."""
    from fastapi import FastAPI, Body
    from fastapi.testclient import TestClient
    app = FastAPI()
    @app.post("/wh")
    async def lark_wh(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        if payload.get("type") == "url_verification":
            return {"challenge": payload.get("challenge", "")}
        return {"code": 0, "msg": "ok"}
    with TestClient(app) as c:
        r = c.post("/wh", json={"type": "url_verification", "challenge": "abc123"})
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:200]}"
        assert r.json()["challenge"] == "abc123"
    print("  [PASS] test_webhook_url_verification (challenge=abc123)")
    return True


def test_webhook_event_received() -> bool:
    """Event v2 接收."""
    from fastapi import FastAPI, Body
    from fastapi.testclient import TestClient
    app = FastAPI()
    @app.post("/wh")
    async def lark_wh(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        if payload.get("type") == "url_verification":
            return {"challenge": payload.get("challenge", "")}
        return {"code": 0, "msg": "ok"}
    with TestClient(app) as c:
        r = c.post("/wh", json={
            "schema": "2.0",
            "header": {
                "event_type": "im.message.receive_v1",
                "app_id": "cli_x",
            },
            "event": {
                "sender": {"sender_id": {"open_id": "ou_xx"}},
                "message": {"message_id": "om_xx", "content": '{"text":"hi"}'},
            },
        })
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:200]}"
        assert r.json()["code"] == 0
    print("  [PASS] test_webhook_event_received (im.message)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Lark 飞书 集成测试 (W5 D3)")
    print("=" * 60)
    tests = [
        test_lark_client_is_configured_false,
        test_lark_client_is_configured_true,
        test_lark_send_text_not_configured,
        test_lark_send_text_success,
        test_lark_send_text_api_error,
        test_lark_send_interactive,
        test_lark_build_text_card,
        test_lark_verify_webhook_signature,
        test_webhook_client_not_configured,
        test_webhook_send_text,
        test_webhook_send_text_with_secret,
        test_webhook_send_interactive,
        test_get_lark_client_singleton,
        test_webhook_url_verification,
        test_webhook_event_received,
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
        print("[OK] All Lark tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
