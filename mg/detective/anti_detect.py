"""AntiDetectEngine - 反检测引擎 (蜜罐/验证码/风控/TLS 指纹).

特性:
    - 蜜罐检测 (hidden links / invisible elements / display:none)
    - 验证码检测 (geetest slider / 文字 / 图形)
    - 风控页面检测 (滑块/二次验证/警告)
    - curl_cffi TLS 指纹伪装
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger
from mg.detective.base import (
    BaseDetective, DetectionResult, DetectionType, StealthLevel,
)

_log = get_logger(__name__)


class AntiDetectEngine(BaseDetective):
    """反检测引擎.

    使用方式:
        engine = AntiDetectEngine()
        result = engine.detect(page_html)
        if result.detected:
            ...
    """

    name = "anti_detect"
    description = "蜜罐/验证码/风控检测 + TLS 指纹伪装"
    version = "1.0.0"
    stealth_level = StealthLevel.MEDIUM

    # 蜜罐特征
    HONEYPOT_PATTERNS = [
        r'display:\s*none',
        r'visibility:\s*hidden',
        r'opacity:\s*0',
        r'position:\s*absolute;\s*left:\s*-\d+',
        r'<a[^>]+href="[^"]*(?:#|javascript:void|mailto:)"[^>]*>[^<]*</a>',
        r'<input[^>]+type="hidden"[^>]+value="[^"]+"',
    ]

    # 验证码特征
    CAPTCHA_PATTERNS = [
        r'geetest',
        r'gt-field',
        r'slider',
        r'captcha',
        r'verify',
        r'请完成验证',
        r'滑动验证',
        r'点击验证',
    ]

    # 风控特征
    RISK_PATTERNS = [
        r'访问频繁',
        r'请稍后再试',
        r'账号异常',
        r'风控',
        r'rate limit',
        r'too many requests',
        r'403 forbidden',
        r'被封禁',
    ]

    # ==========================================================
    # 检测
    # ==========================================================

    def execute(self, inputs: dict[str, Any]) -> dict[str, Any]:
        """主入口: 检测 + 报告."""
        html = inputs.get("html", "")
        if not html:
            raise OperatorError("html is required", code=ErrorCode.WORKFLOW_INVALID_INPUT)
        results = []
        # 蜜罐
        r1 = self.detect_honeypot(html)
        results.append(r1.to_dict())
        # 验证码
        r2 = self.detect_captcha(html)
        results.append(r2.to_dict())
        # 风控
        r3 = self.detect_risk_control(html)
        results.append(r3.to_dict())
        # 整体结论
        detected = any(r["detected"] for r in results)
        return {
            "detected": detected,
            "results": results,
        }

    def detect(self, page: Any) -> DetectionResult:
        """检测 (统一入口, 自动选类型)."""
        html = page if isinstance(page, str) else getattr(page, "content", lambda: "")()
        # 优先顺序: 风控 > 验证码 > 蜜罐
        r = self.detect_risk_control(html)
        if r.detected:
            return r
        r = self.detect_captcha(html)
        if r.detected:
            return r
        r = self.detect_honeypot(html)
        return r

    def detect_honeypot(self, html: str) -> DetectionResult:
        """检测蜜罐元素."""
        evidence: list[str] = []
        for pat in self.HONEYPOT_PATTERNS:
            matches = re.findall(pat, html, re.IGNORECASE)
            if matches:
                evidence.append(f"Pattern {pat!r}: {len(matches)} matches")
        # 蜜罐阈值: 多个隐藏元素
        detected = len(evidence) >= 2
        return DetectionResult(
            detected=detected,
            detection_type=DetectionType.HONEYPOT,
            confidence=min(len(evidence) / 4, 1.0),
            evidence=evidence,
            suggested_action="skip_hidden_links" if detected else "",
        )

    def detect_captcha(self, html: str) -> DetectionResult:
        """检测验证码."""
        evidence: list[str] = []
        for pat in self.CAPTCHA_PATTERNS:
            if re.search(pat, html, re.IGNORECASE):
                evidence.append(f"Pattern {pat!r} matched")
        detected = len(evidence) > 0
        return DetectionResult(
            detected=detected,
            detection_type=DetectionType.CAPTCHA,
            confidence=min(len(evidence) / 3, 1.0),
            evidence=evidence,
            suggested_action="solve_captcha" if detected else "",
        )

    def detect_risk_control(self, html: str) -> DetectionResult:
        """检测风控页面."""
        evidence: list[str] = []
        for pat in self.RISK_PATTERNS:
            if re.search(pat, html, re.IGNORECASE):
                evidence.append(f"Pattern {pat!r} matched")
        detected = len(evidence) > 0
        return DetectionResult(
            detected=detected,
            detection_type=DetectionType.RISK_CONTROL,
            confidence=min(len(evidence) / 3, 1.0),
            evidence=evidence,
            suggested_action="rotate_proxy_reduce_speed" if detected else "",
        )

    # ==========================================================
    # TLS 指纹伪装
    # ==========================================================

    def get_tls_client(self):
        """获取 TLS 指纹伪装客户端 (curl_cffi)."""
        try:
            from curl_cffi import requests
            return requests
        except ImportError:
            raise OperatorError(
                "curl_cffi not installed. Run: pip install curl_cffi",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )

    def get_with_tls(
        self,
        url: str,
        impersonate: str = "chrome120",
        **kwargs: Any,
    ):
        """使用 TLS 指纹伪装发送请求.

        Args:
            url: URL
            impersonate: 浏览器指纹 (chrome120/chrome119/safari17/...)
        """
        requests = self.get_tls_client()
        # R3 fix: 默认 30s timeout, 避免挂死
        kwargs.setdefault("timeout", 30)
        return requests.get(url, impersonate=impersonate, **kwargs)


__all__ = ["AntiDetectEngine"]
