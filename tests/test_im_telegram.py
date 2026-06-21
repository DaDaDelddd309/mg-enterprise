"""Telegram 集成测试 (W6 D1)."""
from __future__ import annotations

import sys
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, r"D:\MG_MGX")

from mg.im_telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    TelegramBot,
    TelegramParseMode,
)


def test_bot_not_configured() -> bool:
    """未配置 -> 失败."""
    bot = TelegramBot()
    assert bot.is_configured is False
    import asyncio
    r = asyncio.run(bot.send_message(123, "hi"))
    assert r["ok"] is False
    assert r["code"] == 401
    print("  [PASS] test_bot_not_configured (401)")
    return True


def test_bot_url() -> bool:
    """URL 构造."""
    bot = TelegramBot(bot_token="123:ABC")
    assert bot._url("getMe") == "https://api.telegram.org/bot123:ABC/getMe"
    print("  [PASS] test_bot_url")
    return True


def test_send_message_success() -> bool:
    """发消息成功."""
    bot = TelegramBot(bot_token="123:ABC")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "ok": True,
        "result": {"message_id": 100, "chat": {"id": 12345}},
    }
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.send_message(12345, "hello", parse_mode=TelegramParseMode.HTML))
        assert r["ok"] is True
        assert r["message_id"] == 100
        assert r["chat_id"] == 12345
    print("  [PASS] test_send_message_success (mid=100)")
    return True


def test_send_message_with_keyboard() -> bool:
    """发消息 + 键盘."""
    bot = TelegramBot(bot_token="123:ABC")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True, "result": {"message_id": 101}}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        kb = InlineKeyboardMarkup()
        kb.add_row(
            InlineKeyboardButton(text="Click", callback_data="cb1"),
            InlineKeyboardButton(text="Link", url="https://x.com"),
        )
        r = asyncio.run(bot.send_message(123, "msg", reply_markup=kb))
        assert r["ok"] is True
        # 验证 reply_markup
        call_kwargs = mock_client.post.call_args.kwargs
        assert "reply_markup" in call_kwargs["json"]
        assert "inline_keyboard" in call_kwargs["json"]["reply_markup"]
    print("  [PASS] test_send_message_with_keyboard (2 buttons)")
    return True


def test_send_message_api_error() -> bool:
    """API 错误 (400 bad request)."""
    bot = TelegramBot(bot_token="123:ABC")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": False, "error_code": 400, "description": "Bad Request: chat not found"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.send_message(-1, "x"))
        assert r["ok"] is False
        assert r["code"] == 400
        assert "chat not found" in r["error"]
    print("  [PASS] test_send_message_api_error (400)")
    return True


def test_set_webhook() -> bool:
    """设 webhook."""
    bot = TelegramBot(bot_token="123:ABC")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True, "result": True}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.set_webhook("https://example.com/hook", secret_token="secret"))
        assert r["ok"] is True
    print("  [PASS] test_set_webhook")
    return True


def test_get_updates_polling() -> bool:
    """Long polling."""
    bot = TelegramBot(bot_token="123:ABC")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "ok": True,
        "result": [
            {"update_id": 100, "message": {"text": "hi"}},
            {"update_id": 101, "message": {"text": "hello"}},
        ],
    }
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        updates = asyncio.run(bot.get_updates(timeout=5))
        assert len(updates) == 2
        assert bot.last_update_id == 101
    print(f"  [PASS] test_get_updates_polling (2 updates, last_id={bot.last_update_id})")
    return True


def test_set_my_commands() -> bool:
    """设命令."""
    bot = TelegramBot(bot_token="123:ABC")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True, "result": True}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.set_my_commands([
            {"command": "start", "description": "Start the bot"},
            {"command": "help", "description": "Show help"},
        ]))
        assert r["ok"] is True
    print("  [PASS] test_set_my_commands (2 cmds)")
    return True


def test_answer_callback_query() -> bool:
    """回应 callback."""
    bot = TelegramBot(bot_token="123:ABC")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True, "result": True}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(bot.answer_callback_query("cb_123", text="Got it!", show_alert=False))
        assert r["ok"] is True
    print("  [PASS] test_answer_callback_query")
    return True


def test_inline_keyboard_build() -> bool:
    """键盘构造."""
    kb = TelegramBot.build_help_keyboard()
    assert len(kb.buttons) == 2  # 2 行
    assert len(kb.buttons[0]) == 2  # 第一行 2 个按钮
    d = kb.to_dict()
    assert "inline_keyboard" in d
    assert d["inline_keyboard"][0][0]["text"] == "📚 Docs"
    print("  [PASS] test_inline_keyboard_build (2 rows, 4 buttons)")
    return True


def test_send_photo_file_not_found() -> bool:
    """发图片 - 文件不存在."""
    bot = TelegramBot(bot_token="123:ABC")
    import asyncio
    r = asyncio.run(bot.send_photo(123, "/nonexistent.jpg"))
    assert r["ok"] is False
    assert "not found" in r["error"]
    print("  [PASS] test_send_photo_file_not_found")
    return True


def test_send_photo_success() -> bool:
    """发图片成功."""
    import tempfile
    import os
    bot = TelegramBot(bot_token="123:ABC")
    # 创建临时文件
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        f.write(b"fake jpg content")
        tmp_path = f.name
    try:
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"ok": True, "result": {"message_id": 200}}
        with patch("httpx.AsyncClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_resp
            mock_client.__aenter__.return_value = mock_client
            mock_client.__aexit__.return_value = None
            MockClient.return_value = mock_client
            import asyncio
            r = asyncio.run(bot.send_photo(123, tmp_path, caption="test"))
            assert r["ok"] is True
            # 验证用了 multipart
            call_kwargs = mock_client.post.call_args
            assert "files" in call_kwargs.kwargs or len(call_kwargs.args) > 1
    finally:
        os.unlink(tmp_path)
    print("  [PASS] test_send_photo_success (multipart)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Telegram 集成测试 (W6 D1)")
    print("=" * 60)
    tests = [
        test_bot_not_configured,
        test_bot_url,
        test_send_message_success,
        test_send_message_with_keyboard,
        test_send_message_api_error,
        test_set_webhook,
        test_get_updates_polling,
        test_set_my_commands,
        test_answer_callback_query,
        test_inline_keyboard_build,
        test_send_photo_file_not_found,
        test_send_photo_success,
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
        print("[OK] All Telegram tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
