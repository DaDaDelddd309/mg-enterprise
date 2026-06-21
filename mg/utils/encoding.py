"""MG 编码安全层 - Unicode/GBK 安全.

设计:
    - safe_print: 跨平台/跨终端安全打印
    - safe_str: 字符串转 safe ASCII (emoji -> ?)
    - safe_repr: dict/list 转 safe (递归)
    - Console: rich 包装, 强制 UTF-8 + ASCII fallback
    - set_console_utf8: 跨平台强制 UTF-8 (Windows chcp 65001)

使用:
    from mg.utils.encoding import safe_print, safe_str, MGConsole
    safe_print("中文 + emoji")
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import os
import sys
import unicodedata
from typing import Any


# ==========================================================
# 平台 UTF-8 强制
# ==========================================================

def set_console_utf8() -> None:
    """强制控制台 UTF-8 (Windows)."""
    if sys.platform == "win32":
        try:
            os.system("chcp 65001 >nul 2>&1")
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    # Python UTF-8 mode
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        get_logger(__name__).debug("swallowed", exc_info=True)
# 启动时自动
set_console_utf8()


# ==========================================================
# 字符安全
# ==========================================================

# emoji 范围 (Unicode blocks)
_EMOJI_RANGES = [
    (0x1F000, 0x1FFFF),  # 表情符号块
    (0x2600, 0x27BF),    # 杂项符号 + 装饰符号
    (0x1F300, 0x1F9FF),  # 表情
    (0x2300, 0x23FF),    # 杂项技术
    (0x2700, 0x27BF),    # 装饰符号
]


def _is_emoji(ch: str) -> bool:
    """判断是否 emoji / 装饰符号. 兼容 GBK 多字节残留字符串."""
    if not ch:
        return False
    # GBK 控制台会把 emoji 编成多字节乱码, 长度>1 的非 ASCII 字符串视为不可安全显示
    if len(ch) > 1:
        try:
            # 尝试按 GBK 还原 (说明源是 emoji)
            ch.encode("gbk")
            return False  # 能 GBK 编码说明本来就是 ASCII
        except UnicodeEncodeError:
            return True  # GBK 失败说明是不可显示字符
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _EMOJI_RANGES)


def safe_char(ch: str, fallback: str = "?") -> str:
    """单个字符 -> safe (emoji -> '?')."""
    if not ch:
        return ch
    if _is_emoji(ch):
        return fallback
    return ch


def safe_str(text: str, fallback: str = "?") -> str:
    """字符串 -> safe (emoji -> fallback)."""
    if not isinstance(text, str):
        text = str(text)
    return "".join(safe_char(c, fallback) for c in text)


def safe_repr(obj: Any, fallback: str = "?", max_depth: int = 5) -> Any:
    """递归 safe 化 dict/list/str (限制深度)."""
    if max_depth <= 0:
        return "<max_depth>"
    if isinstance(obj, str):
        return safe_str(obj, fallback)
    if isinstance(obj, dict):
        return {safe_str(k, fallback): safe_repr(v, fallback, max_depth - 1) for k, v in obj.items()}
    if isinstance(obj, list):
        return [safe_repr(v, fallback, max_depth - 1) for v in obj]
    if isinstance(obj, tuple):
        return tuple(safe_repr(v, fallback, max_depth - 1) for v in obj)
    return obj


# ==========================================================
# 安全打印
# ==========================================================

def safe_print(
    *args: Any,
    file: Any = None,
    sep: str = " ",
    end: str = "\n",
    flush: bool = False,
    strip_emoji: bool = True,
) -> None:
    """安全 print (自动 strip emoji + GBK 错误替换)."""
    out = file or sys.stdout
    parts = []
    for a in args:
        if isinstance(a, str):
            parts.append(safe_str(a) if strip_emoji else a)
        else:
            parts.append(a)
    text = sep.join(str(p) for p in parts) + end
    try:
        out.write(text)
    except UnicodeEncodeError:
        # 兜底: encode 失败就替换
        text_encoded = text.encode(out.encoding or "utf-8", errors="replace").decode(
            out.encoding or "utf-8", errors="replace"
        )
        out.write(text_encoded)
    if flush:
        try:
            out.flush()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
# ==========================================================
# Rich Console 包装
# ==========================================================

class MGConsole:
    """跨平台 rich console 包装.

    特性:
        - 强制 UTF-8 输出
        - emoji 自动替换为 ASCII (配置项)
        - 避免 GBK 错误
    """

    def __init__(self, file: Any = None, force_ascii: bool = True, width: int = 120) -> None:
        self._force_ascii = force_ascii
        try:
            from rich.console import Console as _RichConsole
            self._console = _RichConsole(
                file=file,
                force_terminal=False,
                legacy_windows=False,
                width=width,
                no_color=False,
            )
        except ImportError:
            self._console = None

    def print(self, *args: Any, **kwargs: Any) -> None:
        if self._force_ascii:
            # 把 emoji 替换掉
            new_args = []
            for a in args:
                if isinstance(a, str):
                    new_args.append(safe_str(a))
                else:
                    new_args.append(a)
            args = tuple(new_args)
        if self._console is None:
            safe_print(*args, **kwargs)
        else:
            try:
                self._console.print(*args, **kwargs)
            except (UnicodeEncodeError, UnicodeDecodeError):
                # 兜底
                safe_print(*args, **kwargs)

    def log(self, *args: Any, **kwargs: Any) -> None:
        self.print(*args, **kwargs)

    def rule(self, title: str = "") -> None:
        self.print(f"--- {title} ---" if title else "---")

    def status(self, msg: str):
        """返回 context manager (rich.status)."""
        if self._console:
            from rich.status import Status
            return Status(msg, console=self._console)
        else:
            # Fallback: 简单 print
            from contextlib import contextmanager
            @contextmanager
            def _dummy():
                safe_print(msg)
                yield
            return _dummy()

    @property
    def raw(self):
        return self._console


# 默认全局 console
default_console = MGConsole()


__all__ = [
    "set_console_utf8",
    "safe_char",
    "safe_str",
    "safe_repr",
    "safe_print",
    "MGConsole",
    "default_console",
]
