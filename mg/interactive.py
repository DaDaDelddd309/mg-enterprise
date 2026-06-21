"""MG Interactive UX (W3 D5).

人类用户习惯的交互式 UX:
    - 主动询问 (用户做了什么操作后, 主动给反馈)
    - 优雅中断 (Ctrl+C 不粗暴 kill)
    - 自动 undo (出错时给 undo 建议)
    - 上下文智能提示 (根据当前任务推荐)
    - Confirmation templates (人类友好的确认)

设计原则:
    - 不打扰: 默认 5 分钟/小时最多问 1 次
    - 上下文: 用最近 N 条历史做判断
    - 个性化: 学习用户习惯 (thumbs_up 多的少问)
    - 国际化: 用 i18n 模块
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import os
import signal
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from mg.feedback import (
    AskPolicy,
    record as record_feedback,
    record_ask,
    should_ask,
    get_store,
    Feedback,
    FeedbackType,
)
from mg.operators.undo import UndoOperator
from mg.ux import (
    confirm,
    p_done,
    p_error,
    p_info,
    p_step,
    p_success,
    p_warn,
    p_ask,
    spinner,
    time_ago,
)


# ============================================================
# UserInterrupt - 优雅中断
# ============================================================


class UserInterrupt:
    """用户中断处理 (Ctrl+C 优雅退出)."""

    def __init__(self) -> None:
        self._interrupted = threading.Event()
        self._cleanup_callbacks: list[Callable[[], None]] = []
        self._original_handlers: dict[int, Any] = {}

    def install(self) -> None:
        """注册信号处理 (Windows 兼容)."""
        try:
            self._original_handlers[signal.SIGINT] = signal.signal(
                signal.SIGINT, self._handler
            )
        except (ValueError, OSError):
            # 非主线程 / 平台不支持
            pass

    def uninstall(self) -> None:
        """恢复信号."""
        for sig, handler in self._original_handlers.items():
            try:
                signal.signal(sig, handler)
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        self._original_handlers.clear()

    def _handler(self, signum: int, frame: Any) -> None:
        self._interrupted.set()
        # 不立即 raise, 让 caller 自己 check

    def register_cleanup(self, callback: Callable[[], None]) -> None:
        """注册清理回调."""
        self._cleanup_callbacks.append(callback)

    def check(self) -> bool:
        """检查是否中断."""
        return self._interrupted.is_set()

    def wait(self, timeout: float = 0.1) -> bool:
        """等待中断 (非阻塞)."""
        return self._interrupted.wait(timeout=timeout)

    def reset(self) -> None:
        """重置中断状态."""
        self._interrupted.clear()

    def cleanup(self) -> None:
        """执行清理回调."""
        for cb in self._cleanup_callbacks:
            try:
                cb()
            except Exception as e:
                import traceback
                traceback.print_exc()


# ============================================================
# ProactiveAsk - 主动询问 (UX 友好)
# ============================================================


@dataclass
class ProactiveAsk:
    """主动询问策略.

    跟人类用户习惯对齐:
    - 操作完成后问: "结果 ok 吗?"
    - 失败后问: "要不要重试/撤销/跳过?"
    - 长时间操作后问: "想继续吗?"
    """

    undo_op: Optional[UndoOperator] = None

    def ask_result_ok(
        self,
        operator: str,
        result_data: Any,
        duration_ms: float = 0.0,
    ) -> Optional[Feedback]:
        """询问结果是否 ok."""
        if not should_ask(duration_ms=duration_ms, operator=operator)[0]:
            return None
        p_ask(f"{operator} 完成 (耗时 {duration_ms / 1000:.1f}s), 结果 ok 吗?")
        if not confirm("  -> 是否满意?", default=True):
            record_ask()
            fb = Feedback(
                operator=operator,
                fb_type=FeedbackType.THUMBS_DOWN,
                success=True,
                duration_ms=duration_ms,
                comment="user unsatisfied",
            )
            get_store().save(fb)
            # 主动建议 undo
            if self.undo_op is not None and confirm("  -> 是否撤销本次操作?", default=False):
                u = self.undo_op.undo()
                p_info(f"已撤销 (剩余 stack: {u.data.get('remaining', 0)})")
            return fb
        record_ask()
        fb = Feedback(
            operator=operator,
            fb_type=FeedbackType.THUMBS_UP,
            success=True,
            duration_ms=duration_ms,
        )
        get_store().save(fb)
        p_success("感谢反馈!")
        return fb

    def ask_retry_on_failure(
        self,
        operator: str,
        error: str,
    ) -> str:
        """失败时问: 重试/撤销/跳过?"""
        p_error(f"{operator} 失败: {error}")
        p_ask("选择: [r] 重试 / [u] 撤销 / [s] 跳过 / [a] 中止")
        try:
            choice = input("  -> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return "abort"
        return {"r": "retry", "u": "undo", "s": "skip", "a": "abort"}.get(choice, "abort")

    def ask_continue_long_task(
        self,
        elapsed_sec: float,
        eta_sec: float,
    ) -> bool:
        """长时间任务中途询问."""
        if elapsed_sec < 30:  # < 30s 不问
            return True
        p_info(f"已运行 {elapsed_sec:.0f}s, 预计还需 {eta_sec:.0f}s")
        return confirm("继续?", default=True)


# ============================================================
# SmartSuggest - 智能建议
# ============================================================


@dataclass
class SmartSuggest:
    """智能建议引擎 (根据上下文给提示)."""

    def suggest_after_error(self, error: str, context: dict[str, Any]) -> list[str]:
        """错误后给建议."""
        suggestions: list[str] = []
        e = error.lower()
        if "permission" in e or "权限" in error:
            suggestions.append("尝试: 以管理员身份运行")
            suggestions.append("检查文件 ACL")
        if "network" in e or "网络" in error or "timeout" in e:
            suggestions.append("检查网络连接")
            suggestions.append("考虑用 offline 模式")
        if "not found" in e or "未找到" in error:
            suggestions.append("检查路径拼写")
            suggestions.append("运行 'mg-mgx doctor' 诊断")
        if "memory" in e or "内存" in error:
            suggestions.append("关闭其他程序释放内存")
            suggestions.append("调小 batch_size")
        if "disk" in e or "磁盘" in error:
            suggestions.append("清理磁盘空间")
            suggestions.append("用外接盘: 切换 outputs_dir")
        if not suggestions:
            suggestions.append("查看 logs/mg-mgx.log 详细错误")
            suggestions.append("运行 'mg-mgx doctor' 诊断")
            suggestions.append("搜索 GitHub issues")
        return suggestions

    def suggest_for_skill(self, user_query: str, registry: Any) -> list[str]:
        """根据 query 推荐 skill."""
        matches = registry.find_matching(user_query, limit=3)
        if not matches:
            return []
        out = []
        for s in matches:
            out.append(f"  - {s.name}: {s.description}")
        return out

    def suggest_next_step(self, history: list[dict[str, Any]]) -> list[str]:
        """根据历史建议下一步."""
        if not history:
            return ["试试: '列出文件' / '查看 git 状态' / '搜索网络'"]
        last = history[-1]
        op = last.get("operator", "")
        if op == "file":
            return ["可继续: 备份 / 编辑 / 上传"]
        if op == "git":
            return ["可继续: push / 创建 PR / 切换分支"]
        if op == "websearch":
            return ["可继续: 总结搜索结果 / 提取关键信息"]
        return []


# ============================================================
# Convenience
# ============================================================

_default_interrupt: Optional[UserInterrupt] = None


def get_interrupt() -> UserInterrupt:
    """获取默认 interrupt."""
    global _default_interrupt
    if _default_interrupt is None:
        _default_interrupt = UserInterrupt()
        _default_interrupt.install()
    return _default_interrupt


@contextmanager
def interruptible():
    """with interruptible() as intr: ..."""
    intr = get_interrupt()
    intr.reset()
    try:
        yield intr
    except KeyboardInterrupt:
        intr.cleanup()
        raise
    else:
        intr.cleanup()


__all__ = [
    "UserInterrupt",
    "ProactiveAsk",
    "SmartSuggest",
    "get_interrupt",
    "interruptible",
]
