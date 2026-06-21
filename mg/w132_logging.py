"""
MG W132 — 统一结构化日志 (JSON logger + 链路追踪 ID + 脱敏 + 轮转)
- mg/core/logging.py: StructuredLogger + JSON formatter + trace_id 注入
- 日志脱敏: 邮箱 / 手机号 / 身份证 / 银行卡 / IP 自动脱敏
- 轮转: RotatingFileHandler 100MB max + 10 backups
- 3 sink: console + file + http (remote)
"""
from __future__ import annotations

import hashlib
import json
import logging
import logging.handlers
import os
import re
import socket
import sys
import threading
import time
import uuid
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# ============================================================
# 1. 链路追踪 ID (contextvars 跨函数传播)
# ============================================================
_trace_id_var: ContextVar[Optional[str]] = ContextVar("trace_id", default=None)
_span_id_var: ContextVar[Optional[str]] = ContextVar("span_id", default=None)


def set_trace_id(trace_id: Optional[str] = None) -> str:
    """真设置链路追踪 ID."""
    if trace_id is None:
        trace_id = uuid.uuid4().hex
    _trace_id_var.set(trace_id)
    return trace_id


def get_trace_id() -> Optional[str]:
    """真获取当前链路追踪 ID."""
    return _trace_id_var.get()


def set_span_id(span_id: Optional[str] = None) -> str:
    if span_id is None:
        span_id = uuid.uuid4().hex[:8]
    _span_id_var.set(span_id)
    return span_id


def get_span_id() -> Optional[str]:
    return _span_id_var.get()


def new_trace_context() -> dict:
    """真新建 trace 上下文."""
    return {"trace_id": set_trace_id(), "span_id": set_span_id()}


# ============================================================
# 2. 脱敏规则 (5 类 PII)
# ============================================================
PII_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")),
    ("phone_cn", re.compile(r"\b1[3-9]\d{9}\b")),
    ("phone_intl", re.compile(r"\+\d{1,3}[-\s]?\d{3,14}")),
    ("id_card_cn", re.compile(r"\b\d{17}[\dXx]\b")),
    ("credit_card", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("api_key", re.compile(r"\b(?:sk|pk|api|key)[_-][A-Za-z0-9]{16,}\b", re.IGNORECASE)),
    ("bearer_token", re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*")),
]


def mask_pii(text: str, mask_char: str = "*") -> str:
    """真 PII 脱敏."""
    if not text:
        return text
    for label, pattern in PII_PATTERNS:
        text = pattern.sub(lambda m: f"{mask_char * 6}[{label}]", text)
    return text


# ============================================================
# 3. JSON Formatter (结构化日志)
# ============================================================
class JSONFormatter(logging.Formatter):
    """真 JSON 格式化器."""

    def __init__(self, include_trace: bool = True, mask_pii_enabled: bool = True):
        super().__init__()
        self.include_trace = include_trace
        self.mask_pii_enabled = mask_pii_enabled
        self.hostname = socket.gethostname()

    def format(self, record: logging.LogRecord) -> str:
        """真格式化为 JSON."""
        # 基础字段
        log_obj: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "func": record.funcName,
            "line": record.lineno,
            "hostname": self.hostname,
            "pid": os.getpid(),
        }
        # 链路追踪
        if self.include_trace:
            tid = get_trace_id()
            sid = get_span_id()
            if tid:
                log_obj["trace_id"] = tid
            if sid:
                log_obj["span_id"] = sid
        # 异常
        if record.exc_info:
            log_obj["exc_type"] = record.exc_info[0].__name__
            log_obj["exc_msg"] = str(record.exc_info[1])
            log_obj["exc_traceback"] = self.formatException(record.exc_info)
        # 自定义 extra 字段
        for key, value in record.__dict__.items():
            if key.startswith("_") or key in (
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "message",
                "taskName",
            ):
                continue
            # PII 脱敏
            if self.mask_pii_enabled and isinstance(value, str):
                value = mask_pii(value)
            try:
                json.dumps(value)  # 验证 JSON 序列化
                log_obj[key] = value
            except (TypeError, ValueError):
                log_obj[key] = str(value)
        # PII 脱敏主消息
        if self.mask_pii_enabled:
            log_obj["message"] = mask_pii(log_obj["message"])
        return json.dumps(log_obj, ensure_ascii=False, default=str)


# ============================================================
# 4. Remote HTTP Sink (异步)
# ============================================================
class HTTPLogHandler(logging.Handler):
    """真 HTTP 日志 sink (异步批量发送)."""

    def __init__(self, url: str, batch_size: int = 10,
                 flush_interval_seconds: float = 5.0,
                 timeout_seconds: float = 5.0):
        super().__init__()
        self.url = url
        self.batch_size = batch_size
        self.flush_interval = flush_interval_seconds
        self.timeout = timeout_seconds
        self._buffer: list[str] = []
        self._lock = threading.Lock()
        self._last_flush = time.time()
        self._dropped = 0
        self._sent = 0
        self._failed = 0
        self.setFormatter(JSONFormatter())

    def emit(self, record: logging.LogRecord):
        """真发送日志 (异步批量)."""
        try:
            msg = self.format(record)
            with self._lock:
                self._buffer.append(msg)
                should_flush = (
                    len(self._buffer) >= self.batch_size or
                    time.time() - self._last_flush > self.flush_interval
                )
            if should_flush:
                self._flush()
        except Exception:
            self.handleError(record)

    def _flush(self):
        """真刷新缓冲区 (后台线程)."""
        with self._lock:
            if not self._buffer:
                return
            batch = self._buffer[:]
            self._buffer = []
            self._last_flush = time.time()
        # 真后台发送
        threading.Thread(target=self._send_batch, args=(batch,), daemon=True).start()

    def _send_batch(self, batch: list[str]):
        """真发送批量 (使用 urllib)."""
        try:
            from urllib import request
            data = "\n".join(batch).encode("utf-8")
            req = request.Request(
                self.url, data=data,
                headers={"Content-Type": "application/x-ndjson"},
                method="POST",
            )
            with request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status == 200:
                    self._sent += len(batch)
                else:
                    self._failed += len(batch)
        except Exception:
            self._failed += len(batch)

    def stats(self) -> dict:
        """真获取 sink 统计."""
        return {
            "url": self.url,
            "buffer_size": len(self._buffer),
            "sent": self._sent,
            "failed": self._failed,
            "last_flush": self._last_flush,
        }


# ============================================================
# 5. StructuredLogger (主入口)
# ============================================================
class StructuredLogger:
    """真结构化日志器 (单例 per name)."""

    _instances: dict[str, "StructuredLogger"] = {}

    def __new__(cls, name: str = "mg"):
        if name not in cls._instances:
            inst = super().__new__(cls)
            inst._logger = logging.getLogger(name)
            inst._logger.setLevel(logging.DEBUG)
            inst._initialized = False
            cls._instances[name] = inst
        return cls._instances[name]

    def init(
        self,
        log_dir: Optional[str] = None,
        log_file: str = "mg.log",
        max_bytes: int = 100 * 1024 * 1024,  # 100MB
        backup_count: int = 10,
        console: bool = True,
        http_url: Optional[str] = None,
        level: str = "INFO",
    ):
        """真初始化 sink."""
        if self._initialized:
            return
        self._logger.setLevel(getattr(logging, level.upper()))
        # 清除旧 handler
        self._logger.handlers.clear()
        # 1. Console
        if console:
            ch = logging.StreamHandler(sys.stderr)
            ch.setFormatter(JSONFormatter())
            ch.setLevel(getattr(logging, level.upper()))
            self._logger.addHandler(ch)
        # 2. File (rotating)
        if log_dir:
            log_path = Path(log_dir)
            log_path.mkdir(parents=True, exist_ok=True)
            fh = logging.handlers.RotatingFileHandler(
                log_path / log_file,
                maxBytes=max_bytes,
                backupCount=backup_count,
                encoding="utf-8",
            )
            fh.setFormatter(JSONFormatter())
            fh.setLevel(getattr(logging, level.upper()))
            self._logger.addHandler(fh)
        # 3. HTTP
        if http_url:
            hh = HTTPLogHandler(http_url)
            hh.setLevel(logging.WARNING)  # 默认只 WARNING+ 上报
            self._logger.addHandler(hh)
            self._http_handler = hh
        self._initialized = True

    def _log(self, level: int, msg: str, *args: Any,
             extra: Optional[dict] = None, exc_info: Any = None):
        """真记录日志."""
        # LogRecord 保留字段, 全部加前缀
        RESERVED = {
            "name", "msg", "args", "levelname", "levelno", "pathname",
            "filename", "module", "exc_info", "exc_text", "stack_info",
            "lineno", "funcName", "created", "msecs", "relativeCreated",
            "thread", "threadName", "processName", "process", "message",
            "taskName",
        }
        if extra:
            safe_extra = {}
            for k, v in extra.items():
                # 加前缀避免冲突
                safe_k = f"_{k}" if k in RESERVED else k
                if isinstance(v, str):
                    safe_extra[safe_k] = mask_pii(v)
                else:
                    safe_extra[safe_k] = v
            self._logger.log(level, msg, *args, extra=safe_extra, exc_info=exc_info)
        else:
            self._logger.log(level, msg, *args, exc_info=exc_info)

    def debug(self, msg: str, *args, **kwargs):
        self._log(logging.DEBUG, msg, *args, **kwargs)

    def info(self, msg: str, *args, **kwargs):
        self._log(logging.INFO, msg, *args, **kwargs)

    def warning(self, msg: str, *args, **kwargs):
        self._log(logging.WARNING, msg, *args, **kwargs)

    def error(self, msg: str, *args, **kwargs):
        self._log(logging.ERROR, msg, *args, **kwargs)

    def critical(self, msg: str, *args, **kwargs):
        self._log(logging.CRITICAL, msg, *args, **kwargs)

    def exception(self, msg: str, *args, exc_info: Any = True, **kwargs):
        self._log(logging.ERROR, msg, *args, exc_info=exc_info, **kwargs)

    def http_stats(self) -> Optional[dict]:
        """真 HTTP sink 统计."""
        return self._http_handler.stats() if hasattr(self, "_http_handler") else None


# ============================================================
# 6. 子 logger (按模块)
# ============================================================
def get_logger(name: str = "mg") -> StructuredLogger:
    """真获取子 logger."""
    return StructuredLogger(name)


# ============================================================
# 演示
# ============================================================
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def demo():
    print("=" * 60)
    print("MG W132 — 统一结构化日志 (JSON + 链路追踪 + 脱敏 + 轮转)")
    print("=" * 60)

    # 关闭默认 stderr (让 print 主导)
    logging.basicConfig(level=logging.CRITICAL, format="%(message)s")

    # ============= 1. PII 脱敏 =============
    print("\n[1] PII 脱敏 (5 类):")
    test_inputs = [
        "用户邮箱: alice@example.com 注册",
        "手机 13800138000 已绑定",
        "身份证 110101199001011234 验证",
        "信用卡 6222 0202 0000 1234 567",
        "服务器 IP 192.168.1.100",
        "API key: sk-proj-abcdefghijklmnopqrst",
        "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NSJ9.abc",
    ]
    for t in test_inputs:
        masked = mask_pii(t)
        print(f"  原: {t}")
        print(f"  脱: {masked}")

    # ============= 2. StructuredLogger 初始化 =============
    print("\n[2] StructuredLogger 初始化:")
    log_dir = "D:/MG_MGX/outputs/w132_logs"
    logger = get_logger("mg.demo")
    logger.init(
        log_dir=log_dir,
        log_file="demo.log",
        max_bytes=10 * 1024 * 1024,  # 10MB (测试用)
        backup_count=3,
        console=False,
        http_url=None,  # 不连远程, 仅演示
        level="DEBUG",
    )
    print(f"  logger 初始化: dir={log_dir}, max_bytes=10MB, backups=3")

    # ============= 3. 链路追踪 ID =============
    print("\n[3] 链路追踪 ID (跨函数传播):")
    tid = set_trace_id("trace_2025062101")
    sid = set_span_id()
    print(f"  trace_id: {tid}")
    print(f"  span_id: {sid}")

    def inner_fn():
        logger.info("inner_fn called", extra={"step": "inner"})
        print(f"    inner: trace_id={get_trace_id()}, span_id={get_span_id()}")

    def outer_fn():
        logger.info("outer_fn called", extra={"step": "outer"})
        inner_fn()
        print(f"    outer: trace_id={get_trace_id()}, span_id={get_span_id()}")

    outer_fn()

    # ============= 4. 多级别日志 =============
    print("\n[4] 多级别日志:")
    logger.debug("debug message", extra={"module": "demo", "action": "init"})
    logger.info("info message", extra={"module": "demo", "duration_ms": 100})
    logger.warning("warning message", extra={"module": "demo", "field": "x"})
    logger.error("error message", extra={"module": "demo", "code": 500})

    # ============= 5. 异常日志 =============
    print("\n[5] 异常日志 (exc_info):")
    try:
        raise ValueError("模拟异常, 邮箱 user@example.com 泄露测试")
    except ValueError:
        logger.exception("捕获到异常", extra={"operation": "demo_error"})

    # ============= 6. PII 在 extra 字段脱敏 =============
    print("\n[6] PII 在 extra 字段自动脱敏:")
    logger.info("用户登录", extra={
        "user_email": "user@example.com",
        "user_phone": "13800138000",
        "ip": "10.0.0.1",
    })

    # ============= 7. 日志文件验证 =============
    print("\n[7] 日志文件验证:")
    log_files = sorted(Path(log_dir).glob("demo.log*"))
    print(f"  日志文件数: {len(log_files)}")
    if log_files:
        latest = log_files[-1]
        size = latest.stat().st_size
        print(f"  最新文件: {latest.name} ({size} bytes)")
        # 看前 3 条
        with open(latest, encoding="utf-8") as f:
            lines = [l for l in f.readlines() if l.strip()][-3:]
        for line in lines:
            try:
                d = json.loads(line)
                print(f"    [{d.get('level')}] {d.get('message', '')[:80]}")
                if "trace_id" in d:
                    print(f"      trace_id={d['trace_id'][:16]}, "
                          f"span_id={d.get('span_id', '')}")
                # 看脱敏
                for k, v in d.items():
                    if isinstance(v, str) and "[email]" in v:
                        print(f"      脱敏 [{k}]: {v[:60]}")
            except Exception:
                pass

    # ============= 8. 子 logger =============
    print("\n[8] 子 logger:")
    sub_loggers = ["mg.api", "mg.workflow", "mg.operator", "mg.detective", "mg.llm"]
    for name in sub_loggers:
        sl = get_logger(name)
        sl.init(log_dir=log_dir, log_file=f"{name.split('.')[-1]}.log",
                 console=False, level="INFO")
        sl.info(f"sub-logger {name} ready")
        print(f"  初始化: {name}")

    # ============= 9. 输出报告 =============
    out_p = Path("D:/MG_MGX/outputs/w132_logging.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    # 统计日志文件
    log_files = sorted(Path(log_dir).glob("*.log*"))
    log_stats = []
    for f in log_files:
        size = f.stat().st_size
        line_count = sum(1 for _ in open(f, encoding="utf-8"))
        log_stats.append({"name": f.name, "size": size, "lines": line_count})
    out_p.write_text(json.dumps({
        "ts": _now(),
        "pii_patterns": [p[0] for p in PII_PATTERNS],
        "n_test_inputs": len(test_inputs),
        "trace_id": tid,
        "log_files": log_stats,
        "total_log_lines": sum(s["lines"] for s in log_stats),
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()