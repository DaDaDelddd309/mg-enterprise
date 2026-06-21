"""MouseOperator - 鼠标操作员.

依赖: pyautogui (pip install pyautogui)
特性:
    - 移动 (绝对/相对/平滑)
    - 点击 (单/双/三/右/中)
    - 拖拽
    - 滚动
    - 位置查询
    - 安全模式 (fail-safe: 鼠标移到屏幕角落停止)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import time
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


class MouseOperator(BaseOperator):
    """鼠标操作员.

    能力:
        - 位置: get_position / size
        - 移动: move / move_rel / smooth_move
        - 点击: click / double_click / triple_click / right_click / middle_click
        - 拖拽: drag
        - 滚动: scroll
    """

    name = "mouse"
    description = "鼠标操作 (移动/点击/拖拽/滚动)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._pyautogui: Any = None
        self._load_deps()

    def _load_deps(self) -> None:
        """懒加载 pyautogui."""
        if self._pyautogui is None:
            try:
                import pyautogui
                # 关闭默认 3 秒暂停 (我们自己控制)
                pyautogui.PAUSE = 0.05
                # 启用 fail-safe (鼠标移到左上角中止)
                pyautogui.FAILSAFE = True
                self._pyautogui = pyautogui
            except ImportError as e:
                raise OperatorError(
                    "pyautogui not installed. Run: pip install pyautogui",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )

    # ==========================================================
    # 位置
    # ==========================================================

    def get_position(self) -> OperatorResult:
        """获取当前鼠标位置."""
        pos = self._pyautogui.position()
        return OperatorResult(
            success=True,
            data={"x": pos.x, "y": pos.y, "position": (pos.x, pos.y)},
            operator=self.name,
        )

    def size(self) -> OperatorResult:
        """获取屏幕尺寸."""
        s = self._pyautogui.size()
        return OperatorResult(
            success=True,
            data={"width": s.width, "height": s.height},
            operator=self.name,
        )

    def on_screen(self, x: int, y: int) -> OperatorResult:
        """检查坐标是否在屏幕内."""
        s = self._pyautogui.size()
        on = 0 <= x < s.width and 0 <= y < s.height
        return OperatorResult(
            success=True,
            data={"x": x, "y": y, "on_screen": on, "screen": (s.width, s.height)},
            operator=self.name,
        )

    # ==========================================================
    # 移动
    # ==========================================================

    def move(
        self,
        x: int,
        y: int,
        duration: float = 0.0,
    ) -> OperatorResult:
        """绝对移动."""
        self._validate_xy(x, y)
        self._pyautogui.moveTo(x, y, duration=duration)
        return OperatorResult(
            success=True,
            data={"x": x, "y": y, "duration": duration, "absolute": True},
            operator=self.name,
        )

    def move_rel(
        self,
        dx: int,
        dy: int,
        duration: float = 0.0,
    ) -> OperatorResult:
        """相对移动."""
        self._pyautogui.moveRel(dx, dy, duration=duration)
        return OperatorResult(
            success=True,
            data={"dx": dx, "dy": dy, "duration": duration, "absolute": False},
            operator=self.name,
        )

    def smooth_move(
        self,
        x: int,
        y: int,
        duration: float = 0.5,
        steps: int = 20,
    ) -> OperatorResult:
        """平滑移动 (tween, 模拟人)."""
        self._validate_xy(x, y)
        start = self._pyautogui.position()
        # 手写贝塞尔/线性插值
        import math
        path: list[tuple[int, int]] = []
        for i in range(steps + 1):
            t = i / steps
            # ease-in-out cubic
            eased = t * t * (3 - 2 * t)
            cx = int(start.x + (x - start.x) * eased)
            cy = int(start.y + (y - start.y) * eased)
            path.append((cx, cy))
        step_delay = duration / steps if steps else 0
        for px, py in path:
            self._pyautogui.moveTo(px, py, duration=0)
            time.sleep(step_delay)
        return OperatorResult(
            success=True,
            data={"x": x, "y": y, "steps": steps, "duration": duration, "path_len": len(path)},
            operator=self.name,
        )

    # ==========================================================
    # 点击
    # ==========================================================

    def click(
        self,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: str = "left",
        clicks: int = 1,
        interval: float = 0.0,
    ) -> OperatorResult:
        """点击 (默认当前位置)."""
        if x is not None and y is not None:
            self._validate_xy(x, y)
            self._pyautogui.click(x=x, y=y, button=button, clicks=clicks, interval=interval)
            pos = (x, y)
        else:
            self._pyautogui.click(button=button, clicks=clicks, interval=interval)
            cur = self._pyautogui.position()
            pos = (cur.x, cur.y)
        return OperatorResult(
            success=True,
            data={"x": pos[0], "y": pos[1], "button": button, "clicks": clicks},
            operator=self.name,
        )

    def double_click(self, x: int, y: int, button: str = "left") -> OperatorResult:
        """双击."""
        return self.click(x, y, button=button, clicks=2)

    def triple_click(self, x: int, y: int, button: str = "left") -> OperatorResult:
        """三击."""
        return self.click(x, y, button=button, clicks=3)

    def right_click(self, x: int, y: int) -> OperatorResult:
        """右键."""
        return self.click(x, y, button="right")

    def middle_click(self, x: int, y: int) -> OperatorResult:
        """中键."""
        return self.click(x, y, button="middle")

    # ==========================================================
    # 拖拽
    # ==========================================================

    def drag(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration: float = 0.5,
        button: str = "left",
    ) -> OperatorResult:
        """拖拽 (从 x1,y1 拖到 x2,y2)."""
        self._validate_xy(x1, y1)
        self._validate_xy(x2, y2)
        self._pyautogui.moveTo(x1, y1, duration=0)
        self._pyautogui.dragTo(x2, y2, duration=duration, button=button)
        return OperatorResult(
            success=True,
            data={
                "from": (x1, y1), "to": (x2, y2),
                "duration": duration, "button": button,
            },
            operator=self.name,
        )

    def drag_rel(
        self,
        x: int,
        y: int,
        dx: int,
        dy: int,
        duration: float = 0.5,
        button: str = "left",
    ) -> OperatorResult:
        """相对拖拽 (从当前位置拖 dx,dy)."""
        self._validate_xy(x, y)
        self._pyautogui.moveTo(x, y, duration=0)
        self._pyautogui.dragRel(dx, dy, duration=duration, button=button)
        return OperatorResult(
            success=True,
            data={
                "start": (x, y), "delta": (dx, dy),
                "duration": duration, "button": button,
            },
            operator=self.name,
        )

    # ==========================================================
    # 滚动
    # ==========================================================

    def scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None) -> OperatorResult:
        """滚动 (正数上滚, 负数下滚)."""
        if x is not None and y is not None:
            self._validate_xy(x, y)
            self._pyautogui.scroll(clicks, x=x, y=y)
        else:
            self._pyautogui.scroll(clicks)
        return OperatorResult(
            success=True,
            data={"clicks": clicks, "x": x, "y": y, "direction": "up" if clicks > 0 else "down"},
            operator=self.name,
        )

    def hscroll(self, clicks: int) -> OperatorResult:
        """水平滚动."""
        self._pyautogui.hscroll(clicks)
        return OperatorResult(
            success=True,
            data={"clicks": clicks, "direction": "right" if clicks > 0 else "left"},
            operator=self.name,
        )

    # ==========================================================
    # 内部
    # ==========================================================

    def _validate_xy(self, x: int, y: int) -> None:
        s = self._pyautogui.size()
        if not (0 <= x < s.width and 0 <= y < s.height):
            raise OperatorError(
                f"Coord out of screen: ({x},{y}) not in {s.width}x{s.height}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: get_position."""
        return self.get_position()


__all__ = ["MouseOperator"]
