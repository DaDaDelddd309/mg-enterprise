"""MG Discord 集成 (W6 D2).

Discord Bot API - 通过 Webhook + Bot Token 两种方式接入.

设计原则:
    - Webhook 方式 (零认证, 适合单向推送通知)
    - Bot Token 方式 (双向交互, 适合做助理)
    - 跟 Telegram 用同一套 Client 模式 (Lark/DT/WeCom 一致)
    - 支持 Embed (富卡片) + Components (按钮) + Slash commands
    - 错误码统一格式

API 范围:
    - Webhook: send 各种消息 + embed
    - Bot: send/edit/delete/get
    - Slash commands: register + handle
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]

from mg.utils.logger import get_logger

log = get_logger("mg.discord")


# =================== 数据结构 ===================

@dataclass
class EmbedField:
    """Embed 字段 (title-value)."""
    name: str
    value: str
    inline: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "value": self.value, "inline": self.inline}


@dataclass
class Embed:
    """Discord Embed (富卡片).

    字段: title / description / color / fields / image / thumbnail / footer
    """
    title: str = ""
    description: str = ""
    color: int = 0x3498DB  # 默认蓝色
    fields: list[EmbedField] = field(default_factory=list)
    image_url: str = ""
    thumbnail_url: str = ""
    footer: str = ""
    author: str = ""
    url: str = ""

    def add_field(self, name: str, value: str, inline: bool = False) -> "Embed":
        self.fields.append(EmbedField(name, value, inline))
        return self

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.title:
            d["title"] = self.title
        if self.description:
            d["description"] = self.description
        if self.color:
            d["color"] = self.color
        if self.url:
            d["url"] = self.url
        if self.author:
            d["author"] = {"name": self.author}
        if self.footer:
            d["footer"] = {"text": self.footer}
        if self.fields:
            d["fields"] = [f.to_dict() for f in self.fields]
        if self.image_url:
            d["image"] = {"url": self.image_url}
        if self.thumbnail_url:
            d["thumbnail"] = {"url": self.thumbnail_url}
        return d


@dataclass
class ComponentButton:
    """Discord 按钮 (Components v2)."""
    label: str
    custom_id: str = ""  # 用于 callback
    url: str = ""  # 用于链接按钮
    style: int = 1  # 1=primary, 2=secondary, 3=success, 4=danger, 5=link
    emoji: str = ""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"type": 2, "style": self.style, "label": self.label}
        if self.url:
            d["style"] = 5  # link
            d["url"] = self.url
        elif self.custom_id:
            d["custom_id"] = self.custom_id
        if self.emoji:
            d["emoji"] = {"name": self.emoji}
        return d


@dataclass
class ActionRow:
    """一行组件 (最多 5 个按钮)."""
    buttons: list[ComponentButton] = field(default_factory=list)

    def add_button(self, btn: ComponentButton) -> "ActionRow":
        self.buttons.append(btn)
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": 1,
            "components": [b.to_dict() for b in self.buttons],
        }


# =================== 客户端 ===================

@dataclass
class DiscordWebhook:
    """Discord Webhook (单向推送, 无需 bot).

    配置:
        MG_DISCORD_WEBHOOK_URL  - 在 Discord 频道设置 -> 集成 -> Webhooks 创建
    """
    webhook_url: str = ""
    timeout: float = 30.0
    default_username: str = "MG Bot"
    default_avatar: str = ""

    def __post_init__(self) -> None:
        if not self.webhook_url:
            self.webhook_url = os.environ.get("MG_DISCORD_WEBHOOK_URL", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    async def send(
        self,
        content: str = "",
        username: str = "",
        avatar_url: str = "",
        embeds: Optional[list[Embed]] = None,
        components: Optional[list[ActionRow]] = None,
        tts: bool = False,
    ) -> dict[str, Any]:
        """通过 Webhook 发消息."""
        if not self.is_configured:
            return {"ok": False, "error_code": 401, "description": "Webhook URL not configured"}
        if httpx is None:
            return {"ok": False, "error_code": 0, "description": "httpx not installed"}
        payload: dict[str, Any] = {
            "username": username or self.default_username,
            "content": content,
            "tts": tts,
        }
        if avatar_url or self.default_avatar:
            payload["avatar_url"] = avatar_url or self.default_avatar
        if embeds:
            payload["embeds"] = [e.to_dict() for e in embeds]
        if components:
            payload["components"] = [c.to_dict() for c in components]
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                # Discord Webhook 等待返回 204
                r = await client.post(self.webhook_url, json=payload)
                if r.status_code == 204:
                    return {"ok": True}
                # Webhook 还会返回 200 + 消息对象 (跟随了 wait=true)
                if r.status_code == 200:
                    try:
                        d = r.json()
                        return {"ok": True, "message_id": d.get("id")}
                    except Exception:
                        return {"ok": True}
                return {
                    "ok": False,
                    "error_code": r.status_code,
                    "description": r.text[:200],
                }
        except Exception as e:
            return {"ok": False, "error_code": -1, "description": str(e)}


@dataclass
class DiscordBot:
    """Discord Bot (双向交互, 需要 bot token).

    配置:
        MG_DISCORD_BOT_TOKEN  - 在 Discord Developer Portal 创建 bot
        MG_DISCORD_GUILD_ID   - 服务器 ID (用于 register slash commands)
    """
    bot_token: str = ""
    api_base: str = "https://discord.com/api/v10"
    timeout: float = 30.0
    guild_id: str = ""
    application_id: str = ""

    def __post_init__(self) -> None:
        if not self.bot_token:
            self.bot_token = os.environ.get("MG_DISCORD_BOT_TOKEN", "")
        if not self.guild_id:
            self.guild_id = os.environ.get("MG_DISCORD_GUILD_ID", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.bot_token)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bot {self.bot_token}",
            "Content-Type": "application/json",
        }

    async def _call(self, method: str, path: str, **params: Any) -> dict[str, Any]:
        if not self.is_configured:
            return {
                "ok": False,
                "error_code": 401,
                "code": 401,
                "description": "Bot token not configured",
            }
        if httpx is None:
            return {"ok": False, "error_code": 0, "description": "httpx not installed"}
        url = f"{self.api_base}{path}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                if method == "GET":
                    r = await client.get(url, headers=self._headers(), params=params)
                elif method == "POST":
                    r = await client.post(url, headers=self._headers(), json=params)
                elif method == "PUT":
                    r = await client.put(url, headers=self._headers(), json=params)
                elif method == "DELETE":
                    r = await client.delete(url, headers=self._headers(), params=params)
                elif method == "PATCH":
                    r = await client.patch(url, headers=self._headers(), json=params)
                else:
                    return {"ok": False, "description": f"Unknown method: {method}"}
                try:
                    d = r.json()
                except Exception:
                    d = {"raw": r.text}
                if r.status_code >= 400:
                    return {
                        "ok": False,
                        "error_code": r.status_code,
                        "description": d.get("message", r.text[:200]),
                    }
                return {"ok": True, "data": d}
        except Exception as e:
            return {"ok": False, "error_code": -1, "description": str(e)}

    # ============== 消息 ==============

    async def send_message(
        self,
        channel_id: str,
        content: str = "",
        embeds: Optional[list[Embed]] = None,
        components: Optional[list[ActionRow]] = None,
        reply_to: Optional[str] = None,
    ) -> dict[str, Any]:
        """发消息到频道."""
        payload: dict[str, Any] = {"content": content}
        if embeds:
            payload["embeds"] = [e.to_dict() for e in embeds]
        if components:
            payload["components"] = [c.to_dict() for c in components]
        if reply_to:
            payload["message_reference"] = {"message_id": reply_to}
        d = await self._call("POST", f"/channels/{channel_id}/messages", **payload)
        if d.get("ok"):
            msg = d.get("data", {})
            return {"ok": True, "message_id": msg.get("id"), "channel_id": msg.get("channel_id")}
        return {"ok": False, "error": d.get("description"), "code": d.get("error_code")}

    async def edit_message(
        self, channel_id: str, message_id: str, content: str = "",
        embeds: Optional[list[Embed]] = None,
    ) -> dict[str, Any]:
        """编辑消息."""
        payload: dict[str, Any] = {}
        if content:
            payload["content"] = content
        if embeds:
            payload["embeds"] = [e.to_dict() for e in embeds]
        d = await self._call("PATCH", f"/channels/{channel_id}/messages/{message_id}", **payload)
        return {"ok": d.get("ok", False), "error": d.get("description")}

    async def delete_message(self, channel_id: str, message_id: str) -> dict[str, Any]:
        """删除消息."""
        d = await self._call("DELETE", f"/channels/{channel_id}/messages/{message_id}")
        if d.get("ok") or d.get("error_code") == 204:
            return {"ok": True}
        return {"ok": False, "error": d.get("description")}

    # ============== Slash commands ==============

    async def register_slash_command(
        self,
        name: str,
        description: str,
        options: Optional[list[dict[str, Any]]] = None,
        guild_only: bool = True,
    ) -> dict[str, Any]:
        """注册 slash command.

        options 格式:
            [{"name": "user", "description": "user", "type": 6, "required": True}]
        """
        payload: dict[str, Any] = {"name": name, "description": description, "options": options or []}
        if guild_only and self.guild_id:
            path = f"/applications/{self.application_id}/guilds/{self.guild_id}/commands"
        else:
            path = f"/applications/{self.application_id}/commands"
        d = await self._call("POST", path, **payload)
        return {"ok": d.get("ok", False), "command_id": d.get("data", {}).get("id") if d.get("ok") else None}

    # ============== 信息 ==============

    async def get_me(self) -> dict[str, Any]:
        """获取当前 bot 信息."""
        d = await self._call("GET", "/users/@me")
        if d.get("ok"):
            data = d.get("data", {})
            # 自动设置 application_id
            if not self.application_id:
                self.application_id = data.get("id", "")
            return {"ok": True, "id": data.get("id"), "username": data.get("username")}
        return {"ok": False, "error": d.get("description")}

    async def create_reaction(self, channel_id: str, message_id: str, emoji: str) -> dict[str, Any]:
        """加 reaction."""
        emoji_encoded = emoji
        d = await self._call("PUT", f"/channels/{channel_id}/messages/{message_id}/reactions/{emoji_encoded}/@me")
        if d.get("ok") or d.get("error_code") == 204:
            return {"ok": True}
        return {"ok": False, "error": d.get("description")}


__all__ = [
    "DiscordWebhook",
    "DiscordBot",
    "Embed",
    "EmbedField",
    "ComponentButton",
    "ActionRow",
]
