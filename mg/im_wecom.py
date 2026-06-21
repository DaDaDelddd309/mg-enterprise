"""企业微信 (WeCom) 集成 (W5 D5).

API 范围:
    - 群机器人 webhook: text / markdown / news / template_card
    - 应用消息: 文本 / markdown / 图片 / 图文 / 卡片
    - 加签验证 (SHA1)

设计原则: 跟 Lark / DingTalk 接口一致
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
import urllib.parse
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]

from mg.utils.logger import get_logger

log = get_logger("mg.wecom")


class WeComMessageType(str, Enum):
    """企业微信消息类型."""
    TEXT = "text"
    MARKDOWN = "markdown"
    NEWS = "news"
    TEMPLATE_CARD = "template_card"
    IMAGE = "image"
    FILE = "file"
    VOICE = "voice"
    VIDEO = "video"
    TEXT_CARD = "text_card"


@dataclass
class WeComClient:
    """企业微信群机器人客户端 (webhook)."""

    webhook_url: str = ""
    key: str = ""  # 可选 (URL 中也有)

    def __post_init__(self) -> None:
        if not self.webhook_url:
            self.webhook_url = os.environ.get("MG_WECOM_WEBHOOK", "")
        if not self.key:
            self.key = os.environ.get("MG_WECOM_KEY", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    def _sign(self) -> dict[str, str]:
        """加签 (SHA1, 企业微信规则)."""
        if not self.key:
            return {}
        ts = str(int(time.time()))
        # 1. 把 key + ts 拼起来
        # 2. URL encode
        # 3. SHA1
        # 4. 取前 3 段拼
        s = f"{ts}\n{self.key}"
        h = hashlib.sha1(s.encode("utf-8")).hexdigest()
        # 企业微信 sign 规则: 加密串 = key + ts + [encrypted]
        string_to_sign = f"{self.key}{ts}{h}"
        sign = urllib.parse.quote_plus(string_to_sign)
        return {"timestamp": ts, "sign": sign}

    async def send(
        self, msg_type: WeComMessageType, content: dict[str, Any],
    ) -> dict[str, Any]:
        """发消息."""
        if not self.is_configured:
            return {"success": False, "error": "WeCom webhook not configured"}
        body: dict[str, Any] = {"msgtype": msg_type.value}
        body.update(content)
        # 加签 (有 key 时)
        body.update(self._sign())
        if httpx is None:
            return {"success": False, "error": "httpx not installed"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(self.webhook_url, json=body)
            d = r.json()
            if d.get("errcode", 0) != 0:
                return {"success": False, "error": d.get("errmsg"), "code": d.get("errcode")}
            return {"success": True, "data": d}

    async def send_text(self, content: str, mentioned_list: Optional[list[str]] = None) -> dict[str, Any]:
        """发文本."""
        body: dict[str, Any] = {"text": {"content": content}}
        if mentioned_list:
            body["text"]["mentioned_list"] = mentioned_list
        return await self.send(WeComMessageType.TEXT, body)

    async def send_markdown(self, content: str) -> dict[str, Any]:
        """发 markdown."""
        return await self.send(
            WeComMessageType.MARKDOWN,
            {"markdown": {"content": content}},
        )

    async def send_news(
        self,
        articles: list[dict[str, str]],
    ) -> dict[str, Any]:
        """发图文 (news)."""
        return await self.send(
            WeComMessageType.NEWS,
            {"news": {"articles": articles}},
        )

    async def send_template_card(
        self,
        card_type: str = "text_notice",
        main_title: str = "",
        main_desc: str = "",
        emphasis_content: Optional[dict[str, Any]] = None,
        sub_title_text: str = "",
        card_action: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """发模板卡片."""
        card: dict[str, Any] = {
            "card_type": card_type,
            "source": {"icon_url": "", "desc": "MG-MGX"},
            "main_title": {"title": main_title, "desc": main_desc},
        }
        if emphasis_content:
            card["emphasis_content"] = emphasis_content
        if sub_title_text:
            card["sub_title_text"] = sub_title_text
        if card_action:
            card["card_action"] = card_action
        return await self.send(
            WeComMessageType.TEMPLATE_CARD,
            {"template_card": card},
        )


@dataclass
class WeComAppClient:
    """企业微信应用消息客户端 (按 CorpID + AgentID)."""

    corp_id: str = ""
    corp_secret: str = ""
    agent_id: str = ""
    api_base: str = "https://qyapi.weixin.qq.com/cgi-bin"
    timeout: float = 15.0
    _access_token: str = ""
    _token_expires: float = 0.0

    def __post_init__(self) -> None:
        if not self.corp_id:
            self.corp_id = os.environ.get("MG_WECOM_CORP_ID", "")
        if not self.corp_secret:
            self.corp_secret = os.environ.get("MG_WECOM_CORP_SECRET", "")
        if not self.agent_id:
            self.agent_id = os.environ.get("MG_WECOM_AGENT_ID", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.corp_id and self.corp_secret and self.agent_id)

    async def _get_access_token(self) -> str:
        """获取 access_token (缓存 7000s)."""
        if self._access_token and time.time() < self._token_expires:
            return self._access_token
        if httpx is None:
            raise ImportError("httpx required")
        url = f"{self.api_base}/gettoken"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.get(url, params={
                "corpid": self.corp_id, "corpsecret": self.corp_secret,
            })
            d = r.json()
            if d.get("errcode", 0) != 0:
                raise RuntimeError(f"WeCom auth failed: {d}")
            self._access_token = d["access_token"]
            self._token_expires = time.time() + 7000
            return self._access_token

    async def send_app_message(
        self,
        touser: str = "@all",
        content: str = "",
        msg_type: str = "text",
    ) -> dict[str, Any]:
        """发应用消息 (按 user)."""
        if not self.is_configured:
            return {"success": False, "error": "WeCom App not configured"}
        try:
            token = await self._get_access_token()
        except Exception as e:
            return {"success": False, "error": f"auth: {e}"}
        url = f"{self.api_base}/message/send"
        body = {
            "touser": touser,
            "msgtype": msg_type,
            "agentid": int(self.agent_id) if self.agent_id.isdigit() else 0,
            msg_type: {"content": content} if msg_type in ("text", "markdown") else {},
        }
        if httpx is None:
            return {"success": False, "error": "httpx not installed"}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(url, json=body, params={"access_token": token})
            d = r.json()
            if d.get("errcode", 0) != 0:
                return {"success": False, "error": d.get("errmsg"), "code": d.get("errcode")}
            return {"success": True, "data": d}


__all__ = [
    "WeComClient",
    "WeComAppClient",
    "WeComMessageType",
]
