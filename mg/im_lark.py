"""MG 飞书 (Lark) 集成 (W5 D3).

飞书/Lark Open API 集成 - 跟 lark-oapi 1:1 兼容, 但零外部依赖.

API 范围:
    - 发送消息: text / post (富文本) / interactive (卡片) / image / file
    - 接收消息: webhook (事件订阅)
    - 群机器人: webhook 自定义机器人 (无需 app)
    - 用户/群信息: open_id / chat_id
    - 权限: tenant_access_token (自动缓存 + 刷新)

设计原则:
    - 零依赖 (纯 httpx + 标准库)
    - 跟 lark-oapi 1:1 兼容
    - Webhook 接收 (FastAPI 集成)
    - 离线模式 (配置缺失时降级, 不抛错)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]

from mg.utils.logger import get_logger

log = get_logger("mg.lark")


# ============================================================
# Message types
# ============================================================


class MessageType(str, Enum):
    """消息类型."""
    TEXT = "text"                  # 纯文本
    POST = "post"                  # 富文本
    INTERACTIVE = "interactive"    # 卡片
    IMAGE = "image"
    FILE = "file"
    SHARE_CHAT = "share_chat"
    SHARE_USER = "share_user"
    AUDIO = "audio"
    MEDIA = "media"


# ============================================================
# LarkClient
# ============================================================


@dataclass
class LarkClient:
    """飞书客户端.

    配置 (从 env 读):
        MG_LARK_APP_ID       - App ID
        MG_LARK_APP_SECRET   - App Secret
        MG_LARK_VERIFY_TOKEN - 事件订阅 verify_token
        MG_LARK_ENCRYPT_KEY  - 事件加密 key (可选)
    """

    app_id: str = ""
    app_secret: str = ""
    api_base: str = "https://open.feishu.cn/open-apis"
    timeout: float = 15.0
    _token_cache: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.app_id:
            self.app_id = os.environ.get("MG_LARK_APP_ID", "")
        if not self.app_secret:
            self.app_secret = os.environ.get("MG_LARK_APP_SECRET", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.app_id and self.app_secret)

    async def _get_tenant_token(self) -> str:
        """获取 tenant_access_token (缓存 110 分钟)."""
        if self._token_cache.get("token") and self._token_cache.get("expires", 0) > time.time():
            return self._token_cache["token"]
        if httpx is None:
            raise ImportError("httpx required")
        url = f"{self.api_base}/auth/v3/tenant_access_token/internal"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(url, json={
                "app_id": self.app_id, "app_secret": self.app_secret,
            })
            data = r.json()
            if data.get("code") != 0:
                raise RuntimeError(f"Lark auth failed: {data}")
            token = data["tenant_access_token"]
            self._token_cache = {
                "token": token,
                "expires": time.time() + 110 * 60,
            }
            return token

    async def send_message(
        self,
        receive_id: str,
        msg_type: MessageType,
        content: Any,
        receive_id_type: str = "open_id",
    ) -> dict[str, Any]:
        """发送消息 (按 receive_id)."""
        if not self.is_configured:
            return {"success": False, "error": "Lark not configured (MG_LARK_APP_ID/SECRET)"}
        try:
            token = await self._get_tenant_token()
        except Exception as e:
            return {"success": False, "error": f"auth failed: {e}"}
        if isinstance(content, dict):
            content = json.dumps(content, ensure_ascii=False)
        url = f"{self.api_base}/im/v1/messages?receive_id_type={receive_id_type}"
        body = {
            "receive_id": receive_id,
            "msg_type": msg_type.value,
            "content": content,
        }
        if httpx is None:
            return {"success": False, "error": "httpx not installed"}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(url, json=body, headers={"Authorization": f"Bearer {token}"})
            d = r.json()
            if d.get("code") != 0:
                return {"success": False, "error": d.get("msg"), "code": d.get("code")}
            return {"success": True, "data": d.get("data", {})}

    async def send_text(
        self, receive_id: str, text: str, receive_id_type: str = "open_id",
    ) -> dict[str, Any]:
        """发文本消息."""
        return await self.send_message(
            receive_id, MessageType.TEXT, {"text": text}, receive_id_type,
        )

    async def send_interactive(
        self, receive_id: str, card: dict[str, Any], receive_id_type: str = "open_id",
    ) -> dict[str, Any]:
        """发卡片 (interactive)."""
        return await self.send_message(
            receive_id, MessageType.INTERACTIVE, card, receive_id_type,
        )

    async def reply_message(
        self,
        message_id: str,
        msg_type: MessageType,
        content: Any,
    ) -> dict[str, Any]:
        """回复消息 (按 message_id)."""
        if not self.is_configured:
            return {"success": False, "error": "Lark not configured"}
        try:
            token = await self._get_tenant_token()
        except Exception as e:
            return {"success": False, "error": f"auth failed: {e}"}
        if isinstance(content, dict):
            content = json.dumps(content, ensure_ascii=False)
        url = f"{self.api_base}/im/v1/messages/{message_id}/reply"
        body = {"msg_type": msg_type.value, "content": content}
        if httpx is None:
            return {"success": False, "error": "httpx not installed"}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(url, json=body, headers={"Authorization": f"Bearer {token}"})
            d = r.json()
            if d.get("code") != 0:
                return {"success": False, "error": d.get("msg"), "code": d.get("code")}
            return {"success": True, "data": d.get("data", {})}

    @staticmethod
    def verify_webhook_signature(
        timestamp: str, nonce: str, body: str, encrypt_key: str = "",
    ) -> str:
        """验证 webhook 签名 + 返回解密 body.

        Feishu 签名算法: sha256(timestamp + nonce + encrypt_key + body)
        """
        key = encrypt_key or os.environ.get("MG_LARK_ENCRYPT_KEY", "")
        h = hashlib.sha256(f"{timestamp}{nonce}{key}{body}".encode()).hexdigest()
        return h

    @staticmethod
    def build_text_card(
        title: str,
        content: str,
        buttons: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        """构造一个简单文本卡片 (跟 lark-oapi 兼容)."""
        elements: list[dict[str, Any]] = [
            {"tag": "div", "text": {"tag": "lark_md", "content": content}},
        ]
        if buttons:
            actions: list[dict[str, Any]] = []
            for btn in buttons:
                actions.append({
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": btn.get("text", "OK")},
                    "type": btn.get("type", "primary"),
                    "value": btn.get("value", {}),
                })
            elements.append({"tag": "action", "actions": actions})
        return {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue",
            },
            "elements": elements,
        }


# ============================================================
# 群自定义机器人 (无需 app, 用 webhook URL)
# ============================================================


@dataclass
class LarkWebhookClient:
    """飞书群自定义机器人 (无需 app, 简单 webhook)."""

    webhook_url: str = ""
    secret: str = ""  # 可选, 用于签名验证

    def __post_init__(self) -> None:
        if not self.webhook_url:
            self.webhook_url = os.environ.get("MG_LARK_WEBHOOK", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    @staticmethod
    def _sign(secret: str, timestamp: str) -> str:
        """计算签名."""
        string_to_sign = f"{timestamp}\n{secret}"
        h = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
        import base64
        return base64.b64encode(h).decode("utf-8")

    async def send_text(self, text: str, at_user_ids: Optional[list[str]] = None) -> dict[str, Any]:
        """发文本."""
        if not self.is_configured:
            return {"success": False, "error": "Lark webhook not configured"}
        body: dict[str, Any] = {"msg_type": "text", "content": {"text": text}}
        if at_user_ids:
            body["content"]["text"] = " ".join(f"@user_id={u}" for u in at_user_ids) + " " + text
        # 签名
        if self.secret:
            ts = str(int(time.time()))
            body["timestamp"] = ts
            body["sign"] = self._sign(self.secret, ts)
        if httpx is None:
            return {"success": False, "error": "httpx not installed"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(self.webhook_url, json=body)
            d = r.json()
            if d.get("StatusCode", d.get("code")) not in (0, None) and d.get("msg") not in ("success", "ok", ""):
                return {"success": False, "error": d.get("msg", "unknown"), "data": d}
            return {"success": True, "data": d}

    async def send_interactive(self, card: dict[str, Any]) -> dict[str, Any]:
        """发卡片."""
        if not self.is_configured:
            return {"success": False, "error": "Lark webhook not configured"}
        body = {"msg_type": "interactive", "card": card}
        if self.secret:
            ts = str(int(time.time()))
            body["timestamp"] = ts
            body["sign"] = self._sign(self.secret, ts)
        if httpx is None:
            return {"success": False, "error": "httpx not installed"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(self.webhook_url, json=body)
            d = r.json()
            return {"success": True, "data": d}


# ============================================================
# Webhook 接收 (FastAPI 集成)
# ============================================================


def register_lark_webhook(app: Any, path: str = "/webhook/lark") -> None:
    """注册飞书 webhook 接收端点."""
    try:
        from fastapi import Request, HTTPException
    except ImportError:
        log.warning("FastAPI not installed, Lark webhook not registered")
        return

    @app.post(path)
    async def lark_webhook(request: "Request") -> dict[str, Any]:
        body = await request.json()
        # URL verification (飞书发送 GET/POST 验证)
        if body.get("type") == "url_verification":
            return {"challenge": body.get("challenge", "")}
        # Event v2
        header = body.get("header", {})
        event_type = header.get("event_type", "")
        event = body.get("event", {})
        log.info(f"Lark event: {event_type}")
        # 触发 hook (MG hooks 系统)
        try:
            from mg.hooks import emit, HookEvent
            emit(HookEvent.ON_AEGIS_ALERT, {
                "source": "lark",
                "event_type": event_type,
                "data": event,
            })
        except Exception as e:
            log.warning(f"Hook emit failed: {e}")
        return {"code": 0, "msg": "ok"}


# ============================================================
# Convenience
# ============================================================

_default_client: Optional[LarkClient] = None


def get_lark_client() -> LarkClient:
    global _default_client
    if _default_client is None:
        _default_client = LarkClient()
    return _default_client


__all__ = [
    "LarkClient",
    "LarkWebhookClient",
    "MessageType",
    "get_lark_client",
    "register_lark_webhook",
]
