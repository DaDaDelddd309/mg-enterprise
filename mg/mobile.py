"""MG 移动端接入 (W6 D5).

提供 iOS / Android / 通用 Web 端接入方案.

1. iOS - URL Scheme (快捷指令 / Safari)
2. Android - Intent + URL Scheme
3. 通用 - HTTP API (MG daemon 端点)
4. 桌面 - QR 码配对 (复用 W4 pairing)

W6 D5 范围:
    - iOS 端: URL scheme + 快捷指令动作定义
    - Android 端: Intent 模板 + 通知 listener 服务
    - HTTP API: 跟现有 daemon 整合 (W4 已有)
    - Web 端: 简易 React/PWA 入口模板
    - 配对: 跟 W4 pairing 共用

API 协议:
    - POST /v1/mobile/command  { "text": "..." }  -> { "reply": "...", "audio_url": "..." }
    - GET  /v1/mobile/status   -> { "online": true, "daemon": "MG" }
    - GET  /v1/mobile/pair     -> 6 位配对码
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import os
import secrets
import string
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.mobile")


class MobilePlatform(str, Enum):
    """移动平台."""
    IOS = "ios"
    ANDROID = "android"
    WEB = "web"
    DESKTOP = "desktop"


# ============== URL Schemes ==============

@dataclass
class IOSShortcut:
    """iOS 快捷指令动作定义.

    用户在 快捷指令 App 里:
        1. 选 "URL" 动作 -> 填 mg://run?text=...
        2. 选 "获取 URL 内容" -> Method POST, Body { text: "..." }
    """
    name: str = "MG"
    scheme: str = "mg"
    host: str = "run"
    icon_color: str = "#3498DB"  # 蓝色
    icon_glyph: str = "waveform"

    def build_url(self, text: str, token: str = "", session_id: str = "") -> str:
        """构造 URL scheme (GET)."""
        params = f"text={_url_quote(text)}"
        if token:
            params += f"&token={_url_quote(token)}"
        if session_id:
            params += f"&session={_url_quote(session_id)}"
        return f"{self.scheme}://{self.host}?{params}"

    def build_shortcut_xml(self) -> str:
        """生成可导入快捷指令的 actions 模板 (XML 描述)."""
        return f"""<!-- iOS 快捷指令: MG 语音命令
1. 创建 "听写文本" 动作
2. 创建 "URL" 动作, URL: {self.build_url("<听写结果>")}
3. 创建 "显示通知", Title: MG 回复, Body: 内容 -->
"""

    def build_applescript(self) -> str:
        """macOS 上用 AppleScript 调起 iOS 快捷指令."""
        return """tell application "Shortcuts Events"
    run shortcut "MG" with input "{text}"
end tell"""


@dataclass
class AndroidIntent:
    """Android Intent 模板.

    用 Tasker / Automate / MacroDroid 触发:
        Intent: mg.intent.action.RUN
        Extras: text=..., token=...
    """
    package: str = "com.mg.mobile"
    action: str = "mg.intent.action.RUN"
    category: str = "mg.intent.category.MG_COMMAND"

    def build_intent_uri(self, text: str, token: str = "") -> str:
        """构造 intent:// URI (浏览器/Tasker 都用)."""
        params = f"text={_url_quote(text)}"
        if token:
            params += f"#Intent;scheme=mg;action={self.action};category={self.category};S.text={_url_quote(text)};S.token={_url_quote(token)};end"
        else:
            params += f"#Intent;scheme=mg;action={self.action};S.text={_url_quote(text)};end"
        return f"intent://run?{params}"

    def build_tasker_profile(self) -> str:
        """Tasker 任务模板 (XML)."""
        return f"""<!-- Tasker 任务: MG 命令
Profile: 任何 Assist 触发
Task:
  1. Action: Send Intent [ Action:{self.action} Cat:{self.category} Extra:text:%VOICE Extra:token:*** ]
  2. Action: HTTP Request [ Method:POST URL:http://daemon.local/v1/mobile/command Data:text=%VOICE ]
-->"""


# ============== HTTP API (跟 daemon 整合) ==============

@dataclass
class MobileAPI:
    """MG daemon 端点 (移动端对接).

    端点:
        POST /v1/mobile/command  - 发命令
        GET  /v1/mobile/status   - 状态
        POST /v1/mobile/pair     - 配对
    """

    daemon_url: str = "http://127.0.0.1:8765"
    api_key: str = ""
    timeout: float = 30.0

    def __post_init__(self) -> None:
        if not self.daemon_url:
            self.daemon_url = os.environ.get("MG_DAEMON_URL", "http://127.0.0.1:8765")
        if not self.api_key:
            self.api_key = os.environ.get("MG_API_KEY", "")

    def build_command_url(self) -> str:
        return f"{self.daemon_url}/v1/mobile/command"

    def build_status_url(self) -> str:
        return f"{self.daemon_url}/v1/mobile/status"

    def build_pair_url(self) -> str:
        return f"{self.daemon_url}/v1/mobile/pair"

    def build_curl_command(self, text: str) -> str:
        """构造 curl 命令 (测试用)."""
        import json
        body = json.dumps({"text": text, "token": "${MG_TOKEN}"}, ensure_ascii=False)
        return f'curl -X POST -H "Content-Type: application/json" -d \'{body}\' {self.build_command_url()}'

    def build_webhook_payload(self, text: str, source: str = "ios") -> dict[str, Any]:
        """构造 webhook payload."""
        return {
            "text": text,
            "source": source,
            "timestamp_ms": int(time.time() * 1000),
        }


# ============== 配对 (复用 W4) ==============

@dataclass
class MobilePairingSession:
    """移动端配对会话.

    复用 mg.pairing 的逻辑, 这里只定义移动端数据格式.
    """
    device_id: str
    device_name: str
    platform: MobilePlatform
    pairing_code: str = ""
    paired_at_ms: int = 0
    expires_at_ms: int = 0
    api_key: str = ""

    def __post_init__(self) -> None:
        if not self.pairing_code:
            self.pairing_code = _gen_pairing_code()
        now = int(time.time() * 1000)
        if not self.paired_at_ms:
            self.paired_at_ms = now
        if not self.expires_at_ms:
            self.expires_at_ms = now + 5 * 60 * 1000  # 5 分钟
        if not self.api_key:
            self.api_key = secrets.token_urlsafe(24)

    @property
    def is_expired(self) -> bool:
        return int(time.time() * 1000) > self.expires_at_ms

    def confirm(self, code: str) -> bool:
        """用户输入配对码确认."""
        if self.is_expired:
            return False
        if code.strip().upper() != self.pairing_code:
            return False
        # 配对成功, 延长有效期
        self.expires_at_ms = int(time.time() * 1000) + 30 * 24 * 3600 * 1000  # 30 天
        return True

    def to_dict(self) -> dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "platform": self.platform.value,
            "pairing_code": self.pairing_code,
            "paired_at_ms": self.paired_at_ms,
            "expires_at_ms": self.expires_at_ms,
            "api_key": self.api_key,
        }


# ============== Web 端 PWA 占位 ==============

@dataclass
class WebPWA:
    """Web 端 PWA manifest 占位.

    实际生成 pwa-manifest.json + index.html 模板.
    """
    name: str = "MG"
    short_name: str = "MG"
    theme_color: str = "#3498DB"
    background_color: str = "#1a1a1a"
    start_url: str = "/"
    display: str = "standalone"
    icon_path: str = "/icon-192.png"

    def build_manifest(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "short_name": self.short_name,
            "theme_color": self.theme_color,
            "background_color": self.background_color,
            "start_url": self.start_url,
            "display": self.display,
            "icons": [
                {"src": self.icon_path, "sizes": "192x192", "type": "image/png"},
                {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
            ],
        }

    def build_index_html(self, api_url: str = "/v1/mobile") -> str:
        """生成简易 Web UI 模板."""
        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self.name}</title>
    <link rel="manifest" href="/manifest.json">
    <style>
        body {{ font-family: system-ui; background: {self.background_color}; color: #fff; margin: 0; padding: 1rem; }}
        h1 {{ color: {self.theme_color}; }}
        textarea {{ width: 100%; height: 100px; background: #2a2a2a; color: #fff; border: 1px solid #444; padding: .5rem; }}
        button {{ background: {self.theme_color}; color: #fff; border: 0; padding: .75rem 1.5rem; margin: .5rem .5rem .5rem 0; cursor: pointer; }}
        #log {{ white-space: pre-wrap; background: #2a2a2a; padding: 1rem; margin-top: 1rem; min-height: 100px; }}
    </style>
</head>
<body>
    <h1>{self.name}</h1>
    <textarea id="cmd" placeholder="输入 MG 命令..."></textarea>
    <div>
        <button onclick="sendCmd()">发送</button>
        <button onclick="startVoice()">语音</button>
    </div>
    <div id="log"></div>
    <script>
        const API = "{api_url}";
        const log = (m) => document.getElementById('log').textContent += m + "\\n";
        async function sendCmd() {{
            const text = document.getElementById('cmd').value;
            log("> " + text);
            const r = await fetch(API + "/command", {{
                method: "POST",
                headers: {{"Content-Type": "application/json"}},
                body: JSON.stringify({{text}}),
            }});
            const d = await r.json();
            log(d.reply || d.error);
        }}
        function startVoice() {{
            const r = new (window.SpeechRecognition || window.webkitSpeechRecognition)();
            r.lang = "zh-CN";
            r.onresult = (e) => {{
                document.getElementById('cmd').value = e.results[0][0].transcript;
                sendCmd();
            }};
            r.start();
            log("听写中...");
        }}
    </script>
</body>
</html>
"""


# ============== 工具 ==============

def _url_quote(s: str) -> str:
    """URL 编码 (避免 import urllib 在轻量路径)."""
    try:
        from urllib.parse import quote
        return quote(s, safe="")
    except Exception:
        return s.replace(" ", "%20").replace("&", "%26")


def _gen_pairing_code(n: int = 6) -> str:
    """生成 6 位大写字母+数字配对码."""
    alphabet = string.ascii_uppercase + string.digits
    # 排除易混字符: 0/O/1/I
    alphabet = alphabet.translate(str.maketrans("", "", "0O1I"))
    return "".join(secrets.choice(alphabet) for _ in range(n))


# ============== 设备发现 ==============

@dataclass
class DiscoveredDevice:
    """发现的设备 (LAN)."""
    device_id: str
    name: str
    platform: MobilePlatform
    host: str
    port: int
    version: str = ""
    last_seen_ms: int = 0

    def __post_init__(self) -> None:
        if not self.last_seen_ms:
            self.last_seen_ms = int(time.time() * 1000)

    def is_alive(self, timeout_ms: int = 30_000) -> bool:
        return int(time.time() * 1000) - self.last_seen_ms < timeout_ms


__all__ = [
    "MobilePlatform",
    "IOSShortcut",
    "AndroidIntent",
    "MobileAPI",
    "MobilePairingSession",
    "WebPWA",
    "DiscoveredDevice",
]
