"""FingerprintManager - 浏览器指纹池.

10+ 真实浏览器 profile 池 (UA + viewport + 时区 + 字体 等).
每次获取随机选一个,避免指纹被关联.
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
import json

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

_log = get_logger(__name__)


@dataclass
class BrowserProfile:
    """浏览器 profile."""
    name: str
    user_agent: str
    viewport: tuple[int, int]
    timezone: str
    locale: str
    languages: list[str]
    platform: str
    webgl_vendor: str
    webgl_renderer: str
    fonts: list[str] = field(default_factory=list)
    color_depth: int = 24
    device_scale_factor: float = 1.0
    mobile: bool = False
    touch: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "user_agent": self.user_agent,
            "viewport": list(self.viewport),
            "timezone": self.timezone,
            "locale": self.locale,
            "languages": self.languages,
            "platform": self.platform,
            "webgl_vendor": self.webgl_vendor,
            "webgl_renderer": self.webgl_renderer,
            "fonts": self.fonts,
            "color_depth": self.color_depth,
            "device_scale_factor": self.device_scale_factor,
            "mobile": self.mobile,
            "touch": self.touch,
        }


# 内置 10 个真实 profile 池
DEFAULT_PROFILES: list[BrowserProfile] = [
    BrowserProfile(
        name="Windows-Chrome-1",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        viewport=(1920, 1080), timezone="Asia/Shanghai", locale="zh-CN",
        languages=["zh-CN", "zh", "en"], platform="Win32",
        webgl_vendor="Google Inc. (NVIDIA)", webgl_renderer="ANGLE (NVIDIA, NVIDIA GeForce RTX 4060 Direct3D11 vs_5_0 ps_5_0)",
        fonts=["Microsoft YaHei", "微软雅黑", "SimSun", "宋体", "Arial", "Times New Roman"],
    ),
    BrowserProfile(
        name="Windows-Chrome-2",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        viewport=(1366, 768), timezone="Asia/Shanghai", locale="zh-CN",
        languages=["zh-CN", "zh", "en"], platform="Win32",
        webgl_vendor="Google Inc. (Intel)", webgl_renderer="ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0)",
        fonts=["Microsoft YaHei", "微软雅黑", "SimSun", "Arial"],
    ),
    BrowserProfile(
        name="Windows-Edge-1",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
        viewport=(1920, 1080), timezone="Asia/Shanghai", locale="zh-CN",
        languages=["zh-CN", "zh"], platform="Win32",
        webgl_vendor="Google Inc. (NVIDIA)", webgl_renderer="ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0)",
    ),
    BrowserProfile(
        name="Mac-Safari-1",
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15",
        viewport=(2560, 1600), timezone="Asia/Shanghai", locale="zh-CN",
        languages=["zh-CN", "zh-Hans", "en"], platform="MacIntel",
        webgl_vendor="Apple Inc.", webgl_renderer="Apple M1 Pro",
        fonts=["PingFang SC", "Hiragino Sans GB", "Arial", "Times"],
    ),
    BrowserProfile(
        name="Mac-Chrome-1",
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        viewport=(1440, 900), timezone="America/Los_Angeles", locale="en-US",
        languages=["en-US", "en"], platform="MacIntel",
        webgl_vendor="Apple Inc.", webgl_renderer="Apple M2",
    ),
    BrowserProfile(
        name="iPhone-Safari-1",
        user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Mobile/15E148 Safari/604.1",
        viewport=(390, 844), timezone="Asia/Shanghai", locale="zh-CN",
        languages=["zh-CN", "zh-Hans", "en"], platform="iPhone",
        webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        device_scale_factor=3.0, mobile=True, touch=True,
    ),
    BrowserProfile(
        name="Android-Chrome-1",
        user_agent="Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
        viewport=(412, 915), timezone="Asia/Shanghai", locale="zh-CN",
        languages=["zh-CN", "zh", "en"], platform="Linux armv81",
        webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 740",
        device_scale_factor=2.625, mobile=True, touch=True,
    ),
    BrowserProfile(
        name="Linux-Firefox-1",
        user_agent="Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0",
        viewport=(1920, 1080), timezone="Asia/Shanghai", locale="zh-CN",
        languages=["zh-CN", "zh", "en-US", "en"], platform="Linux x86_64",
        webgl_vendor="Mesa", webgl_renderer="Mesa DRI Intel(R) HD Graphics 4400 (HSW GT2)",
    ),
    BrowserProfile(
        name="Windows-Chrome-3",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        viewport=(2560, 1440), timezone="Asia/Hong_Kong", locale="zh-HK",
        languages=["zh-HK", "zh", "en"], platform="Win32",
        webgl_vendor="Google Inc. (NVIDIA)", webgl_renderer="ANGLE (NVIDIA, NVIDIA GeForce RTX 4070 Direct3D11 vs_5_0 ps_5_0)",
    ),
    BrowserProfile(
        name="Mac-Safari-2",
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Safari/605.1.15",
        viewport=(1680, 1050), timezone="America/New_York", locale="en-US",
        languages=["en-US", "en"], platform="MacIntel",
        webgl_vendor="Apple Inc.", webgl_renderer="Apple M1",
    ),
]


class FingerprintManager:
    """指纹管理器.

    职责:
        - 维护 profile 池 (默认 10 个, 可扩展)
        - 随机/顺序获取 profile
        - 持久化到 JSON
        - profile 轮换 (避免同一 profile 重复使用)
    """

    def __init__(self, profiles: Optional[list[BrowserProfile]] = None,
                 store_path: Optional[str | Path] = None) -> None:
        self.profiles = profiles or DEFAULT_PROFILES.copy()
        self.store_path = Path(store_path) if store_path else None
        self._used_indices: set[int] = set()
        if self.store_path and self.store_path.exists():
            self.load()

    def get_random(self) -> BrowserProfile:
        """随机获取一个 profile (避免重复)."""
        available = [i for i in range(len(self.profiles)) if i not in self._used_indices]
        if not available:
            # 全用过了, 重置
            self._used_indices.clear()
            available = list(range(len(self.profiles)))
        idx = random.choice(available)
        self._used_indices.add(idx)
        return self.profiles[idx]

    def get_by_name(self, name: str) -> Optional[BrowserProfile]:
        """按名获取."""
        for p in self.profiles:
            if p.name == name:
                return p
        return None

    def get(self, index: int) -> BrowserProfile:
        """按索引获取."""
        return self.profiles[index]

    def add(self, profile: BrowserProfile) -> None:
        """添加 profile."""
        self.profiles.append(profile)

    def list(self) -> list[dict[str, Any]]:
        """列出所有 profile."""
        return [p.to_dict() for p in self.profiles]

    def count(self) -> int:
        return len(self.profiles)

    def reset_usage(self) -> None:
        """重置使用记录."""
        self._used_indices.clear()

    def save(self) -> None:
        """保存到文件."""
        if not self.store_path:
            return
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(
            json.dumps(self.list(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load(self) -> None:
        """从文件加载."""
        if not self.store_path or not self.store_path.exists():
            return
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            self.profiles = [BrowserProfile(**d) for d in data]
        except Exception as e:
            _log.warning(f"Failed to load profiles: {e}")


__all__ = ["FingerprintManager", "BrowserProfile"]
