"""Slack 集成测试 (W6 D3)."""
from __future__ import annotations

import sys
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, r"D:\MG_MGX")

from mg.im_slack import (
    ActionsBlock,
    ButtonElement,
    ContextBlock,
    DividerBlock,
    HeaderBlock,
    SectionBlock,
    SlackBot,
    SlackWebhook,
    TextBlock,
)


# ============== Webhook ==============

def test_webhook_not_configured() -> bool:
    """Webhook 未配置."""
    wh = SlackWebhook()
    assert wh.is_configured is False
    import asyncio
    r = asyncio.run(wh.send("hi"))
    assert r["ok"] is False
    assert r["error_code"] == 401
    print("  [PASS] test_webhook_not_configured (401)")
    return True


def test_webhook_send_text() -> bool:
    """Webhook 发文本."""
    wh = SlackWebhook(webhook_url="https://hooks.slack.com/services/T/B/abc")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = "ok"
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(wh.send(text="Hello Slack"))
        assert r["ok"] is True
    print("  [PASS] test_webhook_send_text (ok)")
    return True


def test_webhook_send_blocks() -> bool:
    """Webhook 发 blocks."""
    wh = SlackWebhook(webhook_url="https://hooks.slack.com/services/T/B/abc")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = "ok"
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        blocks = SlackBot.build_status_blocks(
            title="MG Status",
            fields_dict={"CPU": "12%", "MEM": "8GB", "Uptime": "3d"},
            footer="Updated at 12:00",
        )
        r = asyncio.run(wh.send(blocks=blocks))
        assert r["ok"] is True
        sent = mock_client.post.call_args.kwargs["json"]
        assert "blocks" in sent
        assert sent["blocks"][0]["type"] == "header"
        assert sent["blocks"][0]["text"]["text"] == "MG Status"
    print("  [PASS] test_webhook_send_blocks (3 fields)")
    return True


def test_webhook_error() -> bool:
    """Webhook 错误."""
    wh = SlackWebhook(webhook_url="https://hooks.slack.com/services/T/B/abc")
    mock_resp = MagicMock()
    mock_resp.status_code = 404
    mock_resp.text = "Not found"
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(wh.send("x"))
        assert r["ok"] is False
        assert r["error_code"] == 404
    print("  [PASS] test_webhook_error (404)")
    return True


# ============== Bot ==============

def test_bot_not_configured() -> bool:
    """Bot 未配置."""
    bot = SlackBot()
    assert bot.is_configured is False
    import asyncio
    r = asyncio.run(bot._call("chat.postMessage", channel="#x", text="x"))
    assert r["ok"] is False
    assert r["error_code"] == 401
    print("  [PASS] test_bot_not_configured (401)")
    return True


def test_bot_headers() -> bool:
    """Bot headers."""
    bot = SlackBot(bot_token="xoxb-fake-token")
    h = bot._headers()
    assert h["Authorization"] == "Bearer xoxb-fake-token"
    assert "charset=utf-8" in h["Content-Type"]
    print("  [PASS] test_bot_headers")
    return True


def test_bot_post_message() -> bool:
    """Bot 发消息."""
    bot = SlackBot(bot_token="xoxb-fake", default_channel="#general")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True, "ts": "1234567890.123", "channel": "C1"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.post_message(text="hello"))
        assert r["ok"] is True
        assert r["ts"] == "1234567890.123"
        assert r["channel"] == "C1"
    print("  [PASS] test_bot_post_message (ts=1234567890.123)")
    return True


def test_bot_post_no_channel() -> bool:
    """Bot 发消息 - 无 channel."""
    bot = SlackBot(bot_token="xoxb-fake")
    import asyncio
    r = asyncio.run(bot.post_message(text="x"))
    assert r["ok"] is False
    assert r.get("code") == 400 or r.get("error_code") == 400
    print("  [PASS] test_bot_post_no_channel (400)")
    return True


def test_bot_post_with_blocks() -> bool:
    """Bot 发消息 + blocks."""
    bot = SlackBot(bot_token="xoxb-fake", default_channel="#general")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True, "ts": "111", "channel": "C1"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        blocks = [
            HeaderBlock(text="Hello"),
            DividerBlock(),
            SectionBlock(text=TextBlock(text="World")),
        ]
        r = asyncio.run(bot.post_message(blocks=blocks))
        assert r["ok"] is True
        # 验证 blocks 在 data 中 (不是 json, 是 form)
        call_kwargs = mock_client.post.call_args.kwargs
        assert "blocks" in call_kwargs["data"]
    print("  [PASS] test_bot_post_with_blocks (3 blocks)")
    return True


def test_bot_update_message() -> bool:
    """Bot 更新消息."""
    bot = SlackBot(bot_token="xoxb-fake")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True, "ts": "111"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.update_message("C1", "111", text="updated"))
        assert r["ok"] is True
    print("  [PASS] test_bot_update_message")
    return True


def test_bot_delete_message() -> bool:
    """Bot 删除消息."""
    bot = SlackBot(bot_token="xoxb-fake")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.delete_message("C1", "111"))
        assert r["ok"] is True
    print("  [PASS] test_bot_delete_message")
    return True


def test_bot_list_channels() -> bool:
    """Bot 列频道."""
    bot = SlackBot(bot_token="xoxb-fake")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "ok": True,
        "channels": [
            {"id": "C1", "name": "general", "is_private": False},
            {"id": "C2", "name": "mg-ops", "is_private": True},
        ],
    }
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.list_conversations())
        assert r["ok"] is True
        assert len(r["channels"]) == 2
        assert r["channels"][1]["is_private"] is True
    print("  [PASS] test_bot_list_channels (2 ch)")
    return True


def test_bot_get_user() -> bool:
    """Bot 取用户."""
    bot = SlackBot(bot_token="xoxb-fake")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "ok": True,
        "user": {
            "id": "U1",
            "name": "zhangsan",
            "real_name": "张三",
            "profile": {"email": "zhangsan@example.com"},
        },
    }
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.get_user_info("U1"))
        assert r["ok"] is True
        assert r["real_name"] == "张三"
        assert r["email"] == "zhangsan@example.com"
    print("  [PASS] test_bot_get_user (U1)")
    return True


def test_bot_add_reaction() -> bool:
    """Bot 加 reaction."""
    bot = SlackBot(bot_token="xoxb-fake")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.add_reaction("C1", "111", "thumbsup"))
        assert r["ok"] is True
    print("  [PASS] test_bot_add_reaction")
    return True


# ============== Block Kit ==============

def test_text_block() -> bool:
    """TextBlock."""
    t = TextBlock(text="hello", type="plain_text")
    d = t.to_dict()
    assert d["type"] == "plain_text"
    assert d["text"] == "hello"
    assert d["emoji"] is True
    print("  [PASS] test_text_block")
    return True


def test_section_block_fields() -> bool:
    """SectionBlock with fields."""
    s = SectionBlock(fields=[
        TextBlock(text="*CPU*\n12%"),
        TextBlock(text="*MEM*\n8GB"),
    ])
    d = s.to_dict()
    assert d["type"] == "section"
    assert len(d["fields"]) == 2
    print("  [PASS] test_section_block_fields (2 fields)")
    return True


def test_actions_block() -> bool:
    """ActionsBlock."""
    a = ActionsBlock(elements=[
        ButtonElement(text="Approve", action_id="app", style="primary"),
        ButtonElement(text="Reject", action_id="rej", style="danger"),
        ButtonElement(text="View", url="https://mg.com"),
    ])
    d = a.to_dict()
    assert d["type"] == "actions"
    assert len(d["elements"]) == 3
    assert d["elements"][0]["style"] == "primary"
    assert d["elements"][2]["url"] == "https://mg.com"
    print("  [PASS] test_actions_block (3 buttons)")
    return True


def test_status_blocks_build() -> bool:
    """build_status_blocks."""
    blocks = SlackBot.build_status_blocks("Status", {"K1": "V1"}, footer="end")
    # header / divider / section / context
    assert len(blocks) == 4
    assert blocks[0].to_dict()["type"] == "header"
    assert blocks[1].to_dict()["type"] == "divider"
    assert blocks[2].to_dict()["type"] == "section"
    assert blocks[3].to_dict()["type"] == "context"
    print("  [PASS] test_status_blocks_build (4 blocks)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Slack 集成测试 (W6 D3)")
    print("=" * 60)
    tests = [
        test_webhook_not_configured,
        test_webhook_send_text,
        test_webhook_send_blocks,
        test_webhook_error,
        test_bot_not_configured,
        test_bot_headers,
        test_bot_post_message,
        test_bot_post_no_channel,
        test_bot_post_with_blocks,
        test_bot_update_message,
        test_bot_delete_message,
        test_bot_list_channels,
        test_bot_get_user,
        test_bot_add_reaction,
        test_text_block,
        test_section_block_fields,
        test_actions_block,
        test_status_blocks_build,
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
        print("[OK] All Slack tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
