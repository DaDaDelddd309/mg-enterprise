"""CI 通知测试 (W11 D5)."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))

from scripts.notify import (
    CIRunSummary,
    NotifyPlatform,
    load_from_file,
    notify_all,
    notify_dingtalk,
    notify_discord,
    notify_lark,
    notify_slack,
    notify_telegram,
)


# ============== CIRunSummary ==============

def test_summary_pass() -> bool:
    """PASS summary."""
    s = CIRunSummary(overall_pass=True, overall_score=95)
    assert s.status_text == "PASS"
    assert s.color == "green"
    assert s.status_emoji  # 非空
    print(f"  [PASS] test_summary_pass (color={s.color})")
    return True


def test_summary_fail() -> bool:
    """FAIL summary."""
    s = CIRunSummary(overall_pass=False, overall_score=60)
    assert s.status_text == "FAIL"
    assert s.color == "red"
    assert s.status_emoji
    print(f"  [PASS] test_summary_fail (color={s.color})")
    return True


def test_summary_warn() -> bool:
    """WARN 70-89."""
    s = CIRunSummary(overall_pass=True, overall_score=80)
    assert s.color == "orange"
    print(f"  [PASS] test_summary_warn (color={s.color})")
    return True


# ============== Load from file ==============

def test_load_from_file() -> bool:
    """从 ci_gate.json 加载."""
    p = BASE / "outputs" / "qa_r3" / "ci_gate.json"
    if not p.exists():
        print("  [SKIP] test_load_from_file (ci_gate.json not found)")
        return True
    s = load_from_file(str(p))
    assert isinstance(s, CIRunSummary)
    assert s.overall_score > 0
    print(f"  [PASS] test_load_from_file (score={s.overall_score}, pass={s.overall_pass})")
    return True


# ============== Notifiers - 平台未配置 ==============

def test_notify_slack_no_config() -> bool:
    """Slack 未配置."""
    with patch("mg.im_slack.SlackWebhook") as MockWH:
        inst = MagicMock()
        inst.is_configured = False
        MockWH.return_value = inst
        s = CIRunSummary(overall_pass=False, overall_score=70)
        r = notify_slack(s)
        assert r is False
    print("  [PASS] test_notify_slack_no_config")
    return True


def test_notify_dingtalk_no_config() -> bool:
    """钉钉未配置."""
    with patch("mg.im_dingtalk.DingTalkClient") as MockWH:
        inst = MagicMock()
        inst.is_configured = False
        MockWH.return_value = inst
        s = CIRunSummary(overall_pass=False, overall_score=70)
        r = notify_dingtalk(s)
        assert r is False
    print("  [PASS] test_notify_dingtalk_no_config")
    return True


def test_notify_lark_no_config() -> bool:
    """飞书未配置."""
    with patch("mg.im_lark.LarkWebhookClient") as MockWH:
        inst = MagicMock()
        inst.is_configured = False
        MockWH.return_value = inst
        s = CIRunSummary(overall_pass=False, overall_score=70)
        r = notify_lark(s)
        assert r is False
    print("  [PASS] test_notify_lark_no_config")
    return True


def test_notify_telegram_no_config() -> bool:
    """Telegram 未配置."""
    with patch("mg.im_telegram.TelegramBot") as MockBot:
        inst = MagicMock()
        inst.is_configured = False
        MockBot.return_value = inst
        s = CIRunSummary(overall_pass=False, overall_score=70)
        r = notify_telegram(s)
        assert r is False
    print("  [PASS] test_notify_telegram_no_config")
    return True


def test_notify_discord_no_config() -> bool:
    """Discord 未配置."""
    with patch("mg.im_discord.DiscordWebhook") as MockWH:
        inst = MagicMock()
        inst.is_configured = False
        MockWH.return_value = inst
        s = CIRunSummary(overall_pass=False, overall_score=70)
        r = notify_discord(s)
        assert r is False
    print("  [PASS] test_notify_discord_no_config")
    return True


# ============== Notifiers - 成功发送 ==============

def test_notify_slack_success() -> bool:
    """Slack 发送成功."""
    with patch("mg.im_slack.SlackWebhook") as MockWH:
        inst = MagicMock()
        inst.is_configured = True
        # async send
        async def fake_send(**kwargs):
            return {"ok": True}
        inst.send = fake_send
        MockWH.return_value = inst
        s = CIRunSummary(overall_pass=True, overall_score=95, aegis_score=100)
        r = notify_slack(s)
        assert r is True
    print("  [PASS] test_notify_slack_success")
    return True


def test_notify_dingtalk_success() -> bool:
    """钉钉发送成功."""
    with patch("mg.im_dingtalk.DingTalkClient") as MockWH:
        inst = MagicMock()
        inst.is_configured = True
        async def fake_send(*args, **kwargs):
            return {"ok": True}
        inst.send_markdown = fake_send
        MockWH.return_value = inst
        s = CIRunSummary(overall_pass=True, overall_score=95)
        r = notify_dingtalk(s)
        assert r is True
    print("  [PASS] test_notify_dingtalk_success")
    return True


def test_notify_discord_with_findings() -> bool:
    """Discord + findings."""
    with patch("mg.im_discord.DiscordWebhook") as MockWH:
        inst = MagicMock()
        inst.is_configured = True
        async def fake_send(**kwargs):
            return {"ok": True}
        inst.send = fake_send
        MockWH.return_value = inst
        s = CIRunSummary(
            overall_pass=False, overall_score=70,
            findings=[
                {"severity": "high", "title": "test 1"},
                {"severity": "medium", "title": "test 2"},
            ],
        )
        r = notify_discord(s)
        assert r is True
    print("  [PASS] test_notify_discord_with_findings")
    return True


# ============== Routing ==============

def test_notify_all_platforms() -> bool:
    """通知全部平台 (5 个都跑, 全部未配置)."""
    s = CIRunSummary(overall_pass=False, overall_score=70)
    results = notify_all(s, "all")
    assert len(results) == 5
    assert all(r is False for r in results.values())
    print(f"  [PASS] test_notify_all_platforms ({len(results)} platforms)")
    return True


def test_notify_specific_platform() -> bool:
    """指定单个平台."""
    with patch("mg.im_slack.SlackWebhook") as MockWH:
        inst = MagicMock()
        inst.is_configured = True
        async def fake_send(**kwargs):
            return {"ok": True}
        inst.send = fake_send
        MockWH.return_value = inst
        s = CIRunSummary(overall_pass=True, overall_score=95)
        results = notify_all(s, "slack")
        assert "slack" in results
        assert results["slack"] is True
        assert len(results) == 1
    print("  [PASS] test_notify_specific_platform (slack)")
    return True


# ============== Platform enum ==============

def test_platform_enum() -> bool:
    """NotifyPlatform 枚举."""
    platforms = list(NotifyPlatform)
    assert len(platforms) == 6  # slack + dingtalk + lark + telegram + discord + all
    assert NotifyPlatform.ALL.value == "all"
    assert NotifyPlatform.SLACK.value == "slack"
    print(f"  [PASS] test_platform_enum ({len(platforms)} platforms)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("CI 通知测试 (W11 D5)")
    print("=" * 60)
    tests = [
        test_summary_pass,
        test_summary_fail,
        test_summary_warn,
        test_load_from_file,
        test_platform_enum,
        test_notify_slack_no_config,
        test_notify_dingtalk_no_config,
        test_notify_lark_no_config,
        test_notify_telegram_no_config,
        test_notify_discord_no_config,
        test_notify_slack_success,
        test_notify_dingtalk_success,
        test_notify_discord_with_findings,
        test_notify_all_platforms,
        test_notify_specific_platform,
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
        print("[OK] All CI Notify tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
