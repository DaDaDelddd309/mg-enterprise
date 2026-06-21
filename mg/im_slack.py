"""MG Slack 集成 (W6 D3).

Slack Incoming Webhook + Bot API (Web API method= 风格).

设计原则:
    - Webhook 方式 (Incoming Webhooks) - 单向
    - Bot 方式 (Bot User OAuth Token) - 双向
    - Block Kit 富文本支持
    - 跟 Telegram/Discord 同一套 Client 模式
    - 错误码统一

API 范围:
    - Webhook: chat.postMessage (用 chat.postMessage Web API)
    - Bot: chat.postMessage / chat.update / chat.delete / conversations.list
    - Block Kit: section / divider / actions / context / image / header
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Optional

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]

from mg.utils.logger import get_logger

log = get_logger("mg.slack")


# =================== Block Kit ===================

@dataclass
class TextBlock:
    """文本 (mrkdwn or plain_text)."""
    text: str
    type: str = "mrkdwn"  # or "plain_text"
    emoji: bool = True

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"type": self.type, "text": self.text}
        if self.type == "plain_text":
            d["emoji"] = self.emoji
        return d


@dataclass
class SectionBlock:
    """Section 块 (主内容)."""
    text: TextBlock = field(default_factory=lambda: TextBlock(""))
    fields: list[TextBlock] = field(default_factory=list)
    accessory: Optional[dict[str, Any]] = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"type": "section"}
        if self.text.text:
            d["text"] = self.text.to_dict()
        if self.fields:
            d["fields"] = [f.to_dict() for f in self.fields]
        if self.accessory:
            d["accessory"] = self.accessory
        return d


@dataclass
class DividerBlock:
    """分割线."""
    def to_dict(self) -> dict[str, Any]:
        return {"type": "divider"}


@dataclass
class HeaderBlock:
    """标题块 (plain_text only)."""
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "header",
            "text": {"type": "plain_text", "text": self.text, "emoji": True},
        }


@dataclass
class ContextBlock:
    """Context 块 (元信息)."""
    elements: list[TextBlock] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "context",
            "elements": [e.to_dict() for e in self.elements],
        }


@dataclass
class ButtonElement:
    """按钮 (用于 Actions block)."""
    text: str
    action_id: str = ""
    url: str = ""
    value: str = ""
    style: str = ""  # primary, danger
    emoji: bool = True

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "type": "button",
            "text": {"type": "plain_text", "text": self.text, "emoji": self.emoji},
        }
        if self.action_id:
            d["action_id"] = self.action_id
        if self.url:
            d["url"] = self.url
        if self.value:
            d["value"] = self.value
        if self.style:
            d["style"] = self.style
        return d


@dataclass
class ActionsBlock:
    """Actions 块 (按钮行)."""
    elements: list[ButtonElement] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "actions",
            "elements": [e.to_dict() for e in self.elements],
        }


# =================== 客户端 ===================

@dataclass
class SlackWebhook:
    """Slack Incoming Webhook (单向推送).

    配置:
        MG_SLACK_WEBHOOK_URL  - 在 Slack App -> Incoming Webhooks 启用后获得
    """
    webhook_url: str = ""
    timeout: float = 30.0
    default_channel: str = ""
    default_username: str = "MG Bot"
    default_icon_emoji: str = ":robot_face:"

    def __post_init__(self) -> None:
        if not self.webhook_url:
            self.webhook_url = os.environ.get("MG_SLACK_WEBHOOK_URL", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    async def send(
        self,
        text: str = "",
        blocks: Optional[list[Any]] = None,
        channel: str = "",
        username: str = "",
        icon_emoji: str = "",
    ) -> dict[str, Any]:
        """通过 Webhook 发消息."""
        if not self.is_configured:
            return {"ok": False, "error_code": 401, "description": "Webhook URL not configured"}
        if httpx is None:
            return {"ok": False, "error_code": 0, "description": "httpx not installed"}
        payload: dict[str, Any] = {"text": text}
        if blocks:
            payload["blocks"] = [b.to_dict() for b in blocks]
        if channel or self.default_channel:
            payload["channel"] = channel or self.default_channel
        if username or self.default_username:
            payload["username"] = username or self.default_username
        if icon_emoji or self.default_icon_emoji:
            payload["icon_emoji"] = icon_emoji or self.default_icon_emoji
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(self.webhook_url, json=payload)
                if r.status_code == 200 and r.text == "ok":
                    return {"ok": True}
                return {
                    "ok": False,
                    "error_code": r.status_code,
                    "description": r.text[:200],
                }
        except Exception as e:
            return {"ok": False, "error_code": -1, "description": str(e)}


@dataclass
class SlackBot:
    """Slack Bot (双向, 用 Web API).

    配置:
        MG_SLACK_BOT_TOKEN  - Bot User OAuth Token (xoxb-...)
        MG_SLACK_DEFAULT_CHANNEL - 默认频道 (#general)
    """
    bot_token: str = ""
    api_base: str = "https://slack.com/api"
    timeout: float = 30.0
    default_channel: str = ""

    def __post_init__(self) -> None:
        if not self.bot_token:
            self.bot_token = os.environ.get("MG_SLACK_BOT_TOKEN", "")
        if not self.default_channel:
            self.default_channel = os.environ.get("MG_SLACK_DEFAULT_CHANNEL", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.bot_token)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.bot_token}",
            "Content-Type": "application/json; charset=utf-8",
        }

    async def _call(self, method: str, **params: Any) -> dict[str, Any]:
        """调用 Slack Web API (POST form)."""
        if not self.is_configured:
            return {
                "ok": False,
                "error_code": 401,
                "code": 401,
                "description": "Bot token not configured",
            }
        if httpx is None:
            return {"ok": False, "error_code": 0, "description": "httpx not installed"}
        url = f"{self.api_base}/{method}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(url, headers=self._headers(), data=params)
                d = r.json()
                if not d.get("ok"):
                    return {
                        "ok": False,
                        "error_code": d.get("error", "unknown"),
                        "description": d.get("error_description") or d.get("error"),
                    }
                return d
        except Exception as e:
            return {"ok": False, "error_code": -1, "description": str(e)}

    # ============== 消息 ==============

    async def post_message(
        self,
        channel: str = "",
        text: str = "",
        blocks: Optional[list[Any]] = None,
        thread_ts: str = "",
        reply_broadcast: bool = False,
    ) -> dict[str, Any]:
        """发消息.

        channel: 频道名 (#general) 或 ID
        thread_ts: 线程时间戳, 回复用
        """
        ch = channel or self.default_channel
        if not ch:
            return {"ok": False, "error_code": 400, "description": "channel required"}
        params: dict[str, Any] = {"channel": ch, "text": text}
        if blocks:
            params["blocks"] = json.dumps([b.to_dict() for b in blocks])
        if thread_ts:
            params["thread_ts"] = thread_ts
            params["reply_broadcast"] = reply_broadcast
        d = await self._call("chat.postMessage", **params)
        if d.get("ok"):
            return {
                "ok": True,
                "ts": d.get("ts"),
                "channel": d.get("channel"),
            }
        return {
            "ok": False,
            "error": d.get("description"),
            "code": d.get("error_code", d.get("code")),
        }

    async def update_message(
        self,
        channel: str,
        ts: str,
        text: str = "",
        blocks: Optional[list[Any]] = None,
    ) -> dict[str, Any]:
        """更新消息."""
        params: dict[str, Any] = {"channel": channel, "ts": ts, "text": text}
        if blocks:
            params["blocks"] = json.dumps([b.to_dict() for b in blocks])
        d = await self._call("chat.update", **params)
        return {"ok": d.get("ok", False), "ts": d.get("ts") if d.get("ok") else None}

    async def delete_message(self, channel: str, ts: str) -> dict[str, Any]:
        """删除消息."""
        d = await self._call("chat.delete", channel=channel, ts=ts)
        return {"ok": d.get("ok", False)}

    # ============== Channel / User ==============

    async def list_conversations(self, limit: int = 100, types: str = "public_channel") -> dict[str, Any]:
        """列频道."""
        d = await self._call("conversations.list", limit=str(limit), types=types)
        if d.get("ok"):
            return {
                "ok": True,
                "channels": [
                    {
                        "id": c.get("id"),
                        "name": c.get("name"),
                        "is_private": c.get("is_private", False),
                    }
                    for c in d.get("channels", [])
                ],
            }
        return {"ok": False, "error": d.get("description")}

    async def get_user_info(self, user_id: str) -> dict[str, Any]:
        """取用户信息."""
        d = await self._call("users.info", user=user_id)
        if d.get("ok"):
            u = d.get("user", {})
            return {
                "ok": True,
                "id": u.get("id"),
                "name": u.get("name"),
                "real_name": u.get("real_name"),
                "email": u.get("profile", {}).get("email"),
            }
        return {"ok": False, "error": d.get("description")}

    async def add_reaction(self, channel: str, ts: str, name: str) -> dict[str, Any]:
        """加 reaction (:emoji: 不要带 :)."""
        d = await self._call("reactions.add", channel=channel, timestamp=ts, name=name)
        return {"ok": d.get("ok", False)}

    # ============== 工具 ==============

    @staticmethod
    def build_status_blocks(title: str, fields_dict: dict[str, str], footer: str = "") -> list[Any]:
        """快速构造状态消息 Block Kit."""
        blocks: list[Any] = []
        blocks.append(HeaderBlock(text=title))
        blocks.append(DividerBlock())
        # 用 section + 2-col fields
        field_blocks = [TextBlock(text=f"*{k}*\n{v}", type="mrkdwn") for k, v in fields_dict.items()]
        blocks.append(SectionBlock(fields=field_blocks))
        if footer:
            blocks.append(ContextBlock(elements=[TextBlock(text=footer, type="mrkdwn")]))
        return blocks


__all__ = [
    "SlackWebhook",
    "SlackBot",
    "TextBlock",
    "SectionBlock",
    "DividerBlock",
    "HeaderBlock",
    "ContextBlock",
    "ButtonElement",
    "ActionsBlock",
]
