"""CaptchaSolver - 验证码识别.

支持:
    - 文字验证码 (OCR)
    - 图形验证码 (形状识别)
    - 滑动验证码 (缺口定位 + 轨迹生成)
    - 极验 / 腾讯 / 网易 等
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

_log = get_logger(__name__)


@dataclass
class CaptchaResult:
    """验证码结果."""
    captcha_type: str  # text/image/slider
    solution: str
    confidence: float
    extra: dict[str, Any]


class CaptchaSolver:
    """验证码识别器.

    设计:
        - text: OCR (tesseract/easyocr)
        - image: 简单图形识别 (颜色/形状)
        - slider: 缺口检测 (OpenCV) + 轨迹生成
    """

    def __init__(self) -> None:
        self._cv2: Any = None
        self._np: Any = None
        self._ocr_engine: Any = None
        self._load_deps()

    def _load_deps(self) -> None:
        try:
            import cv2  # type: ignore
            import numpy as np
            self._cv2 = cv2
            self._np = np
        except ImportError:
            pass

    def _load_ocr(self) -> None:
        if self._ocr_engine is not None:
            return
        try:
            import easyocr
            self._ocr_engine = ("easyocr", easyocr.Reader(["en"], gpu=False, verbose=False))
            return
        except ImportError:
            pass
        try:
            import pytesseract
            self._ocr_engine = ("tesseract", pytesseract)
        except ImportError:
            raise OperatorError(
                "OCR not available. Install: pip install easyocr (or pytesseract)",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )

    # ==========================================================
    # 文字验证码
    # ==========================================================

    def solve_text(self, image_path: str | Path) -> CaptchaResult:
        """识别文字验证码."""
        self._load_ocr()
        engine_name, engine = self._ocr_engine
        if engine_name == "easyocr":
            results = engine.readtext(str(image_path))
            text = "".join([r[1] for r in results]).strip()
            conf = float(sum(r[2] for r in results) / len(results)) if results else 0.0
        else:  # tesseract
            from PIL import Image
            text = engine.image_to_string(Image.open(image_path))
            text = text.strip()
            conf = 0.5  # tesseract 不返回 confidence
        return CaptchaResult(
            captcha_type="text",
            solution=text,
            confidence=conf,
            extra={"engine": engine_name},
        )

    # ==========================================================
    # 滑动验证码
    # ==========================================================

    def solve_slider(
        self,
        background: str | Path,
        slider: str | Path,
    ) -> CaptchaResult:
        """滑动验证码: 返回缺口 x 坐标 + 模拟轨迹."""
        if self._cv2 is None:
            raise OperatorError(
                "opencv not installed. Required for slider captcha",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )
        bg = self._cv2.imread(str(background))
        sl = self._cv2.imread(str(slider))
        if bg is None or sl is None:
            raise OperatorError(
                f"Cannot read images: bg={background}, slider={slider}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
            )
        # 模板匹配: 在 bg 中找 sl
        result = self._cv2.matchTemplate(bg, sl, self._cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = self._cv2.minMaxLoc(result)
        gap_x = int(max_loc[0])
        # 生成滑动轨迹 (贝塞尔)
        track = self._generate_slider_track(gap_x)
        return CaptchaResult(
            captcha_type="slider",
            solution=str(gap_x),
            confidence=float(max_val),
            extra={"track": track, "duration": 1.0},
        )

    def _generate_slider_track(self, distance: int, duration: float = 1.0) -> list[dict[str, float]]:
        """生成滑动轨迹 (含加速/减速/抖动)."""
        if distance < 5:
            return [{"x": 0, "y": 0, "t": 0.0}, {"x": distance, "y": 0, "t": duration}]
        steps = max(10, distance // 10)
        track: list[dict[str, float]] = []
        for i in range(steps + 1):
            t = i / steps
            # 加速 + 减速: ease-in-out
            eased = t * t * (3 - 2 * t)
            x = int(distance * eased)
            y = random.randint(-2, 2)
            track.append({"x": x, "y": y, "t": t * duration})
        return track

    # ==========================================================
    # 通用识别入口
    # ==========================================================

    def solve(
        self,
        image_path: str | Path,
        captcha_type: str = "auto",
    ) -> CaptchaResult:
        """自动识别验证码.

        Args:
            image_path: 图片路径
            captcha_type: text/image/slider/auto
        """
        if captcha_type == "auto":
            captcha_type = "text"  # 默认 OCR
        if captcha_type == "text":
            return self.solve_text(image_path)
        raise OperatorError(
            f"Unsupported captcha type: {captcha_type!r}",
            code=ErrorCode.WORKFLOW_INVALID_INPUT,
        )


__all__ = ["CaptchaSolver", "CaptchaResult"]
