"""KeyboardOperator - 键盘操作员.

依赖: pyautogui
特性:
    - 文本输入 (支持中文 via pyperclip)
    - 按键 (单键/组合键)
    - 热键 (Ctrl+C 等)
    - 按下/释放
    - 等待按键
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import time
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


class KeyboardOperator(BaseOperator):
    """键盘操作员.

    能力:
        - 输入: type / type_unicode (中文走剪贴板)
        - 按键: press / key_down / key_up
        - 组合: hotkey (Ctrl+C / Alt+Tab 等)
        - 等待: wait_for_key
    """

    name = "keyboard"
    description = "键盘操作 (输入/按键/热键)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._pyautogui: Any = None
        self._pyperclip: Any = None
        self._load_deps()

    def _load_deps(self) -> None:
        if self._pyautogui is None:
            try:
                import pyautogui
                pyautogui.PAUSE = 0.05
                pyautogui.FAILSAFE = True
                self._pyautogui = pyautogui
            except ImportError as e:
                raise OperatorError(
                    "pyautogui not installed",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )
        if self._pyperclip is None:
            try:
                import pyperclip
                self._pyperclip = pyperclip
            except ImportError:
                # pyperclip 是可选的, 中英文降级
                self._pyperclip = None

    # ==========================================================
    # 输入
    # ==========================================================

    def type(self, text: str, interval: float = 0.0) -> OperatorResult:
        """输入文本 (ASCII 用 pyautogui.typewrite, 走 key-by-key).

        对于含中文/特殊字符的文本, 自动 fallback 到剪贴板 (Ctrl+V)."""
        if not text:
            return OperatorResult(
                success=True,
                data={"text": text, "chars": 0, "method": "noop"},
                operator=self.name,
            )
        # 检查是否含非 ASCII (中文/全角)
        has_unicode = any(ord(c) > 127 for c in text)
        if has_unicode and self._pyperclip is not None:
            return self._paste_text(text)
        # 纯 ASCII 走 typewrite (更快)
        try:
            self._pyautogui.typewrite(text, interval=interval)
            return OperatorResult(
                success=True,
                data={"text": text, "chars": len(text), "method": "typewrite"},
                operator=self.name,
            )
        except Exception:
            # typewrite 失败 (含特殊键) -> fallback
            if self._pyperclip is not None:
                return self._paste_text(text)
            raise

    def _paste_text(self, text: str) -> OperatorResult:
        """通过剪贴板粘贴 (处理中文)."""
        # 保存原剪贴板
        original = self._pyperclip.paste()
        try:
            self._pyperclip.copy(text)
            time.sleep(0.05)  # 让剪贴板稳定
            self._pyautogui.hotkey("ctrl", "v")
            time.sleep(0.05)
            return OperatorResult(
                success=True,
                data={"text": text, "chars": len(text), "method": "clipboard_paste"},
                operator=self.name,
            )
        finally:
            # 恢复原剪贴板
            try:
                self._pyperclip.copy(original)
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
    # ==========================================================
    # 按键
    # ==========================================================

    def press(self, key: str, presses: int = 1, interval: float = 0.0) -> OperatorResult:
        """按一次键 (可重复).

        key 可选: enter, tab, space, esc, up, down, left, right,
                 f1-f12, ctrl, alt, shift, win, 等
        """
        if not key:
            raise OperatorError("key cannot be empty", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        self._pyautogui.press(key, presses=presses, interval=interval)
        return OperatorResult(
            success=True,
            data={"key": key, "presses": presses, "interval": interval},
            operator=self.name,
        )

    def key_down(self, key: str) -> OperatorResult:
        """按下不释放."""
        self._pyautogui.keyDown(key)
        return OperatorResult(
            success=True,
            data={"key": key, "action": "down"},
            operator=self.name,
        )

    def key_up(self, key: str) -> OperatorResult:
        """释放键."""
        self._pyautogui.keyUp(key)
        return OperatorResult(
            success=True,
            data={"key": key, "action": "up"},
            operator=self.name,
        )

    def hotkey(self, *keys: str) -> OperatorResult:
        """热键组合 (Ctrl+Shift+Esc 等)."""
        if not keys:
            raise OperatorError(
                "hotkey() requires at least one key",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        self._pyautogui.hotkey(*keys)
        return OperatorResult(
            success=True,
            data={"keys": list(keys), "combo": "+".join(keys)},
            operator=self.name,
        )

    # ==========================================================
    # 等待
    # ==========================================================

    def wait_for_key(self, timeout: float = 10.0) -> OperatorResult:
        """等待任意按键 (返回按下的键名).

        注意: 真实实现需要 keylogger (pynput) 或 keyboard 库.
        这里用 input() 阻塞式做降级 (CLI 模式友好).
        """
        try:
            key = input(f"[wait_for_key] Press any key (timeout {timeout}s): ")
        except EOFError:
            return OperatorResult(
                success=False,
                error="No TTY available for wait_for_key",
                error_code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                operator=self.name,
            )
        return OperatorResult(
            success=True,
            data={"key": key, "method": "stdin"},
            operator=self.name,
        )

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: 错误 (键盘没默认动作)."""
        raise OperatorError(
            "KeyboardOperator.execute() requires explicit action",
            code=ErrorCode.OPERATOR_UNSAFE_ACTION,
        )


__all__ = ["KeyboardOperator"]
