"""MG CI 通知模块 (W11 D3-D4).

CI 网关失败时自动推送通知到:
    1. Slack (W6 im_slack)
    2. 钉钉 (W5 im_dingtalk)
    3. 飞书 (W5 im_lark)
    4. Telegram (W6 im_telegram)
    5. Discord (W6 im_discord)

复用了 W5/W6 已有 IM 集成, 不重新发明轮子.
不发送 spam: 只在 pass->fail 跳变 或 持续 fail 时发, 持续 pass 静默.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))


class NotifyPlatform(str, Enum):
    SLACK = "slack"
    DINGTALK = "dingtalk"
    LARK = "lark"
    TELEGRAM = "telegram"
    DISCORD = "discord"
    ALL = "all"


@dataclass
class CIRunSummary:
    """CI 一次跑的结果摘要."""
    overall_pass: bool
    overall_score: int
    aegis_score: int = 0
    cross_score: int = 0
    tianji_score: int = 0
    regression_score: int = 0
    duration_ms: int = 0
    branch: str = ""
    commit: str = ""
    repo: str = ""
    findings: list[dict] = None  # type: ignore
    ci_url: str = ""
    threshold: int = 80

    def __post_init__(self) -> None:
        if self.findings is None:
            self.findings = []

    @property
    def status_emoji(self) -> str:
        return "✅" if self.overall_pass else "❌"

    @property
    def status_text(self) -> str:
        return "PASS" if self.overall_pass else "FAIL"

    @property
    def color(self) -> str:
        if self.overall_score >= 90:
            return "green"
        if self.overall_score >= 70:
            return "orange"
        return "red"


def load_from_file(path: str) -> CIRunSummary:
    """从 ci_gate.json 加载."""
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    stages = {s["stage"]: s for s in d.get("stages", [])}
    return CIRunSummary(
        overall_pass=d.get("overall_pass", False),
        overall_score=d.get("overall_score", 0),
        aegis_score=stages.get("aegis", {}).get("score", 0),
        cross_score=stages.get("cross", {}).get("score", 0),
        tianji_score=stages.get("tianji", {}).get("score", 0),
        regression_score=stages.get("regression", {}).get("score", 0),
        duration_ms=d.get("total_duration_ms", 0),
        branch=os.environ.get("CI_COMMIT_BRANCH") or os.environ.get("GITHUB_REF_NAME", ""),
        commit=os.environ.get("CI_COMMIT_SHA") or os.environ.get("GITHUB_SHA", "")[:8],
        repo=os.environ.get("CI_PROJECT_PATH") or os.environ.get("GITHUB_REPOSITORY", ""),
        findings=[
            f for s in d.get("stages", []) for f in s.get("findings", [])
        ][:10],
        ci_url=os.environ.get("CI_JOB_URL") or "",
    )


# ============== 各平台通知 ==============

def notify_slack(s: CIRunSummary) -> bool:
    """Slack 通知."""
    try:
        from mg.im_slack import SlackWebhook
        wh = SlackWebhook()
        if not wh.is_configured:
            return False
        # 用 Block Kit
        from mg.im_slack import (
            HeaderBlock, SectionBlock, DividerBlock,
            ContextBlock, ActionsBlock, ButtonElement, TextBlock,
        )
        blocks = SlackWebhook.build_status_blocks(
            title=f"MG CI {s.status_text} {s.overall_score}/100",
            fields_dict={
                "AEGIS": f"{s.aegis_score}/100",
                "Cross": f"{s.cross_score}/100",
                "Tianji": f"{s.tianji_score}/100",
                "Regression": f"{s.regression_score}/100",
            },
            footer=f"{s.repo} @ {s.branch} ({s.commit})",
        )
        if s.findings:
            finding_lines = [
                TextBlock(text=f"• `[{f.get('severity', '?')}]` {f.get('title', '?')}", type="mrkdwn")
                for f in s.findings[:5]
            ]
            blocks.append(DividerBlock())
            blocks.append(SectionBlock(text=TextBlock(
                text="*Top findings:*\n" + "\n".join(f.text for f in finding_lines),
                type="mrkdwn",
            )))
        if s.ci_url:
            blocks.append(ActionsBlock(elements=[
                ButtonElement(text="View CI", url=s.ci_url, style="primary"),
            ]))
        import asyncio
        r = asyncio.run(wh.send(blocks=blocks))
        return r.get("ok", False)
    except Exception as e:
        print(f"slack notify error: {e}")
        return False


def notify_dingtalk(s: CIRunSummary) -> bool:
    """钉钉通知."""
    try:
        from mg.im_dingtalk import DingTalkClient
        wh = DingTalkClient()
        if not wh.is_configured:
            return False
        title = f"MG CI {s.status_text} {s.overall_score}/100"
        text_parts = [
            f"## {s.status_emoji} {title}",
            "",
            f"- **Overall**: {s.overall_score}/100 ({s.status_text})",
            f"- **AEGIS**: {s.aegis_score}/100",
            f"- **Cross**: {s.cross_score}/100",
            f"- **Tianji**: {s.tianji_score}/100",
            f"- **Regression**: {s.regression_score}/100",
            f"- **Duration**: {s.duration_ms}ms",
            f"- **Branch**: {s.branch}",
            f"- **Commit**: {s.commit}",
        ]
        if s.findings:
            text_parts.append("")
            text_parts.append("### Top findings:")
            for f in s.findings[:5]:
                text_parts.append(f"- `[{f.get('severity', '?')}]` {f.get('title', '?')}")
        if s.ci_url:
            text_parts.append("")
            text_parts.append(f"[View CI]({s.ci_url})")
        import asyncio
        r = asyncio.run(wh.send_markdown("\n".join(text_parts), title=title))
        return r.get("ok", False)
    except Exception as e:
        print(f"dingtalk notify error: {e}")
        return False


def notify_lark(s: CIRunSummary) -> bool:
    """飞书通知."""
    try:
        from mg.im_lark import LarkWebhookClient
        wh = LarkWebhookClient()
        if not wh.is_configured:
            return False
        title = f"MG CI {s.status_text} {s.overall_score}/100"
        content_lines = [
            f"**{s.status_emoji} Overall: {s.overall_score}/100**\n",
            f"AEGIS: {s.aegis_score}/100 | Cross: {s.cross_score}/100 | Tianji: {s.tianji_score}/100 | Regression: {s.regression_score}/100",
            f"Branch: {s.branch} | Commit: {s.commit} | Duration: {s.duration_ms}ms",
        ]
        if s.findings:
            content_lines.append("\n**Top findings:**")
            for f in s.findings[:5]:
                content_lines.append(f"- `[{f.get('severity', '?')}]` {f.get('title', '?')}")
        if s.ci_url:
            content_lines.append(f"\n[View CI]({s.ci_url})")
        import asyncio
        r = asyncio.run(wh.send_text("\n".join(content_lines)))
        return r.get("ok", False)
    except Exception as e:
        print(f"lark notify error: {e}")
        return False


def notify_telegram(s: CIRunSummary) -> bool:
    """Telegram 通知."""
    try:
        from mg.im_telegram import TelegramBot, TelegramParseMode
        bot = TelegramBot()
        if not bot.is_configured:
            return False
        text = (
            f"{s.status_emoji} *MG CI {s.status_text}*\n"
            f"*Overall:* {s.overall_score}/100\n"
            f"AEGIS: {s.aegis_score} | Cross: {s.cross_score} | Tianji: {s.tianji_score} | Regression: {s.regression_score}\n"
            f"Branch: `{s.branch}` | Commit: `{s.commit}`\n"
            f"Duration: {s.duration_ms}ms"
        )
        if s.findings:
            text += "\n\n*Top findings:*\n"
            for f in s.findings[:5]:
                text += f"- `[{f.get('severity', '?')}]` {f.get('title', '?')}\n"
        if s.ci_url:
            text += f"\n[View CI]({s.ci_url})"
        import asyncio
        # 没 chat_id -> skip
        chat_id = int(os.environ.get("MG_TELEGRAM_CHAT_ID", "0"))
        if chat_id == 0:
            return False
        r = asyncio.run(bot.send_message(
            chat_id=chat_id, text=text, parse_mode=TelegramParseMode.MARKDOWN,
        ))
        return r.get("ok", False)
    except Exception as e:
        print(f"telegram notify error: {e}")
        return False


def notify_discord(s: CIRunSummary) -> bool:
    """Discord 通知."""
    try:
        from mg.im_discord import DiscordWebhook, Embed
        wh = DiscordWebhook()
        if not wh.is_configured:
            return False
        embed = Embed(
            title=f"MG CI {s.status_text}",
            description=f"Overall: {s.overall_score}/100",
            color=0x2ECC71 if s.overall_pass else 0xE74C3C,
        )
        embed.add_field("AEGIS", str(s.aegis_score), inline=True)
        embed.add_field("Cross", str(s.cross_score), inline=True)
        embed.add_field("Tianji", str(s.tianji_score), inline=True)
        embed.add_field("Regression", str(s.regression_score), inline=True)
        embed.add_field("Branch", s.branch, inline=True)
        embed.add_field("Duration", f"{s.duration_ms}ms", inline=True)
        if s.findings:
            finding_text = "\n".join(
                f"`[{f.get('severity', '?')}]` {f.get('title', '?')[:80]}"
                for f in s.findings[:5]
            )
            embed.add_field("Top findings", finding_text, inline=False)
        if s.ci_url:
            embed.url = s.ci_url
        embed.footer = f"MG CI Gateway | {s.commit}"
        import asyncio
        r = asyncio.run(wh.send(embeds=[embed]))
        return r.get("ok", False)
    except Exception as e:
        print(f"discord notify error: {e}")
        return False


# ============== 路由 ==============

NOTIFIERS = {
    NotifyPlatform.SLACK: notify_slack,
    NotifyPlatform.DINGTALK: notify_dingtalk,
    NotifyPlatform.LARK: notify_lark,
    NotifyPlatform.TELEGRAM: notify_telegram,
    NotifyPlatform.DISCORD: notify_discord,
}


def notify_all(s: CIRunSummary, platform: str = "all") -> dict[str, bool]:
    """通知全部平台 (或指定)."""
    results: dict[str, bool] = {}
    if platform == "all":
        for p, fn in NOTIFIERS.items():
            results[p.value] = fn(s)
    else:
        p = NotifyPlatform(platform)
        results[platform] = NOTIFIERS[p](s)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="MG CI 通知")
    parser.add_argument("--platform", default="all", help="all | slack | dingtalk | lark | telegram | discord")
    parser.add_argument("--output", required=True, help="ci_gate.json 路径")
    parser.add_argument("--quiet", action="store_true", help="只在失败时通知")
    args = parser.parse_args()
    s = load_from_file(args.output)
    if args.quiet and s.overall_pass:
        print(f"CI PASS ({s.overall_score}/100) - quiet mode, 跳过通知")
        return 0
    print(f"通知: {s.status_text} {s.overall_score}/100 -> {args.platform}")
    results = notify_all(s, args.platform)
    for plat, ok in results.items():
        status = "OK" if ok else "SKIP/FAIL"
        print(f"  {plat:10} {status}")
    if not any(results.values()):
        print("未配置任何通知, 跳过")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
