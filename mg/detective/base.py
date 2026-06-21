"""BaseDetective - 侦探模块抽象基类.

设计:
    - StealthLevel: 0=无隐身 / 1=基础 / 2=中等 / 3=深度隐身
    - StealthProfile: 完整隐身配置 (fingerprint + signal + proxy)
    - DetectionResult: 检测结果 (蜜罐/验证码/风控)
    - BaseDetective.execute(): 主入口
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

_log = get_logger(__name__)


# ==========================================================
# 枚举
# ==========================================================

class StealthLevel(int, Enum):
    """隐身等级."""
    NONE = 0
    BASIC = 1
    MEDIUM = 2
    DEEP = 3


class DetectionType(str, Enum):
    """检测类型."""
    NONE = "none"
    HONEYPOT = "honeypot"  # 蜜罐链接
    CAPTCHA = "captcha"  # 验证码
    RISK_CONTROL = "risk_control"  # 风控
    FINGERPRINT = "fingerprint"  # 指纹检测
    IP_BLOCK = "ip_block"  # IP 封锁
    RATE_LIMIT = "rate_limit"  # 速率限制


# ==========================================================
# 数据类
# ==========================================================

@dataclass
class StealthProfile:
    """隐身 profile.

    Attributes:
        level: 隐身等级
        user_agent: UA 字符串
        viewport: 视口 (width, height)
        timezone: 时区 (如 Asia/Shanghai)
        locale: 语言 (如 zh-CN)
        languages: 语言列表
        platform: 平台 (Win32/MacIntel/Linux x86_64)
        canvas_noise: 是否加 canvas 噪声
        webgl_vendor: WebGL vendor
        webgl_renderer: WebGL renderer
        webrtc_enabled: WebRTC 是否启用
        do_not_track: DNT header
    """
    level: StealthLevel = StealthLevel.BASIC
    user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    viewport: tuple[int, int] = (1920, 1080)
    timezone: str = "Asia/Shanghai"
    locale: str = "zh-CN"
    languages: list[str] = field(default_factory=lambda: ["zh-CN", "zh", "en"])
    platform: str = "Win32"
    canvas_noise: bool = True
    webgl_vendor: str = "Google Inc. (NVIDIA)"
    webgl_renderer: str = "ANGLE (NVIDIA, NVIDIA GeForce RTX 4060 Direct3D11 vs_5_0 ps_5_0)"
    webrtc_enabled: bool = False
    do_not_track: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level.value,
            "user_agent": self.user_agent,
            "viewport": list(self.viewport),
            "timezone": self.timezone,
            "locale": self.locale,
            "languages": self.languages,
            "platform": self.platform,
            "canvas_noise": self.canvas_noise,
            "webgl_vendor": self.webgl_vendor,
            "webgl_renderer": self.webgl_renderer,
            "webrtc_enabled": self.webrtc_enabled,
            "do_not_track": self.do_not_track,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StealthProfile":
        return cls(
            level=StealthLevel(data.get("level", 1)),
            user_agent=data.get("user_agent", cls.user_agent),
            viewport=tuple(data.get("viewport", [1920, 1080])),
            timezone=data.get("timezone", "Asia/Shanghai"),
            locale=data.get("locale", "zh-CN"),
            languages=data.get("languages", ["zh-CN", "zh", "en"]),
            platform=data.get("platform", "Win32"),
            canvas_noise=data.get("canvas_noise", True),
            webgl_vendor=data.get("webgl_vendor", cls.webgl_vendor),
            webgl_renderer=data.get("webgl_renderer", cls.webgl_renderer),
            webrtc_enabled=data.get("webrtc_enabled", False),
            do_not_track=data.get("do_not_track", False),
        )


@dataclass
class DetectionResult:
    """检测结果."""
    detected: bool
    detection_type: DetectionType
    confidence: float  # 0-1
    evidence: list[str] = field(default_factory=list)  # 证据
    suggested_action: str = ""  # 建议动作
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "detected": self.detected,
            "type": self.detection_type.value,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "suggested_action": self.suggested_action,
            "timestamp": self.timestamp.isoformat(),
        }


# ==========================================================
# 抽象基类
# ==========================================================

class BaseDetective(ABC):
    """侦探模块抽象基类.

    子类必须:
        1. 定义 name / description / version
        2. 实现 execute(inputs) -> dict
        可选:
            - 覆写 stealth_level
            - 提供 load_profile / save_profile
    """

    name: str = ""
    description: str = ""
    version: str = "1.0.0"
    stealth_level: StealthLevel = StealthLevel.BASIC

    def __init__(self, profile: Optional[StealthProfile] = None) -> None:
        if not self.name:
            raise ValueError(f"{self.__class__.__name__} must define name")
        self.profile = profile or StealthProfile(level=self.stealth_level)
        if not self.profile:
            self.profile = StealthProfile(level=self.stealth_level)

    @abstractmethod
    def execute(self, inputs: dict[str, Any]) -> dict[str, Any]:
        """子类主入口."""
        return {}

    def detect(self, page: Any) -> DetectionResult:
        """检测页面 (蜜罐/验证码/风控). 基类返回未检测."""
        return DetectionResult(
            detected=False,
            detection_type=DetectionType.NONE,
            confidence=0.0,
        )

    def is_safe(self, page: Any) -> bool:
        """检查页面是否安全 (无检测)."""
        r = self.detect(page)
        return not r.detected

    def apply_stealth(self, page: Any) -> None:
        """应用隐身 (注入 JS)."""
        if not page:
            return
        # Canvas noise
        if self.profile.canvas_noise:
            self._inject_canvas_noise(page)
        # WebGL 伪装
        if self.profile.webgl_vendor:
            self._inject_webgl_spoof(page)

    def _inject_canvas_noise(self, page: Any) -> None:
        """注入 canvas 噪声 (反指纹)."""
        try:
            page.add_init_script("""
                (() => {
                    const original = HTMLCanvasElement.prototype.toDataURL;
                    HTMLCanvasElement.prototype.toDataURL = function(...args) {
                        const ctx = this.getContext('2d');
                        if (ctx) {
                            const data = ctx.getImageData(0, 0, this.width, this.height);
                            for (let i = 0; i < data.data.length; i += 4) {
                                data.data[i] = data.data[i] ^ ((Math.random() * 2) | 0);
                            }
                            ctx.putImageData(data, 0, 0);
                        }
                        return original.apply(this, args);
                    };
                })();
            """)
        except Exception as e:
            _log.debug(f"Canvas noise injection failed: {e}")

    def _inject_webgl_spoof(self, page: Any) -> None:
        """注入 WebGL 伪装."""
        try:
            page.add_init_script(f"""
                (() => {{
                    const orig = WebGLRenderingContext.prototype.getParameter;
                    WebGLRenderingContext.prototype.getParameter = function(p) {{
                        if (p === 37445) return '{self.profile.webgl_vendor}';
                        if (p === 37446) return '{self.profile.webgl_renderer}';
                        return orig.call(this, p);
                    }};
                }})();
            """)
        except Exception as e:
            _log.debug(f"WebGL spoof injection failed: {e}")

    def save_profile(self, path: str | Path) -> None:
        """保存 profile 到 JSON."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(self.profile.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @classmethod
    def load_profile(cls, path: str | Path) -> StealthProfile:
        """从 JSON 加载 profile."""
        p = Path(path)
        if not p.exists():
            raise OperatorError(
                f"Profile not found: {p}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        data = json.loads(p.read_text(encoding="utf-8"))
        return StealthProfile.from_dict(data)


__all__ = [
    "BaseDetective",
    "StealthProfile",
    "StealthLevel",
    "DetectionResult",
    "DetectionType",
]
