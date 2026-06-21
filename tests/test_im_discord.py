"""Discord 集成测试 (W6 D2)."""
from __future__ import annotations

import sys
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, r"D:\MG_MGX")

from mg.im_discord import (
    ActionRow,
    ComponentButton,
    DiscordBot,
    DiscordWebhook,
    Embed,
    EmbedField,
)


# ============== Webhook ==============

def test_webhook_not_configured() -> bool:
    """Webhook 未配置."""
    wh = DiscordWebhook()
    assert wh.is_configured is False
    import asyncio
    r = asyncio.run(wh.send("hi"))
    assert r["ok"] is False
    assert r["error_code"] == 401
    print("  [PASS] test_webhook_not_configured (401)")
    return True


def test_webhook_send_text() -> bool:
    """Webhook 发文本."""
    wh = DiscordWebhook(webhook_url="https://discord.com/api/webhooks/123/abc")
    mock_resp = MagicMock()
    mock_resp.status_code = 204
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(wh.send(content="Hello MG"))
        assert r["ok"] is True
    print("  [PASS] test_webhook_send_text (204)")
    return True


def test_webhook_send_embed() -> bool:
    """Webhook 发 embed."""
    wh = DiscordWebhook(webhook_url="https://discord.com/api/webhooks/123/abc")
    mock_resp = MagicMock()
    mock_resp.status_code = 204
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        embed = Embed(title="MG Status", description="All systems GO")
        embed.add_field("CPU", "12%", inline=True)
        embed.add_field("MEM", "8GB", inline=True)
        embed.add_field("Uptime", "3d", inline=False)
        r = asyncio.run(wh.send(embeds=[embed]))
        assert r["ok"] is True
        # 验证 embed 在 payload 中
        call_args = mock_client.post.call_args
        sent = call_args.kwargs["json"]
        assert "embeds" in sent
        assert sent["embeds"][0]["title"] == "MG Status"
        assert len(sent["embeds"][0]["fields"]) == 3
    print("  [PASS] test_webhook_send_embed (3 fields)")
    return True


def test_webhook_send_with_buttons() -> bool:
    """Webhook 发 + 按钮."""
    wh = DiscordWebhook(webhook_url="https://discord.com/api/webhooks/123/abc")
    mock_resp = MagicMock()
    mock_resp.status_code = 204
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        row = ActionRow()
        row.add_button(ComponentButton(label="View", url="https://mg.com", style=5))
        row.add_button(ComponentButton(label="Run", custom_id="btn_run", style=1))
        r = asyncio.run(wh.send(content="Choose", components=[row]))
        assert r["ok"] is True
        sent = mock_client.post.call_args.kwargs["json"]
        assert "components" in sent
        assert sent["components"][0]["components"][1]["custom_id"] == "btn_run"
    print("  [PASS] test_webhook_send_with_buttons (2 buttons)")
    return True


def test_webhook_error_response() -> bool:
    """Webhook 错误响应."""
    wh = DiscordWebhook(webhook_url="https://discord.com/api/webhooks/123/abc")
    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.text = "Rate limited"
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(wh.send("x"))
        assert r["ok"] is False
        assert r["error_code"] == 429
    print("  [PASS] test_webhook_error_response (429)")
    return True


# ============== Bot ==============

def test_bot_not_configured() -> bool:
    """Bot 未配置."""
    bot = DiscordBot()
    assert bot.is_configured is False
    import asyncio
    r = asyncio.run(bot.send_message("ch_123", "x"))
    assert r["ok"] is False
    assert r["code"] == 401
    print("  [PASS] test_bot_not_configured (401)")
    return True


def test_bot_headers() -> bool:
    """Bot headers."""
    bot = DiscordBot(bot_token="my-secret-token")
    h = bot._headers()
    assert h["Authorization"] == "Bot my-secret-token"
    assert h["Content-Type"] == "application/json"
    print("  [PASS] test_bot_headers (Bot token)")
    return True


def test_bot_send_message() -> bool:
    """Bot 发消息."""
    bot = DiscordBot(bot_token="my-token")
    bot.application_id = "app_123"
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"id": "msg_999", "channel_id": "ch_1"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.send_message("ch_1", "hello"))
        assert r["ok"] is True
        assert r["message_id"] == "msg_999"
        assert r["channel_id"] == "ch_1"
    print("  [PASS] test_bot_send_message (msg_999)")
    return True


def test_bot_edit_message() -> bool:
    """Bot 编辑消息."""
    bot = DiscordBot(bot_token="my-token")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"id": "msg_999"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.patch.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.edit_message("ch_1", "msg_999", "edited!"))
        assert r["ok"] is True
    print("  [PASS] test_bot_edit_message")
    return True


def test_bot_delete_message() -> bool:
    """Bot 删除消息."""
    bot = DiscordBot(bot_token="my-token")
    mock_resp = MagicMock()
    mock_resp.status_code = 204
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.delete.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.delete_message("ch_1", "msg_999"))
        assert r["ok"] is True
    print("  [PASS] test_bot_delete_message (204)")
    return True


def test_bot_get_me() -> bool:
    """Bot get_me."""
    bot = DiscordBot(bot_token="my-token")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"id": "app_123", "username": "MG Bot"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.get_me())
        assert r["ok"] is True
        assert r["id"] == "app_123"
        assert bot.application_id == "app_123"  # 自动设置
    print("  [PASS] test_bot_get_me (auto-set app_id)")
    return True


def test_bot_register_slash() -> bool:
    """Bot 注册 slash command."""
    bot = DiscordBot(bot_token="my-token", guild_id="g_1")
    bot.application_id = "app_123"
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"id": "cmd_1"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.register_slash_command(
            name="status", description="Show MG status",
        ))
        assert r["ok"] is True
        assert r["command_id"] == "cmd_1"
        # 验证用的是 guild endpoint
        call_args = mock_client.post.call_args
        assert "/guilds/g_1/commands" in call_args.args[0]
    print("  [PASS] test_bot_register_slash (cmd_1)")
    return True


def test_embed_field_inline() -> bool:
    """Embed 字段 inline."""
    f = EmbedField(name="K", value="V", inline=True)
    d = f.to_dict()
    assert d["name"] == "K"
    assert d["value"] == "V"
    assert d["inline"] is True
    print("  [PASS] test_embed_field_inline")
    return True


def test_embed_full() -> bool:
    """Embed 全字段."""
    e = Embed(title="T", description="D", color=0xFF0000, url="https://mg.com")
    e.add_field("F1", "V1", inline=True)
    e.image_url = "https://img.com/1.png"
    e.thumbnail_url = "https://img.com/2.png"
    e.footer = "footer text"
    e.author = "MG"
    d = e.to_dict()
    assert d["title"] == "T"
    assert d["color"] == 0xFF0000
    assert d["url"] == "https://mg.com"
    assert d["image"]["url"] == "https://img.com/1.png"
    assert d["thumbnail"]["url"] == "https://img.com/2.png"
    assert d["footer"]["text"] == "footer text"
    assert d["author"]["name"] == "MG"
    assert len(d["fields"]) == 1
    print("  [PASS] test_embed_full (8 attrs)")
    return True


def test_button_link_style() -> bool:
    """按钮 link 风格 (style=5)."""
    b = ComponentButton(label="Click", url="https://x.com")
    d = b.to_dict()
    assert d["style"] == 5  # link
    assert d["url"] == "https://x.com"
    print("  [PASS] test_button_link_style (style=5)")
    return True


def test_action_row_5_buttons() -> bool:
    """ActionRow 5 按钮 (上限)."""
    row = ActionRow()
    for i in range(5):
        row.add_button(ComponentButton(label=f"B{i}", custom_id=f"cb{i}"))
    d = row.to_dict()
    assert d["type"] == 1
    assert len(d["components"]) == 5
    print("  [PASS] test_action_row_5_buttons")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Discord 集成测试 (W6 D2)")
    print("=" * 60)
    tests = [
        test_webhook_not_configured,
        test_webhook_send_text,
        test_webhook_send_embed,
        test_webhook_send_with_buttons,
        test_webhook_error_response,
        test_bot_not_configured,
        test_bot_headers,
        test_bot_send_message,
        test_bot_edit_message,
        test_bot_delete_message,
        test_bot_get_me,
        test_bot_register_slash,
        test_embed_field_inline,
        test_embed_full,
        test_button_link_style,
        test_action_row_5_buttons,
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
        print("[OK] All Discord tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
