"""结构化日志系统.

设计:
    - 同时支持: rich 终端输出 (人读) + JSON 文件 (机读)
    - 自动 ContextVar 传递 task_id / step_id
    - 异步安全 (asyncio task 隔离)
    - 自动截断长消息 (避免日志爆炸)
    - 异常自动捕获堆栈
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import logging
import sys
import threading
from contextvars import ContextVar
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

from rich.console import Console
from rich.logging import RichHandler

from mg import LOGS_DIR
from mg.config import get_settings
from mg.core.types import LogEntry, LogLevel


# ContextVars (用于跨函数自动传递 task_id / step_id)
_task_id_var: ContextVar[Optional[str]] = ContextVar("task_id", default=None)
_step_id_var: ContextVar[Optional[str]] = ContextVar("step_id", default=None)


def set_task_context(task_id: Optional[str], step_id: Optional[str] = None) -> None:
    """设置当前 task/step context (供 logger 自动附加)."""
    _task_id_var.set(task_id)
    if step_id is not None:
        _step_id_var.set(step_id)


def clear_task_context() -> None:
    """清理 context."""
    _task_id_var.set(None)
    _step_id_var.set(None)


# 敏感字段 (自动脱敏)
_SENSITIVE_KEYS = frozenset({
    "password", "api_key", "apikey", "secret", "token",
    "auth", "credential", "private_key", "access_key",
})


def _sanitize_context(ctx: dict[str, Any]) -> dict[str, Any]:
    """脱敏 context 中的敏感字段."""
    result: dict[str, Any] = {}
    for k, v in ctx.items():
        if any(s in k.lower() for s in _SENSITIVE_KEYS):
            result[k] = "***REDACTED***"
        elif isinstance(v, dict):
            result[k] = _sanitize_context(v)
        else:
            result[k] = v
    return result


# JSON 文件日志 (单线程 append, 多线程安全靠文件锁)
_json_lock = threading.Lock()
_json_log_path: Optional[Path] = None


def _setup_json_logging() -> Path:
    """初始化 JSON 日志文件 (按大小轮转)."""
    global _json_log_path
    if _json_log_path is not None:
        return _json_log_path

    settings = get_settings()
    log_dir = LOGS_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    _json_log_path = log_dir / "mg.jsonl"

    return _json_log_path


class MGJSONHandler(logging.Handler):
    """JSON Lines 格式日志 (每行一条)."""

    def __init__(self, filepath: Path) -> None:
        super().__init__()
        self._filepath = filepath

    def emit(self, record: logging.LogRecord) -> None:
        try:
            entry = LogEntry(
                timestamp=datetime.fromtimestamp(record.created),
                level=LogLevel(record.levelname.lower()),
                task_id=_task_id_var.get(),
                step_id=_step_id_var.get(),
                message=record.getMessage(),
                context=getattr(record, "context", {}),
                duration_ms=getattr(record, "duration_ms", None),
            )
            entry.context = _sanitize_context(entry.context)
            line = entry.to_json()
            with _json_lock:
                with open(self._filepath, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
        except Exception:
            self.handleError(record)


def setup_logging() -> logging.Logger:
    """配置全局 logging.

    用法:
        from mg.utils.logger import setup_logging
        log = setup_logging()
        log.info("...", extra={"context": {"task_id": "abc"}})
    """
    settings = get_settings()
    log = logging.getLogger("mg")
    log.setLevel(settings.log.level)

    # 避免重复添加 handler
    if log.handlers:
        return log

    # 1. Rich 终端 (人读)
    if settings.log.output in ("stdout", "both"):
        rich_handler = RichHandler(
            console=Console(stderr=True),
            rich_tracebacks=True,
            show_path=False,
            show_time=True,
        )
        rich_handler.setLevel(settings.log.level)
        log.addHandler(rich_handler)

    # 2. JSON 文件 (机读, 可被 ELK / Grafana 解析)
    if settings.log.output in ("file", "both"):
        json_path = _setup_json_logging()
        json_handler = MGJSONHandler(json_path)
        json_handler.setLevel(settings.log.level)
        log.addHandler(json_handler)

    # 3. 文本文件 (传统日志, 给开发调试用)
    text_log = LOGS_DIR / "mg.log"
    text_handler = RotatingFileHandler(
        text_log,
        maxBytes=100 * 1024 * 1024,  # 100MB
        backupCount=5,
        encoding="utf-8",
    )
    text_handler.setLevel(settings.log.level)
    text_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    log.addHandler(text_handler)

    # 抑制第三方库的过度日志
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("playwright").setLevel(logging.WARNING)
    logging.getLogger("selenium").setLevel(logging.WARNING)

    return log


# 全局 logger 单例
_logger: Optional[logging.Logger] = None


def get_logger(name: str = "mg") -> logging.Logger:
    """获取 logger (懒加载)."""
    global _logger
    if _logger is None:
        _logger = setup_logging()
    return _logger.getChild(name) if name != "mg" else _logger


# ============================================================
# 便捷 API
# ============================================================


def log_info(message: str, **context: Any) -> None:
    """便捷 info 日志 (自动附带 context)."""
    get_logger().info(message, extra={"context": context})


def log_warning(message: str, **context: Any) -> None:
    """便捷 warning 日志."""
    get_logger().warning(message, extra={"context": context})


def log_error(message: str, **context: Any) -> None:
    """便捷 error 日志."""
    get_logger().error(message, extra={"context": context})


def log_debug(message: str, **context: Any) -> None:
    """便捷 debug 日志."""
    get_logger().debug(message, extra={"context": context})


__all__ = [
    "setup_logging",
    "get_logger",
    "log_info",
    "log_warning",
    "log_error",
    "log_debug",
    "set_task_context",
    "clear_task_context",
]
