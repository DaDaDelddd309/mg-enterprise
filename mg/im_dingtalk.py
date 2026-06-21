"""MG 钉钉 (DingTalk) 集成 (W5 D4).

钉钉 Open API + 群机器人 - 跟 dingtalk-sdk 兼容, 零外部依赖.

API 范围:
    - 群机器人 (webhook): text / link / markdown / actionCard / feedCard
    - Open API: 发送工作通知 / 群消息
    - 加签验证 (HmacSHA256)
    - IP 白名单 (server 端)

设计原则:
    - 跟 Lark 接口一致 (3 个 client 通用调用模式)
    - 群机器人 简单 (webhook + sign)
    - Open API 需 AppKey/AppSecret
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import base64
import hashlib
import hmac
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

log = get_logger("mg.dingtalk")


class DingTalkMessageType(str, Enum):
    """钉钉消息类型."""
    TEXT = "text"
    LINK = "link"
    MARKDOWN = "markdown"
    ACTION_CARD = "actionCard"
    FEED_CARD = "feedCard"


@dataclass
class DingTalkClient:
    """钉钉群机器人客户端 (webhook)."""

    webhook_url: str = ""
    secret: str = ""  # 加签 secret (可选)

    def __post_init__(self) -> None:
        if not self.webhook_url:
            self.webhook_url = os.environ.get("MG_DINGTALK_WEBHOOK", "")
        if not self.secret:
            self.secret = os.environ.get("MG_DINGTALK_SECRET", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    def _sign(self) -> dict[str, str]:
        """加签 (HmacSHA256 + base64 + urlEncode)."""
        if not self.secret:
            return {}
        ts = str(round(time.time() * 1000))
        string_to_sign = f"{ts}\n{self.secret}"
        h = hmac.new(
            self.secret.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(h))
        return {"timestamp": ts, "sign": sign}

    async def send(
        self, msg_type: DingTalkMessageType, content: dict[str, Any],
        at_mobiles: Optional[list[str]] = None,
        at_all: bool = False,
    ) -> dict[str, Any]:
        """发消息."""
        if not self.is_configured:
            return {"success": False, "error": "DingTalk webhook not configured"}
        body: dict[str, Any] = {"msgtype": msg_type.value}
        body.update(content)
        if at_mobiles or at_all:
            body["at"] = {
                "atMobiles": at_mobiles or [],
                "isAtAll": at_all,
            }
        body.update(self._sign())
        if httpx is None:
            return {"success": False, "error": "httpx not installed"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(self.webhook_url, json=body)
            d = r.json()
            if d.get("errcode", 0) != 0:
                return {"success": False, "error": d.get("errmsg"), "code": d.get("errcode")}
            return {"success": True, "data": d}

    async def send_text(self, text: str, at_mobiles: Optional[list[str]] = None, at_all: bool = False) -> dict[str, Any]:
        return await self.send(
            DingTalkMessageType.TEXT, {"text": {"content": text}},
            at_mobiles=at_mobiles, at_all=at_all,
        )

    async def send_markdown(self, title: str, text: str, at_all: bool = False) -> dict[str, Any]:
        return await self.send(
            DingTalkMessageType.MARKDOWN,
            {"markdown": {"title": title, "text": text}},
            at_all=at_all,
        )

    async def send_action_card(
        self,
        title: str,
        text: str,
        single_title: str = "Read more",
        single_url: str = "https://example.com",
        btn_orientation: str = "0",
    ) -> dict[str, Any]:
        """发 actionCard (单按钮 / 多按钮)."""
        return await self.send(
            DingTalkMessageType.ACTION_CARD,
            {"actionCard": {
                "title": title,
                "text": text,
                "singleTitle": single_title,
                "singleURL": single_url,
                "btnOrientation": btn_orientation,
            }},
        )

    async def send_link(
        self, title: str, text: str, message_url: str, pic_url: str = "",
    ) -> dict[str, Any]:
        return await self.send(
            DingTalkMessageType.LINK,
            {"link": {
                "title": title, "text": text, "messageURL": message_url, "picURL": pic_url,
            }},
        )


@dataclass
class DingTalkOpenClient:
    """钉钉 Open API 客户端 (企业应用消息).

    配置 (从 env 读):
        MG_DINGTALK_APP_KEY
        MG_DINGTALK_APP_SECRET
        MG_DINGTALK_AGENT_ID
    """

    app_key: str = ""
    app_secret: str = ""
    agent_id: str = ""
    api_base: str = "https://oapi.dingtalk.com"
    timeout: float = 15.0
    _access_token: str = ""
    _token_expires: float = 0.0

    def __post_init__(self) -> None:
        if not self.app_key:
            self.app_key = os.environ.get("MG_DINGTALK_APP_KEY", "")
        if not self.app_secret:
            self.app_secret = os.environ.get("MG_DINGTALK_APP_SECRET", "")
        if not self.agent_id:
            self.agent_id = os.environ.get("MG_DINGTALK_AGENT_ID", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.app_key and self.app_secret and self.agent_id)

    async def _get_access_token(self) -> str:
        """获取 access_token (缓存 7000s)."""
        if self._access_token and time.time() < self._token_expires:
            return self._access_token
        if httpx is None:
            raise ImportError("httpx required")
        url = f"{self.api_base}/gettoken"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.get(url, params={
                "appkey": self.app_key, "appsecret": self.app_secret,
            })
            d = r.json()
            if d.get("errcode", 0) != 0:
                raise RuntimeError(f"DingTalk auth failed: {d}")
            self._access_token = d["access_token"]
            self._token_expires = time.time() + 7000
            return self._access_token

    async def send_corp_message(
        self,
        userid_list: list[str],
        content: str,
        msg_type: str = "text",
    ) -> dict[str, Any]:
        """发企业消息 (按 userid)."""
        if not self.is_configured:
            return {"success": False, "error": "DingTalk Open not configured"}
        try:
            token = await self._get_access_token()
        except Exception as e:
            return {"success": False, "error": f"auth: {e}"}
        url = f"{self.api_base}/topapi/message/corpconversation/asyncsend_v2"
        body = {
            "agent_id": self.agent_id,
            "userid_list": ",".join(userid_list),
            "msg": {
                "msgtype": msg_type,
                "text": {"content": content} if msg_type == "text" else {},
            },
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
    "DingTalkClient",
    "DingTalkOpenClient",
    "DingTalkMessageType",
]
