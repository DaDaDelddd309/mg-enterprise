"""核心异常体系.

设计:
    - 单一基类 MGError (所有 MG_MGX 异常的根)
    - 每个错误码对应一个异常类 (便于 except 捕获)
    - 每个错误有: code (4 位数字) + message (人话) + cause (原始异常)
    - 异常可序列化, 跨进程传输不会丢信息
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import traceback
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Any, Optional


class ErrorCode(IntEnum):
    """MG 错误码 (4 位: 千位=大类, 后三位=细分)."""

    # 1xxx: 配置错误
    CONFIG_NOT_FOUND = 1001
    CONFIG_INVALID_VALUE = 1002
    CONFIG_MISSING_REQUIRED = 1003

    # 2xxx: Operator 错误
    OPERATOR_NOT_REGISTERED = 2001
    OPERATOR_EXECUTION_FAILED = 2002
    OPERATOR_TIMEOUT = 2003
    OPERATOR_UNSAFE_ACTION = 2004
    OPERATOR_PLATFORM_UNSUPPORTED = 2005

    # 3xxx: Workflow 错误
    WORKFLOW_NOT_FOUND = 3001
    WORKFLOW_PARAMS_INVALID = 3002
    WORKFLOW_EXECUTION_FAILED = 3003
    WORKFLOW_CACHE_READ_ERROR = 3004
    WORKFLOW_INVALID_INPUT = 3005
    WORKFLOW_CIRCULAR_DEP = 3006
    WORKFLOW_STEP_FAILED = 3007
    WORKFLOW_STEP_TIMEOUT = 3008

    # 4xxx: Skeleton 错误
    SKELETON_NOT_FOUND = 4001
    SKELETON_VALIDATION_FAILED = 4002
    SKELETON_PIPELINE_FAILED = 4003

    # 5xxx: Detective 错误
    DETECTIVE_HONEYPOT_DETECTED = 5001
    DETECTIVE_CAPTCHA_UNSOLVABLE = 5002
    DETECTIVE_BLOCKED = 5003
    DETECTIVE_FINGERPRINT_MISMATCH = 5004

    # 6xxx: LLM 错误
    LLM_API_UNREACHABLE = 6001
    LLM_TIMEOUT = 6002
    LLM_RATE_LIMIT = 6003
    LLM_INVALID_RESPONSE = 6004
    LLM_CONTEXT_OVERFLOW = 6005

    # 7xxx: Task 错误
    TASK_NOT_FOUND = 7001
    TASK_EXECUTION_FAILED = 7002
    TASK_TIMEOUT = 7003
    TASK_CANCELLED_BY_USER = 7004

    # 8xxx: 安全错误
    SECURITY_PATH_TRAVERSAL = 8001
    SECURITY_COMMAND_INJECTION = 8002
    SECURITY_EVAL_USAGE = 8003
    SECURITY_PERMISSION_DENIED = 8004

    # 9xxx: 未知
    UNKNOWN = 9999


@dataclass
class MGError(Exception):
    """MG 基础异常.

    Attributes:
        code: 错误码 (ErrorCode)
        message: 人话错误描述
        cause: 原始异常 (如有)
        context: 额外上下文 (如 task_id, step_id)
        recoverable: 是否可自动恢复
        suggestion: 建议修复方案
    """

    code: ErrorCode
    message: str
    cause: Optional[BaseException] = None
    context: dict[str, Any] = field(default_factory=dict)
    recoverable: bool = True
    suggestion: str = ""
    timestamp: datetime = field(default_factory=datetime.now)

    def __str__(self) -> str:
        return f"[{self.code.name}({self.code.value})] {self.message}"

    def __repr__(self) -> str:
        return (
            f"MGError(code={self.code.name}, message={self.message!r}, "
            f"recoverable={self.recoverable})"
        )

    def full_traceback(self) -> str:
        """完整堆栈 (含 cause)."""
        if self.cause is None:
            return "".join(traceback.format_exception(type(self), self, self.__traceback__))
        return (
            "".join(traceback.format_exception(type(self), self, self.__traceback__))
            + "\nCause:\n"
            + "".join(traceback.format_exception(type(self.cause), self.cause, self.cause.__traceback__))
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code.value,
            "code_name": self.code.name,
            "message": self.message,
            "cause_type": type(self.cause).__name__ if self.cause else None,
            "cause_msg": str(self.cause) if self.cause else None,
            "context": self.context,
            "recoverable": self.recoverable,
            "suggestion": self.suggestion,
            "timestamp": self.timestamp.isoformat(),
        }


# ============================================================
# 错误码 → 异常类 的具体子类 (便于 except 捕获)
# ============================================================


class ConfigError(MGError):
    """配置错误 (1001-1099)."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.CONFIG_NOT_FOUND,
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, recoverable=False, **kwargs)


class OperatorError(MGError):
    """Operator 错误 (2001-2099)."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.OPERATOR_EXECUTION_FAILED,
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, **kwargs)


class WorkflowError(MGError):
    """Workflow 错误 (3001-3099)."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.WORKFLOW_EXECUTION_FAILED,
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, **kwargs)


class SkeletonError(MGError):
    """Skeleton 错误 (4001-4099)."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.SKELETON_PIPELINE_FAILED,
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, **kwargs)


class DetectiveError(MGError):
    """Detective 错误 (5001-5099)."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.DETECTIVE_BLOCKED,
        **kwargs: Any,
    ) -> None:
        # 反爬问题一般可恢复 (换代理/换平台)
        super().__init__(code=code, message=message, recoverable=True, **kwargs)


class LLMError(MGError):
    """LLM 错误 (6001-6099)."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.LLM_API_UNREACHABLE,
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, recoverable=True, **kwargs)


class TaskError(MGError):
    """Task 错误 (7001-7099)."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.TASK_EXECUTION_FAILED,
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, **kwargs)


class SecurityError(MGError):
    """安全错误 (8001-8099) - 不可自动恢复, 需用户介入."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.SECURITY_PERMISSION_DENIED,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            recoverable=False,
            suggestion="检查权限或调整安全策略",
            **kwargs,
        )


__all__ = [
    "ErrorCode",
    "MGError",
    "ConfigError",
    "OperatorError",
    "WorkflowError",
    "SkeletonError",
    "DetectiveError",
    "LLMError",
    "TaskError",
    "SecurityError",
]
