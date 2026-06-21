"""MG Detective Module - 反爬 + 虚拟信号 + 指纹伪装.

架构:
    - BaseDetective: 抽象基类 (stealth profile + signal generation)
    - AntiDetectEngine: 检测 + 绕过 (蜜罐/验证码/风控)
    - FingerprintManager: 浏览器指纹池
    - VirtualSignalSimulator: 鼠标/键盘/滚动虚拟信号
    - CaptchaSolver: 验证码识别
    - ProxyPool: 代理池
    - WechatStealth: 微信专项隐身
"""

# noqa: A-G01 (god module by design)


from mg.detective.base import (
    BaseDetective,
    StealthProfile,
    StealthLevel,
    DetectionResult,
    DetectionType,
)
from mg.detective.fingerprint import FingerprintManager, BrowserProfile
from mg.detective.virtual_signal import VirtualSignalSimulator, MousePoint
from mg.detective.captcha import CaptchaSolver, CaptchaResult
from mg.detective.proxy import ProxyPool, ProxyInfo
from mg.detective.anti_detect import AntiDetectEngine
from mg.detective.wechat import WechatStealth

__all__ = [
    # 基类
    "BaseDetective",
    "StealthProfile",
    "StealthLevel",
    "DetectionResult",
    "DetectionType",
    # 指纹
    "FingerprintManager",
    "BrowserProfile",
    # 虚拟信号
    "VirtualSignalSimulator",
    "MousePoint",
    # 验证码
    "CaptchaSolver",
    "CaptchaResult",
    # 代理
    "ProxyPool",
    "ProxyInfo",
    # 反检测
    "AntiDetectEngine",
    # 微信专项
    "WechatStealth",
]
