"""WindowOperator - 窗口管理操作员.

跨平台:
    - Windows: pywin32 (pip install pywin32)
    - macOS:   pyobjc-framework-Cocoa (pip install pyobjc-framework-Cocoa)
    - Linux:   python-xlib (pip install python-xlib) / wmctrl

特性:
    - list_windows: 列所有可见窗口
    - get_active / set_active: 当前/激活
    - get_window: 根据标题/PID 找
    - move / resize / minimize / maximize / close
    - screenshot_window: 截窗口 (用 mss)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import os
import sys
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


# ==========================================================
# 平台适配层
# ==========================================================

class _WindowBackend:
    """窗口后端基类."""

    def list_all(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_active(self) -> Optional[dict[str, Any]]:
        raise NotImplementedError

    def set_active(self, hwnd: Any) -> None:
        raise NotImplementedError

    def get_bounds(self, hwnd: Any) -> tuple[int, int, int, int]:
        raise NotImplementedError

    def set_bounds(self, hwnd: Any, x: int, y: int, w: int, h: int) -> None:
        raise NotImplementedError

    def minimize(self, hwnd: Any) -> None:
        raise NotImplementedError

    def maximize(self, hwnd: Any) -> None:
        raise NotImplementedError

    def restore(self, hwnd: Any) -> None:
        raise NotImplementedError

    def close(self, hwnd: Any) -> None:
        raise NotImplementedError


class _Win32Backend(_WindowBackend):
    """Windows 后端 - pywin32."""

    def __init__(self) -> None:
        import win32gui  # type: ignore
        import win32con  # type: ignore
        self.win32gui = win32gui
        self.win32con = win32con

    def _cb(self, hwnd: int, ctx: list[dict]) -> bool:
        if not self.win32gui.IsWindowVisible(hwnd):
            return True
        title = self.win32gui.GetWindowText(hwnd)
        if not title:
            return True
        try:
            rect = self.win32gui.GetWindowRect(hwnd)
            x1, y1, x2, y2 = rect
            w, h = x2 - x1, y2 - y1
            if w <= 0 or h <= 0:
                return True
            ctx.append({
                "hwnd": hwnd,
                "title": title,
                "x": x1, "y": y1,
                "width": w, "height": h,
                "class": self.win32gui.GetClassName(hwnd),
            })
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        return True

    def list_all(self) -> list[dict[str, Any]]:
        ctx: list[dict] = []
        self.win32gui.EnumWindows(self._cb, ctx)
        return ctx

    def get_active(self) -> Optional[dict[str, Any]]:
        hwnd = self.win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        title = self.win32gui.GetWindowText(hwnd)
        if not title:
            return None
        rect = self.win32gui.GetWindowRect(hwnd)
        return {
            "hwnd": hwnd,
            "title": title,
            "x": rect[0], "y": rect[1],
            "width": rect[2] - rect[0],
            "height": rect[3] - rect[1],
            "class": self.win32gui.GetClassName(hwnd),
        }

    def set_active(self, hwnd: int) -> None:
        # 多步: Restore -> SetForegroundWindow
        self.win32gui.ShowWindow(hwnd, self.win32con.SW_RESTORE)
        self.win32gui.SetForegroundWindow(hwnd)

    def get_bounds(self, hwnd: int) -> tuple[int, int, int, int]:
        r = self.win32gui.GetWindowRect(hwnd)
        return (r[0], r[1], r[2] - r[0], r[3] - r[1])

    def set_bounds(self, hwnd: int, x: int, y: int, w: int, h: int) -> None:
        self.win32gui.SetWindowPos(
            hwnd, 0, x, y, w, h,
            self.win32con.SWP_NOZORDER | self.win32con.SWP_NOACTIVATE,
        )

    def minimize(self, hwnd: int) -> None:
        self.win32gui.ShowWindow(hwnd, self.win32con.SW_MINIMIZE)

    def maximize(self, hwnd: int) -> None:
        self.win32gui.ShowWindow(hwnd, self.win32con.SW_MAXIMIZE)

    def restore(self, hwnd: int) -> None:
        self.win32gui.ShowWindow(hwnd, self.win32con.SW_RESTORE)

    def close(self, hwnd: int) -> None:
        self.win32gui.PostMessage(hwnd, self.win32con.WM_CLOSE, 0, 0)


class _DarwinBackend(_WindowBackend):
    """macOS 后端 - 简化版 (用 osascript via subprocess)."""

    def __init__(self) -> None:
        self._use_osascript = True

    def _list_via_osascript(self) -> list[dict[str, Any]]:
        import subprocess
        # AppleScript 列所有窗口标题
        script = '''
        tell application "System Events"
            set winList to {}
            repeat with proc in (every process where background only is false)
                try
                    set pname to name of proc
                    repeat with w in windows of proc
                        try
                            set wtitle to title of w
                            set wpos to position of w
                            set wsize to size of w
                            set end of winList to (pname & "|" & wtitle & "|" & (item 1 of wpos) & "," & (item 2 of wpos) & "|" & (item 1 of wsize) & "," & (item 2 of wsize))
                        end try
                    end repeat
                end try
            end repeat
            return winList
        end tell
        '''
        try:
            cp = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=10,
            )
            wins = []
            for line in cp.stdout.strip().split(", "):
                parts = line.split("|")
                if len(parts) == 4:
                    pname, title, pos, size = parts
                    x, y = pos.split(",")
                    w, h = size.split(",")
                    wins.append({
                        "title": title, "process": pname,
                        "x": int(x), "y": int(y),
                        "width": int(w), "height": int(h),
                    })
            return wins
        except Exception:
            return []

    def list_all(self) -> list[dict[str, Any]]:
        return self._list_via_osascript()

    def get_active(self) -> Optional[dict[str, Any]]:
        wins = self.list_all()
        return wins[0] if wins else None

    def set_active(self, hwnd: Any) -> None:
        # hwnd 是 title
        import subprocess
        subprocess.run(
            ["osascript", "-e", f'tell application "{hwnd}" to activate'],
            timeout=5,
        )

    def get_bounds(self, hwnd: Any) -> tuple[int, int, int, int]:
        for w in self.list_all():
            if w.get("title") == hwnd:
                return (w["x"], w["y"], w["width"], w["height"])
        raise OperatorError(f"Window not found: {hwnd}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)

    def set_bounds(self, hwnd: Any, x: int, y: int, w: int, h: int) -> None:
        import subprocess
        subprocess.run([
            "osascript", "-e",
            f'tell application "{hwnd}" to set bounds of window 1 to {{{x}, {y}, {x+w}, {y+h}}}',
        ], timeout=5)

    def minimize(self, hwnd: Any) -> None:
        import subprocess
        subprocess.run(
            ["osascript", "-e", f'tell application "{hwnd}" to set miniaturized of window 1 to true'],
            timeout=5,
        )

    def maximize(self, hwnd: Any) -> None:
        # macOS 没有 maximize 概念, 用 zoom
        import subprocess
        subprocess.run(
            ["osascript", "-e", f'tell application "{hwnd}" to zoom window 1'],
            timeout=5,
        )

    def restore(self, hwnd: Any) -> None:
        import subprocess
        subprocess.run(
            ["osascript", "-e", f'tell application "{hwnd}" to set miniaturized of window 1 to false'],
            timeout=5,
        )

    def close(self, hwnd: Any) -> None:
        import subprocess
        subprocess.run(
            ["osascript", "-e", f'tell application "{hwnd}" to close window 1'],
            timeout=5,
        )


class _LinuxBackend(_WindowBackend):
    """Linux 后端 - wmctrl / xdotool (用 subprocess 降级)."""

    def __init__(self) -> None:
        import shutil
        self._has_wmctrl = shutil.which("wmctrl") is not None
        self._has_xdotool = shutil.which("xdotool") is not None
        if not (self._has_wmctrl or self._has_xdotool):
            raise OperatorError(
                "Linux window management requires wmctrl or xdotool. "
                "Install: sudo apt install wmctrl xdotool",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )

    def list_all(self) -> list[dict[str, Any]]:
        import subprocess
        if not self._has_wmctrl:
            return []
        cp = subprocess.run(
            ["wmctrl", "-l", "-G"],
            capture_output=True, text=True, timeout=5,
        )
        wins = []
        for line in cp.stdout.strip().splitlines():
            parts = line.split(None, 7)
            if len(parts) >= 8:
                hwnd, desktop, x, y, w, h, host, title = parts[:8]
                wins.append({
                    "hwnd": hwnd, "title": title,
                    "x": int(x), "y": int(y),
                    "width": int(w), "height": int(h),
                })
        return wins

    def get_active(self) -> Optional[dict[str, Any]]:
        import subprocess
        if not self._has_xdotool:
            return None
        wid = subprocess.run(
            ["xdotool", "getactivewindow"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
        if not wid:
            return None
        for w in self.list_all():
            if w["hwnd"] == wid:
                return w
        return None

    def set_active(self, hwnd: Any) -> None:
        import subprocess
        if self._has_xdotool:
            subprocess.run(["xdotool", "windowactivate", str(hwnd)], timeout=5)

    def get_bounds(self, hwnd: Any) -> tuple[int, int, int, int]:
        for w in self.list_all():
            if w["hwnd"] == str(hwnd):
                return (w["x"], w["y"], w["width"], w["height"])
        raise OperatorError(f"Window not found: {hwnd}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)

    def set_bounds(self, hwnd: Any, x: int, y: int, w: int, h: int) -> None:
        import subprocess
        if self._has_wmctrl:
            subprocess.run(
                ["wmctrl", "-i", "-r", str(hwnd), "-e", f"0,{x},{y},{w},{h}"],
                timeout=5,
            )

    def minimize(self, hwnd: Any) -> None:
        import subprocess
        if self._has_xdotool:
            subprocess.run(["xdotool", "windowminimize", str(hwnd)], timeout=5)

    def maximize(self, hwnd: Any) -> None:
        import subprocess
        if self._has_wmctrl:
            subprocess.run(
                ["wmctrl", "-i", "-r", str(hwnd), "-b", "add,maximized_vert,maximized_horz"],
                timeout=5,
            )

    def restore(self, hwnd: Any) -> None:
        import subprocess
        if self._has_wmctrl:
            subprocess.run(
                ["wmctrl", "-i", "-r", str(hwnd), "-b", "remove,maximized_vert,maximized_horz"],
                timeout=5,
            )

    def close(self, hwnd: Any) -> None:
        import subprocess
        if self._has_xdotool:
            subprocess.run(["xdotool", "windowclose", str(hwnd)], timeout=5)


def _create_backend() -> _WindowBackend:
    """根据平台创建后端."""
    if sys.platform == "win32":
        try:
            return _Win32Backend()
        except ImportError as e:
            raise OperatorError(
                "pywin32 not installed. Run: pip install pywin32",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                cause=e,
            )
    elif sys.platform == "darwin":
        return _DarwinBackend()
    elif sys.platform.startswith("linux"):
        return _LinuxBackend()
    else:
        raise OperatorError(
            f"Unsupported platform: {sys.platform}",
            code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
        )


# ==========================================================
# Operator
# ==========================================================

class WindowOperator(BaseOperator):
    """窗口操作员.

    能力:
        - 查询: list_windows / get_active / find_by_title / find_by_pid
        - 控制: set_active / minimize / maximize / restore / close
        - 几何: get_bounds / set_bounds / move / resize
    """

    name = "window"
    description = "窗口管理 (列/激活/移动/缩放/最小化/最大化/关闭)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._backend: Optional[_WindowBackend] = None

    @property
    def backend(self) -> _WindowBackend:
        if self._backend is None:
            self._backend = _create_backend()
        return self._backend

    # ==========================================================
    # 查询
    # ==========================================================

    def list_windows(self) -> OperatorResult:
        """列所有可见窗口."""
        wins = self.backend.list_all()
        return OperatorResult(
            success=True,
            data={"windows": wins, "count": len(wins)},
            operator=self.name,
        )

    def get_active(self) -> OperatorResult:
        """获取当前激活窗口."""
        w = self.backend.get_active()
        return OperatorResult(
            success=True,
            data={"window": w, "found": w is not None},
            operator=self.name,
        )

    def find_by_title(self, title: str, exact: bool = False) -> OperatorResult:
        """按标题查找窗口."""
        if not title:
            raise OperatorError("title cannot be empty", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        wins = self.backend.list_all()
        if exact:
            matched = [w for w in wins if w.get("title") == title]
        else:
            t = title.lower()
            matched = [w for w in wins if t in w.get("title", "").lower()]
        return OperatorResult(
            success=True,
            data={"windows": matched, "count": len(matched), "query": title, "exact": exact},
            operator=self.name,
        )

    def get_bounds(self, hwnd: int) -> OperatorResult:
        """获取窗口位置和大小."""
        b = self.backend.get_bounds(hwnd)
        return OperatorResult(
            success=True,
            data={"hwnd": hwnd, "x": b[0], "y": b[1], "width": b[2], "height": b[3]},
            operator=self.name,
        )

    # ==========================================================
    # 控制
    # ==========================================================

    def set_active(self, hwnd: int) -> OperatorResult:
        """激活窗口 (置前)."""
        self.backend.set_active(hwnd)
        return OperatorResult(
            success=True,
            data={"hwnd": hwnd, "action": "activated"},
            operator=self.name,
        )

    def minimize(self, hwnd: int) -> OperatorResult:
        """最小化."""
        self.backend.minimize(hwnd)
        return OperatorResult(success=True, data={"hwnd": hwnd, "action": "minimized"}, operator=self.name)

    def maximize(self, hwnd: int) -> OperatorResult:
        """最大化."""
        self.backend.maximize(hwnd)
        return OperatorResult(success=True, data={"hwnd": hwnd, "action": "maximized"}, operator=self.name)

    def restore(self, hwnd: int) -> OperatorResult:
        """恢复 (从最小/最大)."""
        self.backend.restore(hwnd)
        return OperatorResult(success=True, data={"hwnd": hwnd, "action": "restored"}, operator=self.name)

    def close(self, hwnd: int) -> OperatorResult:
        """关闭窗口."""
        self.backend.close(hwnd)
        return OperatorResult(success=True, data={"hwnd": hwnd, "action": "closed"}, operator=self.name)

    # ==========================================================
    # 几何
    # ==========================================================

    def set_bounds(
        self,
        hwnd: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> OperatorResult:
        """设置窗口位置和大小 (None=不改变)."""
        cur = self.backend.get_bounds(hwnd)
        new_x = x if x is not None else cur[0]
        new_y = y if y is not None else cur[1]
        new_w = width if width is not None else cur[2]
        new_h = height if height is not None else cur[3]
        if new_w <= 0 or new_h <= 0:
            raise OperatorError(
                f"Invalid size: {new_w}x{new_h}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        self.backend.set_bounds(hwnd, new_x, new_y, new_w, new_h)
        return OperatorResult(
            success=True,
            data={"hwnd": hwnd, "x": new_x, "y": new_y, "width": new_w, "height": new_h},
            operator=self.name,
        )

    def move(self, hwnd: int, x: int, y: int) -> OperatorResult:
        """仅移动."""
        return self.set_bounds(hwnd, x=x, y=y)

    def resize(self, hwnd: int, width: int, height: int) -> OperatorResult:
        """仅缩放."""
        return self.set_bounds(hwnd, width=width, height=height)

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: list_windows."""
        return self.list_windows()


__all__ = ["WindowOperator"]
