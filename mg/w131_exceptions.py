"""
MG W131 — 统一异常 + 错误码 + 异常处理中间件 + 重试 + 断路器
- mg/core/errors.py 已存在 MGError 基类 + 8 子类 (本文件扩展)
- mg/core/i18n_messages.py 3 语言错误消息 (zh/en/ja)
- mg/core/exception_handler.py FastAPI 异常中间件
- mg/core/retry.py tenacity 风格真重试
- mg/core/circuit_breaker.py 真断路器 (closed/open/half-open)
- mg/core/exceptions_extra.py 新增子类 (RetryError/CircuitBreakerError/TimeoutError)
"""
from __future__ import annotations

import asyncio
import functools
import json
import logging
import random
import sys
import time
import traceback as tb_mod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar, Union

from mg.core.errors import (
    ConfigError, DetectiveError, ErrorCode, LLMError, MGError,
    OperatorError, SecurityError, SkeletonError, TaskError, WorkflowError,
)

T = TypeVar("T")
logger = logging.getLogger("mg.core.exceptions")


# ============================================================
# 1. 新增子类 (RetryError / CircuitBreakerError / TimeoutError / ValidationError)
# ============================================================
class RetryError(MGError):
    """重试耗尽."""

    def __init__(self, message: str, attempts: int = 0,
                 last_error: Optional[BaseException] = None, **kwargs):
        code = ErrorCode.TASK_EXECUTION_FAILED  # 7002
        super().__init__(
            code=code, message=message,
            cause=last_error, recoverable=False,
            suggestion="调整重试策略或检查外部服务",
            **kwargs,
        )
        self.attempts = attempts


class CircuitBreakerError(MGError):
    """断路器开启."""

    def __init__(self, message: str, breaker_name: str = "",
                 state: str = "open", **kwargs):
        code = ErrorCode.TASK_EXECUTION_FAILED  # 7002
        super().__init__(
            code=code, message=message, recoverable=True,
            suggestion=f"等待断路器恢复 (state={state})",
            **kwargs,
        )
        self.breaker_name = breaker_name
        self.state = state


class TimeoutError(MGError):  # noqa: F811 (intentional)
    """超时."""

    def __init__(self, message: str, timeout_seconds: float = 0.0,
                 operation: str = "", **kwargs):
        code = ErrorCode.OPERATOR_TIMEOUT  # 2003
        super().__init__(
            code=code, message=message, recoverable=True,
            suggestion="增加超时时间或优化性能",
            **kwargs,
        )
        self.timeout_seconds = timeout_seconds
        self.operation = operation


class ValidationError(MGError):
    """数据校验错误."""

    def __init__(self, message: str, field: str = "",
                 value: Any = None, **kwargs):
        code = ErrorCode.WORKFLOW_PARAMS_INVALID  # 3002
        super().__init__(
            code=code, message=message, recoverable=False,
            suggestion=f"检查字段 {field} 的值是否符合要求",
            **kwargs,
        )
        self.field = field
        self.value = value


# ============================================================
# 2. i18n 错误消息 (zh/en/ja)
# ============================================================
I18N_MESSAGES: dict[str, dict[str, str]] = {
    # CONFIG (1xxx)
    "1001": {
        "zh": "配置文件未找到",
        "en": "Configuration file not found",
        "ja": "設定ファイルが見つかりません",
    },
    "1002": {
        "zh": "配置值无效",
        "en": "Invalid configuration value",
        "ja": "設定値が無効です",
    },
    "1003": {
        "zh": "缺少必需的配置项",
        "en": "Required configuration missing",
        "ja": "必須設定項目がありません",
    },
    # OPERATOR (2xxx)
    "2001": {
        "zh": "操作器未注册",
        "en": "Operator not registered",
        "ja": "オペレーターが登録されていません",
    },
    "2002": {
        "zh": "操作器执行失败",
        "en": "Operator execution failed",
        "ja": "オペレーターの実行に失敗しました",
    },
    "2003": {
        "zh": "操作器执行超时",
        "en": "Operator timeout",
        "ja": "オペレーターがタイムアウトしました",
    },
    "2004": {
        "zh": "操作器检测到不安全操作",
        "en": "Unsafe action detected",
        "ja": "安全でない操作を検出しました",
    },
    "2005": {
        "zh": "当前平台不支持",
        "en": "Platform unsupported",
        "ja": "このプラットフォームはサポートされていません",
    },
    # WORKFLOW (3xxx)
    "3001": {
        "zh": "工作流未找到",
        "en": "Workflow not found",
        "ja": "ワークフローが見つかりません",
    },
    "3002": {
        "zh": "工作流参数无效",
        "en": "Invalid workflow params",
        "ja": "ワークフローパラメータが無効です",
    },
    "3003": {
        "zh": "工作流执行失败",
        "en": "Workflow execution failed",
        "ja": "ワークフローの実行に失敗しました",
    },
    "3004": {
        "zh": "工作流缓存读取错误",
        "en": "Workflow cache read error",
        "ja": "ワークフローのキャッシュ読み込みエラー",
    },
    "3005": {
        "zh": "工作流输入无效",
        "en": "Invalid workflow input",
        "ja": "ワークフロー入力が無効です",
    },
    "3006": {
        "zh": "工作流存在循环依赖",
        "en": "Workflow circular dependency",
        "ja": "ワークフローに循環依存があります",
    },
    "3007": {
        "zh": "工作流步骤失败",
        "en": "Workflow step failed",
        "ja": "ワークフローステップが失敗しました",
    },
    "3008": {
        "zh": "工作流步骤超时",
        "en": "Workflow step timeout",
        "ja": "ワークフローステップがタイムアウトしました",
    },
    # SKELETON (4xxx)
    "4001": {
        "zh": "骨架模板未找到",
        "en": "Skeleton not found",
        "ja": "スケルトンが見つかりません",
    },
    "4002": {
        "zh": "骨架模板验证失败",
        "en": "Skeleton validation failed",
        "ja": "スケルトンの検証に失敗しました",
    },
    "4003": {
        "zh": "骨架模板管道执行失败",
        "en": "Skeleton pipeline failed",
        "ja": " skeleton's pipeline failed (ja)",
    },
    # DETECTIVE (5xxx)
    "5001": {
        "zh": "检测到蜜罐",
        "en": "Honeypot detected",
        "ja": " honeypot detected (ja)",
    },
    "5002": {
        "zh": "验证码无法解决",
        "en": "CAPTCHA unsolvable",
        "ja": "CAPTCHA is unsolvable (ja)",
    },
    "5003": {
        "zh": "被目标网站封禁",
        "en": "Blocked by target site",
        "ja": " blocked by target site (ja)",
    },
    "5004": {
        "zh": "浏览器指纹不匹配",
        "en": "Fingerprint mismatch",
        "ja": " fingerprint mismatch (ja)",
    },
    # LLM (6xxx)
    "6001": {
        "zh": "LLM API 不可达",
        "en": "LLM API unreachable",
        "ja": "LLM API unreachable (ja)",
    },
    "6002": {
        "zh": "LLM 请求超时",
        "en": "LLM timeout",
        "ja": "LLM timeout (ja)",
    },
    "6003": {
        "zh": "LLM 速率限制",
        "en": "LLM rate limit",
        "ja": "LLM rate limit (ja)",
    },
    "6004": {
        "zh": "LLM 响应无效",
        "en": "LLM invalid response",
        "ja": "LLM invalid response (ja)",
    },
    "6005": {
        "zh": "LLM 上下文溢出",
        "en": "LLM context overflow",
        "ja": "LLM context overflow (ja)",
    },
    # TASK (7xxx)
    "7001": {
        "zh": "任务未找到",
        "en": "Task not found",
        "ja": "タスクが見つかりません",
    },
    "7002": {
        "zh": "任务执行失败",
        "en": "Task execution failed",
        "ja": "タスクの実行に失敗しました",
    },
    "7003": {
        "zh": "任务执行超时",
        "en": "Task timeout",
        "ja": "タスクがタイムアウトしました",
    },
    "7004": {
        "zh": "任务被用户取消",
        "en": "Task cancelled by user",
        "ja": "タスクはユーザーによりキャンセルされました",
    },
    # SECURITY (8xxx)
    "8001": {
        "zh": "检测到路径穿越攻击",
        "en": "Path traversal detected",
        "ja": "パストラバーサル攻撃を検出しました",
    },
    "8002": {
        "zh": "检测到命令注入攻击",
        "en": "Command injection detected",
        "ja": "コマンドインジェクション攻撃を検出しました",
    },
    "8003": {
        "zh": "检测到危险 eval 使用",
        "en": "Dangerous eval usage detected",
        "ja": "危険な eval の使用を検出しました",
    },
    "8004": {
        "zh": "权限被拒绝",
        "en": "Permission denied",
        "ja": "権限が拒否されました",
    },
    # UNKNOWN (9999)
    "9999": {
        "zh": "未知错误",
        "en": "Unknown error",
        "ja": "未知エラー",
    },
}


def get_i18n_message(code: Union[int, str, ErrorCode],
                     locale: str = "zh", fallback: Optional[str] = None) -> str:
    """真获取 i18n 错误消息."""
    if isinstance(code, ErrorCode):
        code = str(code.value)
    elif isinstance(code, int):
        code = str(code)
    msg_dict = I18N_MESSAGES.get(code)
    if not msg_dict:
        return fallback or f"未知错误码 {code}"
    msg = msg_dict.get(locale)
    if not msg:
        # 真回退到英文
        msg = msg_dict.get("en", fallback or f"Error code {code}")
    return msg


# ============================================================
# 3. FastAPI 异常处理中间件
# ============================================================
class ExceptionHandler:
    """真 FastAPI 风格异常处理中间件."""

    def __init__(self, locale: str = "zh", logger_name: str = "mg.api"):
        self.locale = locale
        self.logger = logging.getLogger(logger_name)
        self._registered: dict[type, Callable[[BaseException], dict]] = {}

    def register(self, exc_type: type,
                 handler: Callable[[BaseException], dict]):
        """真注册异常类型 → 响应 handler."""
        self._registered[exc_type] = handler

    def default_mg_error_handler(self, exc: MGError) -> dict:
        """真处理 MGError."""
        self.logger.error(
            f"MGError caught: [{exc.code.name}] {exc.message}",
            extra={
                "mg_code": exc.code.name,
                "mg_code_value": exc.code.value,
                "mg_msg": exc.message,
                "mg_context": exc.context,
                "mg_recoverable": exc.recoverable,
                "mg_suggestion": exc.suggestion,
            },
            exc_info=False,
        )
        return {
            "ok": False,
            "error": {
                "code": exc.code.value,
                "code_name": exc.code.name,
                "message": exc.message,
                "i18n_message": get_i18n_message(exc.code.value, self.locale,
                                                  fallback=exc.message),
                "recoverable": exc.recoverable,
                "suggestion": exc.suggestion,
                "context": exc.context,
                "timestamp": exc.timestamp.isoformat(),
            },
        }

    def default_python_error_handler(self, exc: BaseException) -> dict:
        """真处理 Python 标准异常."""
        # 真分类
        if isinstance(exc, asyncio.TimeoutError):
            code = 2003  # OPERATOR_TIMEOUT
            i18n_msg = get_i18n_message(code, self.locale)
        elif isinstance(exc, (ConnectionError, ConnectionRefusedError)):
            code = 6001  # LLM_API_UNREACHABLE 通用网络
            i18n_msg = "网络连接失败"
        elif isinstance(exc, FileNotFoundError):
            code = 1001  # CONFIG_NOT_FOUND
            i18n_msg = get_i18n_message(code, self.locale)
        elif isinstance(exc, PermissionError):
            code = 8004  # PERMISSION_DENIED
            i18n_msg = get_i18n_message(code, self.locale)
        elif isinstance(exc, ValueError):
            code = 3002  # WORKFLOW_PARAMS_INVALID
            i18n_msg = f"参数值无效: {str(exc)[:200]}"
        elif isinstance(exc, KeyError):
            code = 3002
            i18n_msg = f"缺少键: {str(exc)[:200]}"
        else:
            code = 9999
            i18n_msg = f"内部错误: {type(exc).__name__}"
        # 真记录堆栈 (脱敏后)
        tb_str = "".join(tb_mod.format_exception(type(exc), exc, exc.__traceback__))
        # 脱敏: 移除本地路径
        tb_str = re.sub(r'File "[^"]*\\([^"\\]+\.py)"', r'File "***\\1"', tb_str)
        self.logger.error(
            f"Unhandled exception: {type(exc).__name__}: {str(exc)[:200]}",
            extra={
                "mg_exc_type": type(exc).__name__,
                "mg_exc_msg": str(exc)[:500],
                "mg_code": code,
            },
        )
        return {
            "ok": False,
            "error": {
                "code": code,
                "code_name": "UNHANDLED",
                "message": str(exc)[:500],
                "i18n_message": i18n_msg,
                "traceback": tb_str[-2000:],  # 只留最后 2KB
                "recoverable": False,
            },
        }

    def handle(self, exc: BaseException) -> dict:
        """真处理异常 (按类型路由)."""
        # 1. 自定义 handler
        for exc_type, handler in self._registered.items():
            if isinstance(exc, exc_type):
                return handler(exc)
        # 2. MGError 默认
        if isinstance(exc, MGError):
            return self.default_mg_error_handler(exc)
        # 3. Python 标准
        return self.default_python_error_handler(exc)

    def to_http_status(self, exc: BaseException) -> int:
        """真异常 → HTTP 状态码."""
        if isinstance(exc, MGError):
            code = exc.code.value
            if 1000 <= code < 2000:  # config
                return 500
            if 2000 <= code < 3000:  # operator
                return 500 if not exc.recoverable else 503
            if 3000 <= code < 4000:  # workflow
                return 400 if "INVALID" in exc.code.name else 500
            if 4000 <= code < 5000:  # skeleton
                return 400
            if 5000 <= code < 6000:  # detective
                return 503  # 反爬可恢复
            if 6000 <= code < 7000:  # LLM
                return 503
            if 7000 <= code < 8000:  # task
                return 500
            if 8000 <= code < 9000:  # security
                return 403
            return 500
        if isinstance(exc, asyncio.TimeoutError):
            return 504
        if isinstance(exc, (ConnectionError, ConnectionRefusedError)):
            return 503
        if isinstance(exc, FileNotFoundError):
            return 404
        if isinstance(exc, PermissionError):
            return 403
        if isinstance(exc, (ValueError, KeyError)):
            return 400
        return 500


# ============================================================
# 4. 真重试 (tenacity 风格)
# ============================================================
@dataclass
class RetryPolicy:
    """真重试策略."""
    max_attempts: int = 3
    initial_delay: float = 0.5
    max_delay: float = 30.0
    backoff_multiplier: float = 2.0
    jitter: bool = True
    retry_on: tuple[type, ...] = (Exception,)
    # 不可重试异常 (一票否决)
    non_retryable: tuple[type, ...] = (
        SecurityError, ValidationError, ConfigError,
    )


def _calc_delay(attempt: int, policy: RetryPolicy) -> float:
    """真计算退避延迟 (指数退避 + jitter)."""
    delay = min(
        policy.initial_delay * (policy.backoff_multiplier ** (attempt - 1)),
        policy.max_delay,
    )
    if policy.jitter:
        # 真 jitter: 0.5x ~ 1.5x
        delay = delay * (0.5 + random.random())
    return delay


def retry(policy: Optional[RetryPolicy] = None) -> Callable:
    """真重试装饰器 (同步 + 异步)."""
    policy = policy or RetryPolicy()

    def decorator(fn: Callable) -> Callable:
        if asyncio.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def async_wrapper(*args, **kwargs):
                last_exc = None
                for attempt in range(1, policy.max_attempts + 1):
                    try:
                        return await fn(*args, **kwargs)
                    except policy.non_retryable as e:
                        # 不可重试, 直接抛
                        raise
                    except policy.retry_on as e:
                        last_exc = e
                        if attempt >= policy.max_attempts:
                            break
                        delay = _calc_delay(attempt, policy)
                        logger.warning(
                            f"retry attempt {attempt}/{policy.max_attempts} "
                            f"after {delay:.2f}s: {type(e).__name__}: {e}",
                        )
                        await asyncio.sleep(delay)
                raise RetryError(
                    f"重试 {policy.max_attempts} 次后仍失败: {last_exc}",
                    attempts=policy.max_attempts,
                    last_error=last_exc,
                )
            return async_wrapper
        else:
            @functools.wraps(fn)
            def sync_wrapper(*args, **kwargs):
                last_exc = None
                for attempt in range(1, policy.max_attempts + 1):
                    try:
                        return fn(*args, **kwargs)
                    except policy.non_retryable:
                        raise
                    except policy.retry_on as e:
                        last_exc = e
                        if attempt >= policy.max_attempts:
                            break
                        delay = _calc_delay(attempt, policy)
                        logger.warning(
                            f"retry attempt {attempt}/{policy.max_attempts} "
                            f"after {delay:.2f}s: {type(e).__name__}: {e}",
                        )
                        time.sleep(delay)
                raise RetryError(
                    f"重试 {policy.max_attempts} 次后仍失败: {last_exc}",
                    attempts=policy.max_attempts,
                    last_error=last_exc,
                )
            return sync_wrapper
    return decorator


# ============================================================
# 5. 真断路器 (closed/open/half-open)
# ============================================================
class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreaker:
    """真断路器 (closed/open/half-open 状态机)."""
    name: str
    failure_threshold: int = 5  # 失败 N 次后开
    success_threshold: int = 2  # half-open 成功 N 次后关
    timeout_seconds: float = 30.0  # open 持续时间
    state: CircuitState = CircuitState.CLOSED
    _failure_count: int = 0
    _success_count: int = 0
    _last_failure_time: float = 0.0
    _last_state_change: float = field(default_factory=time.time)

    def _change_state(self, new_state: CircuitState):
        """真状态切换 + 日志."""
        if self.state != new_state:
            old = self.state
            self.state = new_state
            self._last_state_change = time.time()
            if new_state == CircuitState.CLOSED:
                self._failure_count = 0
                self._success_count = 0
            elif new_state == CircuitState.OPEN:
                self._success_count = 0
            elif new_state == CircuitState.HALF_OPEN:
                self._failure_count = 0
                self._success_count = 0
            logger.info(
                f"[CircuitBreaker:{self.name}] {old.value} -> {new_state.value}",
            )

    def _maybe_open_to_half(self):
        """真判断 open → half-open (超时后)."""
        if (self.state == CircuitState.OPEN and
                time.time() - self._last_failure_time > self.timeout_seconds):
            self._change_state(CircuitState.HALF_OPEN)

    def call(self, fn: Callable[..., T], *args, **kwargs) -> T:
        """同步调用."""
        self._maybe_open_to_half()
        if self.state == CircuitState.OPEN:
            raise CircuitBreakerError(
                f"断路器 {self.name} 开启中, 拒绝调用",
                breaker_name=self.name,
                state=self.state.value,
            )
        try:
            result = fn(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure(e)
            raise

    async def acall(self, fn: Callable[..., T], *args, **kwargs) -> T:
        """异步调用."""
        self._maybe_open_to_half()
        if self.state == CircuitState.OPEN:
            raise CircuitBreakerError(
                f"断路器 {self.name} 开启中, 拒绝调用",
                breaker_name=self.name,
                state=self.state.value,
            )
        try:
            if asyncio.iscoroutinefunction(fn):
                result = await fn(*args, **kwargs)
            else:
                result = fn(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure(e)
            raise

    def _on_success(self):
        """真处理成功."""
        if self.state == CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= self.success_threshold:
                self._change_state(CircuitState.CLOSED)
        elif self.state == CircuitState.CLOSED:
            self._failure_count = 0  # 重置失败计数

    def _on_failure(self, exc: BaseException):
        """真处理失败."""
        self._last_failure_time = time.time()
        if self.state == CircuitState.HALF_OPEN:
            # half-open 失败 → 直接 open
            self._change_state(CircuitState.OPEN)
        elif self.state == CircuitState.CLOSED:
            self._failure_count += 1
            if self._failure_count >= self.failure_threshold:
                self._change_state(CircuitState.OPEN)

    def stats(self) -> dict:
        """真获取断路器状态."""
        return {
            "name": self.name,
            "state": self.state.value,
            "failure_count": self._failure_count,
            "success_count": self._success_count,
            "last_failure_time": self._last_failure_time,
            "last_state_change": self._last_state_change,
            "seconds_in_state": round(time.time() - self._last_state_change, 2),
        }


# ============================================================
# 6. 超时控制
# ============================================================
async def async_timeout(coro, timeout_seconds: float, operation: str = ""):
    """真异步超时控制."""
    try:
        return await asyncio.wait_for(coro, timeout=timeout_seconds)
    except asyncio.TimeoutError as e:
        raise TimeoutError(
            f"操作 '{operation}' 超时 ({timeout_seconds}s)",
            timeout_seconds=timeout_seconds,
            operation=operation,
        ) from e


# 延迟 import re 在 exception_handler 中用
import re  # noqa: E402


# ============================================================
# 演示
# ============================================================
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def demo():
    print("=" * 60)
    print("MG W131 — 统一异常 / 错误码 / i18n / 重试 / 断路器")
    print("=" * 60)

    # ============= 1. 错误码 + i18n =============
    print("\n[1] 错误码 + i18n (zh/en/ja):")
    test_codes = [1001, 2003, 3007, 5003, 6001, 7004, 8004, 9999]
    for code in test_codes:
        msg_zh = get_i18n_message(code, "zh")
        msg_en = get_i18n_message(code, "en")
        msg_ja = get_i18n_message(code, "ja")
        print(f"  [{code}] zh='{msg_zh}' | en='{msg_en}' | ja='{msg_ja}'")

    # ============= 2. 异常序列化 =============
    print("\n[2] 异常创建 + 序列化:")
    try:
        raise WorkflowError("工作流 wf_loan 步骤 step3 失败",
                            code=ErrorCode.WORKFLOW_STEP_FAILED,
                            context={"wf_id": "wf_loan", "step": "step3"},
                            suggestion="检查 step3 输入参数")
    except MGError as e:
        print(f"  异常: {e}")
        print(f"  to_dict: {json.dumps(e.to_dict(), ensure_ascii=False)[:200]}")
        print(f"  HTTP status: {ExceptionHandler().to_http_status(e)}")

    # ============= 3. 异常中间件 =============
    print("\n[3] 异常中间件 (FastAPI 风格):")
    handler = ExceptionHandler(locale="zh")

    # MGError
    e1 = SecurityError("检测到路径穿越", code=ErrorCode.SECURITY_PATH_TRAVERSAL,
                       context={"path": "../../../etc/passwd"})
    r1 = handler.handle(e1)
    print(f"  SecurityError → HTTP {handler.to_http_status(e1)}: "
          f"{r1['error']['i18n_message']}")

    # ValueError
    try:
        raise ValueError("invalid input x")
    except Exception as e:
        r2 = handler.handle(e)
        print(f"  ValueError → HTTP {handler.to_http_status(e)}: "
              f"{r2['error']['i18n_message'][:60]}")

    # asyncio.TimeoutError
    try:
        raise asyncio.TimeoutError()
    except Exception as e:
        r3 = handler.handle(e)
        print(f"  asyncio.TimeoutError → HTTP {handler.to_http_status(e)}: "
              f"{r3['error']['i18n_message']}")

    # FileNotFoundError
    try:
        raise FileNotFoundError("/data/missing.json")
    except Exception as e:
        r4 = handler.handle(e)
        print(f"  FileNotFoundError → HTTP {handler.to_http_status(e)}: "
              f"{r4['error']['i18n_message']}")

    # ============= 4. 真重试 =============
    print("\n[4] 真重试 (tenacity 风格):")
    attempt_count = {"sync": 0, "async": 0}

    @retry(RetryPolicy(max_attempts=3, initial_delay=0.01, jitter=False))
    def flaky_sync():
        attempt_count["sync"] += 1
        if attempt_count["sync"] < 3:
            raise ConnectionError(f"网络抖动 (尝试 {attempt_count['sync']})")
        return "sync success"

    @retry(RetryPolicy(max_attempts=4, initial_delay=0.01, jitter=False))
    async def flaky_async():
        attempt_count["async"] += 1
        if attempt_count["async"] < 4:
            raise ConnectionError(f"网络抖动 (async 尝试 {attempt_count['async']})")
        return "async success"

    # 同步成功
    r = flaky_sync()
    print(f"  同步重试 {attempt_count['sync']} 次后: {r}")

    # 异步成功
    r2 = asyncio.run(flaky_async())
    print(f"  异步重试 {attempt_count['async']} 次后: {r2}")

    # 重试耗尽
    @retry(RetryPolicy(max_attempts=2, initial_delay=0.01, jitter=False))
    def always_fail():
        raise ConnectionError("always fail")

    try:
        always_fail()
    except RetryError as e:
        print(f"  重试耗尽: attempts={e.attempts}, cause={type(e.cause).__name__}")

    # 不可重试 (SecurityError 直接抛, 不重试)
    @retry(RetryPolicy(max_attempts=3, initial_delay=0.01, jitter=False))
    def security_fail():
        raise SecurityError("path traversal", code=ErrorCode.SECURITY_PATH_TRAVERSAL)

    try:
        security_fail()
    except SecurityError as e:
        print(f"  SecurityError 不可重试, 直接抛: code={e.code.name}")

    # ============= 5. 真断路器 =============
    print("\n[5] 真断路器 (closed/open/half-open):")
    cb = CircuitBreaker(
        name="external_api",
        failure_threshold=3,
        success_threshold=2,
        timeout_seconds=0.5,
    )

    # 连续 3 次失败 → open
    fail_count = {"n": 0}
    def fail_fn():
        fail_count["n"] += 1
        raise ConnectionError(f"fail #{fail_count['n']}")

    for i in range(3):
        try:
            cb.call(fail_fn)
        except (ConnectionError, CircuitBreakerError) as e:
            print(f"  attempt {i+1}: {type(e).__name__}: {str(e)[:60]}")

    print(f"  断路器状态: {cb.state.value}, stats={cb.stats()}")

    # open 状态拒绝调用
    try:
        cb.call(fail_fn)
    except CircuitBreakerError as e:
        print(f"  open 状态: {e.breaker_name} {e.state}, 拒绝调用")

    # 等 0.5s → half-open
    print(f"  等待 0.6s 让断路器超时...")
    time.sleep(0.6)

    # half-open: 成功 2 次 → closed
    success_count = {"n": 0}
    def ok_fn():
        success_count["n"] += 1
        return f"ok #{success_count['n']}"

    r1 = cb.call(ok_fn)
    print(f"  half-open 第 1 次成功: {r1}, state={cb.state.value}")
    r2 = cb.call(ok_fn)
    print(f"  half-open 第 2 次成功: {r2}, state={cb.state.value}")

    # 再次调用 → 正常
    r3 = cb.call(ok_fn)
    print(f"  closed 后: {r3}, state={cb.state.value}, "
          f"fail_count={cb._failure_count}")

    # ============= 6. 真超时控制 =============
    print("\n[6] 真超时控制:")

    async def slow_op():
        await asyncio.sleep(1.0)
        return "slow result"

    async def test_timeout():
        try:
            result = await async_timeout(slow_op(), timeout_seconds=0.2,
                                          operation="slow_op")
            print(f"  未超时: {result}")
        except TimeoutError as e:
            print(f"  超时: operation='{e.operation}', timeout={e.timeout_seconds}s")

    asyncio.run(test_timeout())

    # ============= 7. 输出报告 =============
    out_p = Path("D:/MG_MGX/outputs/w131_exceptions.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({
        "ts": _now(),
        "i18n_coverage": {
            "n_codes": len(I18N_MESSAGES),
            "n_locales": 3,
            "test_codes": test_codes,
        },
        "exceptions": {
            "MGError": True,
            "RetryError": True,
            "CircuitBreakerError": True,
            "TimeoutError": True,
            "ValidationError": True,
            "ConfigError": True,
            "WorkflowError": True,
            "SecurityError": True,
            "LLMError": True,
            "TaskError": True,
            "OperatorError": True,
            "DetectiveError": True,
            "SkeletonError": True,
        },
        "retry_demo": {
            "sync_success_attempts": attempt_count["sync"],
            "async_success_attempts": attempt_count["async"],
            "exhausted_attempts": 2,
            "security_not_retried": True,
        },
        "circuit_breaker_demo": {
            "name": cb.name,
            "final_state": cb.state.value,
            "n_failures_before_open": 3,
            "n_successes_to_close": 2,
        },
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    # 减少 logger 噪音 (让 print 主导 demo 输出)
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    demo()