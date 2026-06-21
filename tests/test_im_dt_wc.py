"""DingTalk + WeCom 集成测试 (W5 D4+D5)."""
from __future__ import annotations

import sys
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, r"D:\MG_MGX")

from mg.im_dingtalk import DingTalkClient, DingTalkMessageType
from mg.im_wecom import WeComClient, WeComMessageType


# ============================================================
# DingTalk
# ============================================================


def test_dt_not_configured() -> bool:
    """未配置."""
    c = DingTalkClient()
    assert c.is_configured is False
    import asyncio
    r = asyncio.run(c.send_text("hi"))
    assert r["success"] is False
    print("  [PASS] test_dt_not_configured")
    return True


def test_dt_sign() -> bool:
    """加签计算."""
    c = DingTalkClient(webhook_url="https://oapi.dingtalk.com/robot/send?access_token=x", secret="SECxxxx")
    sig = c._sign()
    assert "timestamp" in sig
    assert "sign" in sig
    assert sig["sign"]  # 非空
    print(f"  [PASS] test_dt_sign (ts={sig['timestamp']}, sign={sig['sign'][:10]}...)")
    return True


def test_dt_send_text() -> bool:
    """发文本."""
    c = DingTalkClient(webhook_url="https://oapi.dingtalk.com/robot/send?access_token=x")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 0, "errmsg": "ok"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_text("hello", at_mobiles=["13800138000"]))
        assert r["success"] is True
        # 验证 body 包含 at
        call_kwargs = mock_client.post.call_args.kwargs
        assert "at" in call_kwargs["json"]
        assert call_kwargs["json"]["at"]["atMobiles"] == ["13800138000"]
    print("  [PASS] test_dt_send_text (with @ mobile)")
    return True


def test_dt_send_markdown() -> bool:
    """发 markdown."""
    c = DingTalkClient(webhook_url="https://oapi.dingtalk.com/robot/send?access_token=x")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 0, "errmsg": "ok"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_markdown("Title", "# Hello\n**bold**"))
        assert r["success"] is True
    print("  [PASS] test_dt_send_markdown")
    return True


def test_dt_send_action_card() -> bool:
    """发 actionCard."""
    c = DingTalkClient(webhook_url="https://oapi.dingtalk.com/robot/send?access_token=x")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 0}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_action_card("t", "**content**", "Click", "https://x.com"))
        assert r["success"] is True
    print("  [PASS] test_dt_send_action_card")
    return True


def test_dt_send_link() -> bool:
    """发 link."""
    c = DingTalkClient(webhook_url="https://oapi.dingtalk.com/robot/send?access_token=x")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 0}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_link("t", "txt", "https://x.com"))
        assert r["success"] is True
    print("  [PASS] test_dt_send_link")
    return True


def test_dt_api_error() -> bool:
    """API 错误."""
    c = DingTalkClient(webhook_url="https://oapi.dingtalk.com/robot/send?access_token=x")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 310000, "errmsg": "invalid signature"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_text("x"))
        assert r["success"] is False
        assert r["code"] == 310000
    print("  [PASS] test_dt_api_error (310000)")
    return True


# ============================================================
# WeCom
# ============================================================


def test_wc_not_configured() -> bool:
    """未配置."""
    c = WeComClient()
    assert c.is_configured is False
    import asyncio
    r = asyncio.run(c.send_text("hi"))
    assert r["success"] is False
    print("  [PASS] test_wc_not_configured")
    return True


def test_wc_sign() -> bool:
    """加签计算."""
    c = WeComClient(webhook_url="https://qyapi.weixin.qq.com/...", key="mykey")
    sig = c._sign()
    assert "timestamp" in sig
    assert "sign" in sig
    # SHA1 输出: 40 字符 hex
    # 企业微信 sign 实际是 (key+ts+sha1) 整段 url-encoded
    assert len(sig["sign"]) > 20
    print(f"  [PASS] test_wc_sign (sign len={len(sig['sign'])})")
    return True


def test_wc_send_text() -> bool:
    """发文本."""
    c = WeComClient(webhook_url="https://qyapi.weixin.qq.com/...")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 0, "errmsg": "ok"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_text("hello", mentioned_list=["@all"]))
        assert r["success"] is True
        call_kwargs = mock_client.post.call_args.kwargs
        assert call_kwargs["json"]["text"]["mentioned_list"] == ["@all"]
    print("  [PASS] test_wc_send_text (with @all)")
    return True


def test_wc_send_markdown() -> bool:
    """发 markdown."""
    c = WeComClient(webhook_url="https://qyapi.weixin.qq.com/...")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 0}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_markdown("# Hi\n**bold**"))
        assert r["success"] is True
    print("  [PASS] test_wc_send_markdown")
    return True


def test_wc_send_news() -> bool:
    """发图文."""
    c = WeComClient(webhook_url="https://qyapi.weixin.qq.com/...")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 0}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_news([
            {"title": "News 1", "description": "d1", "url": "https://x.com", "picurl": ""},
        ]))
        assert r["success"] is True
    print("  [PASS] test_wc_send_news")
    return True


def test_wc_send_template_card() -> bool:
    """发模板卡片."""
    c = WeComClient(webhook_url="https://qyapi.weixin.qq.com/...")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 0}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_template_card(
            card_type="text_notice",
            main_title="MG-MGX Alert",
            main_desc="Deploy success",
            sub_title_text="Just now",
        ))
        assert r["success"] is True
    print("  [PASS] test_wc_send_template_card")
    return True


def test_wc_api_error() -> bool:
    """API 错误."""
    c = WeComClient(webhook_url="https://qyapi.weixin.qq.com/...")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"errcode": 40001, "errmsg": "invalid credential"}
    with patch("httpx.AsyncClient") as MockClient:
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        MockClient.return_value = mock_client
        import asyncio
        r = asyncio.run(c.send_text("x"))
        assert r["success"] is False
        assert r["code"] == 40001
    print("  [PASS] test_wc_api_error (40001)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("DingTalk + WeCom 集成测试 (W5 D4+D5)")
    print("=" * 60)
    tests = [
        test_dt_not_configured,
        test_dt_sign,
        test_dt_send_text,
        test_dt_send_markdown,
        test_dt_send_action_card,
        test_dt_send_link,
        test_dt_api_error,
        test_wc_not_configured,
        test_wc_sign,
        test_wc_send_text,
        test_wc_send_markdown,
        test_wc_send_news,
        test_wc_send_template_card,
        test_wc_api_error,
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
        print("[OK] All IM tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
