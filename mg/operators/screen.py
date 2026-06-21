"""ScreenOperator - 截屏 + 区域截屏 + 像素级信息.

平台: win32 / darwin / linux
依赖:
    - pyautogui (跨平台截屏)
    - PIL (像素读取)

特性:
    - 自动保存截图到 outputs/screenshots/
    - 支持区域截屏 (region=(x, y, w, h))
    - 像素颜色读取
    - 截图尺寸探测
    - dry_run 模式 (不真截图, 只返回尺寸)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional

from mg import OUTPUTS_DIR
from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorContext, OperatorResult


class ScreenOperator(BaseOperator):
    """截屏操作员.

    能力:
        - full_screenshot(): 全屏截图
        - region_screenshot(x, y, w, h): 区域截图
        - get_screen_size(): 获取屏幕尺寸
        - get_pixel(x, y): 获取指定像素颜色
    """

    name = "screen"
    description = "截屏 / 区域截图 / 像素读取 (基于 pyautogui + PIL)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._screenshot_dir: Path = OUTPUTS_DIR / "screenshots"
        self._screenshot_dir.mkdir(parents=True, exist_ok=True)
        self._screen_size: Optional[tuple[int, int]] = None
        self._pyautogui: Any = None
        self._PIL: Any = None
        self._load_deps()

    def _load_deps(self) -> None:
        """懒加载依赖 (减少 import 时间)."""
        if self._pyautogui is None:
            try:
                import pyautogui
                self._pyautogui = pyautogui
            except ImportError as e:
                raise OperatorError(
                    "pyautogui not installed. Run: pip install pyautogui",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )
        if self._PIL is None:
            try:
                from PIL import Image
                self._PIL = Image
            except ImportError as e:
                raise OperatorError(
                    "Pillow not installed. Run: pip install Pillow",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )

    def get_screen_size(self) -> tuple[int, int]:
        """获取屏幕尺寸 (宽, 高)."""
        if self._screen_size is None:
            self._screen_size = self._pyautogui.size()
        return self._screen_size  # type: ignore[return-value]

    def validate_region(self, x: int, y: int, w: int, h: int) -> None:
        """验证区域合法 (在屏幕内, 非负)."""
        if x < 0 or y < 0 or w <= 0 or h <= 0:
            raise OperatorError(
                f"Invalid region: ({x}, {y}, {w}, {h}) - must be non-negative with positive size",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        sw, sh = self.get_screen_size()
        if x + w > sw or y + h > sh:
            raise OperatorError(
                f"Region ({x}, {y}, {w}, {h}) exceeds screen size ({sw}, {sh})",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )

    def full_screenshot(self, tag: str = "full") -> OperatorResult:
        """全屏截图."""
        sw, sh = self.get_screen_size()
        return self.region_screenshot(0, 0, sw, sh, tag=tag)

    def region_screenshot(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        tag: str = "region",
    ) -> OperatorResult:
        """区域截图.

        Args:
            x, y: 左上角
            w, h: 宽高
            tag: 文件名标记 (用于调试)

        Returns:
            OperatorResult(data={"path": Path, "size": (w, h), "mode": "RGB"})
        """
        self.validate_region(x, y, w, h)
        ts = int(time.time() * 1000)
        filename = f"{tag}_{ts}_{x}x{y}_{w}x{h}.png"
        path = self._screenshot_dir / filename

        img = self._pyautogui.screenshot(region=(x, y, w, h))
        img.save(str(path))

        return OperatorResult(
            success=True,
            data={
                "path": path,
                "size": (w, h),
                "mode": img.mode,
                "format": img.format or "PNG",
            },
            screenshot_path=path,
            operator=self.name,
        )

    def get_pixel(self, x: int, y: int) -> OperatorResult:
        """读取指定像素的 RGB 颜色.

        Args:
            x, y: 屏幕坐标

        Returns:
            OperatorResult(data={"r": int, "g": int, "b": int, "rgb": tuple})
        """
        sw, sh = self.get_screen_size()
        if not (0 <= x < sw and 0 <= y < sh):
            raise OperatorError(
                f"Pixel ({x}, {y}) out of screen ({sw}, {sh})",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )

        img = self._pyautogui.screenshot(region=(x, y, 1, 1))
        pixel = img.getpixel((0, 0))
        # RGB or RGBA
        if len(pixel) >= 3:
            r, g, b = pixel[0], pixel[1], pixel[2]
        else:
            r, g, b = pixel[0], pixel[0], pixel[0]

        return OperatorResult(
            success=True,
            data={"r": r, "g": g, "b": b, "rgb": (r, g, b), "x": x, "y": y},
            operator=self.name,
        )

    def screenshot(self, tag: str = "auto") -> Optional[Path]:
        """继承自 BaseOperator 的取证截图 (用 ScreenOperator 自身能力)."""
        try:
            result = self.full_screenshot(tag=tag)
            return result.data.get("path") if result.success else None
        except Exception:
            return None

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """统一入口 - 默认全屏截图."""
        return self.full_screenshot()


__all__ = ["ScreenOperator"]
