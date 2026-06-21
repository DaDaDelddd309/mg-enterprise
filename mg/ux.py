"""MG UX Polish (W3 D4).

跟人类用户习惯对齐的 UX 增强:
    - Spinner (旋转指示器, 像 npm install)
    - Live progress (实时进度更新, 不换行)
    - Pretty print (彩色 + 缩进)
    - Step indicator (1/5, 2/5, ...)
    - Tree view (目录/JSON 树状)
    - Box / Panel (醒目框, 像 figlet)
    - Confirm dialog (Y/n 询问)
    - Time ago (人类可读: "5 分钟前")
    - Diff highlighter (红/绿 + 行号)

设计原则 (国际第一梯队):
    - 全 ANSI 颜色 (Windows 10+ 支持)
    - NO_COLOR env 禁用
    - 非 tty 自动 disable
    - 跨平台 (Win/Linux/Mac)
    - 零依赖 (纯 stdlib)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import datetime
import os
import shutil
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Optional

from mg.feedback import Style, detect_color_support, humanize_duration

# 复用 feedback 的 Style / detect_color_support


# ============================================================
# Spinner (像 npm install)
# ============================================================


class Spinner:
    """旋转 spinner."""

    def __init__(self, message: str = "", enabled: bool = True):
        self.message = message
        self.enabled = enabled and sys.stdout.isatty() if hasattr(sys.stdout, "isatty") else False
        self.frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._frame = 0

    def _run(self) -> None:
        while not self._stop.is_set():
            frame = self.frames[self._frame % len(self.frames)]
            sys.stdout.write(f"\r{Style.CYAN}{frame}{Style.RESET} {self.message}")
            sys.stdout.flush()
            self._frame += 1
            self._stop.wait(0.1)

    def start(self) -> None:
        if not self.enabled:
            print(f"{Style.CYAN}...{Style.RESET} {self.message}")
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self, final_message: str = "", symbol: str = "[OK]", success: bool = True) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=0.5)
        # 清掉 spinner 行
        if self.enabled:
            sys.stdout.write("\r" + " " * (len(self.message) + 4) + "\r")
        color = Style.GREEN if success else Style.RED
        msg = final_message or self.message
        symbol_colored = f"{color}{symbol}{Style.RESET}"
        print(f"{symbol_colored} {msg}")


@contextmanager
def spinner(message: str = ""):
    """with spinner("Loading..."): ..."""
    s = Spinner(message)
    s.start()
    try:
        yield s
    except Exception as e:
        s.stop(final_message=f"{message} failed: {e}", symbol="[FAIL]", success=False)
        raise
    else:
        s.stop()


# ============================================================
# Live progress
# ============================================================


class ProgressBar:
    """实时进度条 (像 wget)."""

    def __init__(self, total: int, desc: str = "", width: int = 40, enabled: bool = True):
        self.total = total
        self.desc = desc
        self.width = width
        self.enabled = enabled
        self.current = 0
        self._lock = threading.Lock()

    def update(self, n: int = 1) -> None:
        with self._lock:
            self.current = min(self.current + n, self.total)
            self._render()

    def _render(self) -> None:
        if not self.enabled:
            return
        ratio = self.current / self.total if self.total > 0 else 0
        filled = int(self.width * ratio)
        bar = "#" * filled + "-" * (self.width - filled)
        percent = int(ratio * 100)
        sys.stdout.write(
            f"\r{Style.CYAN}{self.desc}{Style.RESET} |{bar}| {percent}% {self.current}/{self.total}"
        )
        sys.stdout.flush()

    def finish(self) -> None:
        if self.enabled:
            sys.stdout.write("\n")
            sys.stdout.flush()


# ============================================================
# Pretty print
# ============================================================


def p_success(msg: str) -> None:
    """[OK] green."""
    print(f"{Style.GREEN}[OK]{Style.RESET} {msg}")


def p_error(msg: str) -> None:
    """[FAIL] red."""
    print(f"{Style.RED}[FAIL]{Style.RESET} {msg}")


def p_warn(msg: str) -> None:
    """[WARN] yellow."""
    print(f"{Style.YELLOW}[WARN]{Style.RESET} {msg}")


def p_info(msg: str) -> None:
    """[INFO] blue."""
    print(f"{Style.BLUE}[INFO]{Style.RESET} {msg}")


def p_step(n: int, total: int, msg: str) -> None:
    """[1/5] cyan."""
    print(f"{Style.CYAN}[{n}/{total}]{Style.RESET} {msg}")


def p_done(msg: str) -> None:
    """[DONE] bright green."""
    print(f"{Style.BRIGHT_GREEN}[DONE]{Style.RESET} {msg}")


def p_ask(msg: str) -> None:
    """[?] magenta."""
    print(f"{Style.MAGENTA}[?]{Style.RESET} {msg}")


# ============================================================
# Tree view
# ============================================================


def tree_view(items: list[dict[str, Any]], root_key: str = "name", child_key: str = "children", indent: int = 0) -> str:
    """树状显示.

    items: [{"name": "x", "children": [...]}]
    """
    out: list[str] = []
    prefix = "  " * indent
    branch = "├── " if indent > 0 else ""
    last_branch = "└── " if indent > 0 else ""
    for i, item in enumerate(items):
        is_last = i == len(items) - 1
        marker = last_branch if is_last else branch
        name = item.get(root_key, "")
        out.append(f"{prefix}{Style.CYAN}{marker}{Style.RESET}{name}")
        children = item.get(child_key, [])
        if children:
            out.append(tree_view(children, root_key, child_key, indent + 1))
    return "\n".join(out)


# ============================================================
# Box / Panel
# ============================================================


def box(title: str, content: str, width: int = 60, color: str = "") -> str:
    """醒目框."""
    c = getattr(Style, color.upper(), "") if color else ""
    r = Style.RESET
    lines: list[str] = []
    # 顶
    lines.append(f"{c}+{'-' * (width - 2)}+{r}")
    # 标题
    title_line = f" {title} "
    pad = (width - 2 - len(title_line)) // 2
    lines.append(f"{c}|{r}{' ' * pad}{Style.BOLD}{title_line}{Style.RESET}{' ' * (width - 2 - pad - len(title_line))}{c}|{r}")
    lines.append(f"{c}+{'-' * (width - 2)}+{r}")
    # 内容
    for line in content.split("\n"):
        # 截断
        if len(line) > width - 4:
            line = line[:width - 7] + "..."
        pad = width - 4 - len(line)
        lines.append(f"{c}|{r} {line}{' ' * pad} {c}|{r}")
    # 底
    lines.append(f"{c}+{'-' * (width - 2)}+{r}")
    return "\n".join(lines)


# ============================================================
# Time ago
# ============================================================


def time_ago(dt: datetime.datetime) -> str:
    """人类可读: '5 分钟前' / '2 hours ago'."""
    now = datetime.datetime.now()
    if isinstance(dt, str):
        try:
            dt = datetime.datetime.fromisoformat(dt)
        except ValueError:
            return dt
    delta = now - dt
    seconds = int(delta.total_seconds())
    if seconds < 0:
        return "未来"
    if seconds < 60:
        return f"{seconds} 秒前" if seconds < 60 else "刚刚"
    if seconds < 3600:
        return f"{seconds // 60} 分钟前"
    if seconds < 86400:
        return f"{seconds // 3600} 小时前"
    if seconds < 2592000:
        return f"{seconds // 86400} 天前"
    if seconds < 31536000:
        return f"{seconds // 2592000} 个月前"
    return f"{seconds // 31536000} 年前"


# ============================================================
# Diff highlighter
# ============================================================


def diff_highlight(text: str, max_lines: int = 50) -> str:
    """Diff 高亮 (+ green, - red)."""
    out: list[str] = []
    lines = text.split("\n")
    for i, line in enumerate(lines[:max_lines]):
        if line.startswith("+"):
            out.append(f"{Style.GREEN}{line}{Style.RESET}")
        elif line.startswith("-"):
            out.append(f"{Style.RED}{line}{Style.RESET}")
        elif line.startswith("@@"):
            out.append(f"{Style.CYAN}{line}{Style.RESET}")
        elif line.startswith("diff --git") or line.startswith("index"):
            out.append(f"{Style.BOLD}{line}{Style.RESET}")
        else:
            out.append(line)
    if len(lines) > max_lines:
        out.append(f"{Style.GRAY}... ({len(lines) - max_lines} more lines){Style.RESET}")
    return "\n".join(out)


# ============================================================
# Confirm dialog
# ============================================================


def confirm(message: str, default: bool = True) -> bool:
    """Y/n 询问 (人类用户习惯).

    Args:
        message: 提示消息
        default: 默认值 (True=Enter=Yes, False=Enter=No)
    """
    suffix = "[Y/n]" if default else "[y/N]"
    try:
        answer = input(f"{Style.MAGENTA}[?]{Style.RESET} {message} {suffix}: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return default
    if not answer:
        return default
    return answer in ("y", "yes", "是", "1", "true")


def prompt(message: str, default: str = "", password: bool = False) -> str:
    """输入提示."""
    suffix = f" [{default}]" if default else ""
    try:
        if password:
            import getpass
            return getpass.getpass(f"{Style.CYAN}[?]{Style.RESET} {message}{suffix}: ")
        answer = input(f"{Style.CYAN}[?]{Style.RESET} {message}{suffix}: ")
        return answer if answer else default
    except (EOFError, KeyboardInterrupt):
        return default


# ============================================================
# Step indicator (1/5)
# ============================================================


class StepIndicator:
    """多步任务指示器."""

    def __init__(self, total: int, title: str = ""):
        self.total = total
        self.current = 0
        self.title = title
        self._step_start = 0.0

    def next(self, name: str) -> None:
        """开始下一步."""
        if self.current > 0:
            elapsed = (time.time() - self._step_start) * 1000
            p_done(f"{name} ({humanize_duration(elapsed)})")
        self.current += 1
        self._step_start = time.time()
        p_step(self.current, self.total, f"{Style.BOLD}{self.title}{Style.RESET} - {name}" if self.title else name)

    def finish(self) -> None:
        """结束."""
        if self.current > 0:
            elapsed = (time.time() - self._step_start) * 1000
            p_done(f"完成 ({humanize_duration(elapsed)})")


# ============================================================
# Status (实时, 用 \r 刷新)
# ============================================================


class StatusLine:
    """单行状态 (像 tqdm 顶部)."""

    def __init__(self, message: str = ""):
        self.message = message
        self._last_len = 0

    def update(self, message: str) -> None:
        """更新消息 (覆盖前一行)."""
        sys.stdout.write("\r" + " " * self._last_len + "\r")
        self._last_len = len(message)
        sys.stdout.write(message)
        sys.stdout.flush()

    def finish(self, message: str = "") -> None:
        if message:
            self.update(message)
        sys.stdout.write("\n")
        sys.stdout.flush()


__all__ = [
    "Spinner",
    "spinner",
    "ProgressBar",
    "p_success",
    "p_error",
    "p_warn",
    "p_info",
    "p_step",
    "p_done",
    "p_ask",
    "tree_view",
    "box",
    "time_ago",
    "diff_highlight",
    "confirm",
    "prompt",
    "StepIndicator",
    "StatusLine",
]
