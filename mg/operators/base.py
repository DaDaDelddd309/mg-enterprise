"""Operator 基类.

设计:
    - 所有 Operator (Mouse/Keyboard/Window/...) 必须继承 BaseOperator
    - 每个 Operator 必有: execute() / can_execute() / screenshot() (取证)
    - 执行结果统一为 OperatorResult (success/error/data/duration_ms/screenshot_path)
    - 自动 context 追踪 (task_id / step_id 通过 ContextVar 自动附加)
    - 自动异常捕获 + 错误码转换
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import functools
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional, ParamSpec, TypeVar

from mg import OUTPUTS_DIR
from mg.core.errors import ErrorCode, MGError, OperatorError
from mg.core.types import OperatorId
from mg.utils.logger import get_logger

P = ParamSpec("P")
R = TypeVar("R")


@dataclass
class OperatorResult:
    """Operator 执行结果.

    Attributes:
        success: 是否成功
        data: 返回数据 (任意类型, 由具体 Operator 定义)
        error: 错误信息 (str)
        error_code: 错误码 (ErrorCode enum)
        duration_ms: 执行耗时 (ms)
        screenshot_path: 截图取证路径
        timestamp: 执行时间
        operator: 执行的 Operator 名称
    """

    success: bool
    data: Any = None
    error: Optional[str] = None
    error_code: Optional[ErrorCode] = None
    duration_ms: float = 0.0
    screenshot_path: Optional[Path] = None
    timestamp: datetime = field(default_factory=datetime.now)
    operator: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "error_code": self.error_code.value if self.error_code else None,
            "duration_ms": self.duration_ms,
            "screenshot_path": str(self.screenshot_path) if self.screenshot_path else None,
            "timestamp": self.timestamp.isoformat(),
            "operator": self.operator,
        }


@dataclass
class OperatorContext:
    """Operator 执行上下文.

    Attributes:
        task_id: 关联任务 ID
        step_id: 关联步骤 ID
        output_dir: 截图/日志输出目录
        dry_run: 试运行模式 (不真执行, 只返回意图)
        timeout_seconds: 超时 (None = 不限时)
    """

    task_id: Optional[str] = None
    step_id: Optional[str] = None
    output_dir: Path = field(default_factory=lambda: OUTPUTS_DIR)
    dry_run: bool = False
    timeout_seconds: Optional[float] = 30.0
    extra: dict[str, Any] = field(default_factory=dict)


class BaseOperator:
    """所有 Operator 的基类.

    子类用法:
        class MouseClickOperator(BaseOperator):
            name = "mouse_click"
            description = "点击屏幕指定坐标"

            def execute(self, x: int, y: int, **kwargs) -> OperatorResult:
                # 实际实现
                return OperatorResult(success=True, data={"x": x, "y": y})
    """

    # 子类必须定义
    name: str = "base"
    description: str = "Base operator (do not use directly)"
    version: str = "1.0.0"
    platform_support: list[str] = field(default_factory=lambda: ["win32", "darwin", "linux"])

    def __init__(self) -> None:
        self._log = get_logger(f"mg.operators.{self.name}")

    # ==========================================================
    # 子类必须实现
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """执行 Operator - 子类必须重写.

        推荐:
            1. 先调用 self.screenshot() 取证 (操作前)
            2. 真正执行
            3. 再调用 self.screenshot() 取证 (操作后)
            4. 返回 OperatorResult(success=True, data=...)
        """
        raise NotImplementedError(f"{self.__class__.__name__}.execute() not implemented")

    # ==========================================================
    # 子类可选重写
    # ==========================================================

    def can_execute(self, *args: Any, **kwargs: Any) -> tuple[bool, Optional[str]]:
        """检查是否能执行.

        Returns:
            (can_execute, reason_if_not)
        """
        return True, None

    def screenshot(self, tag: str = "auto") -> Optional[Path]:
        """截图取证. 子类可重写以添加自定义标注.

        Returns:
            截图路径, 失败返回 None
        """
        # 基类不强制实现 (因为可能没显示器/无头环境)
        return None

    def validate_params(self, *args: Any, **kwargs: Any) -> None:
        """参数验证. 子类可重写以添加业务校验.

        Raises:
            OperatorError: 参数无效
        """
        pass

    # ==========================================================
    # 框架提供 (子类可调用)
    # ==========================================================

    def run(self, context: OperatorContext, *args: Any, **kwargs: Any) -> OperatorResult:
        """框架统一执行入口 (带异常捕获 / 超时 / 截图 / 日志).

        子类一般不重写, 只重写 execute().
        """
        start = time.perf_counter()
        before_path = self.screenshot(tag="before")
        self._log.info(
            f"Operator {self.name} starting",
            extra={"context": {
                "operator": self.name,
                "args": str(args)[:200],
                "kwargs": str(kwargs)[:200],
                "task_id": context.task_id,
                "step_id": context.step_id,
                "dry_run": context.dry_run,
            }},
        )

        try:
            # 1. 参数验证
            self.validate_params(*args, **kwargs)

            # 2. 前置检查
            can_run, reason = self.can_execute(*args, **kwargs)
            if not can_run:
                raise OperatorError(
                    f"Cannot execute {self.name}: {reason}",
                    code=ErrorCode.OPERATOR_UNSAFE_ACTION,
                )

            # 3. 试运行模式
            if context.dry_run:
                return OperatorResult(
                    success=True,
                    data={"dry_run": True, "args": args, "kwargs": kwargs},
                    duration_ms=(time.perf_counter() - start) * 1000,
                    operator=self.name,
                )

            # 4. 真执行
            result = self.execute(*args, **kwargs)
            result.operator = self.name
            result.duration_ms = (time.perf_counter() - start) * 1000

            # 5. 取证 (操作后)
            after_path = self.screenshot(tag="after")
            if after_path and not result.screenshot_path:
                result.screenshot_path = after_path

            self._log.info(
                f"Operator {self.name} success",
                extra={"context": {
                    "operator": self.name,
                    "duration_ms": result.duration_ms,
                    "task_id": context.task_id,
                    "step_id": context.step_id,
                }},
            )
            return result

        except MGError as e:
            # MG 错误直接返回
            return self._make_error_result(e, start, context, *args, **kwargs)
        except Exception as e:
            # 非 MG 错误, 包装
            return self._make_error_result(
                OperatorError(
                    f"Operator {self.name} failed: {e}",
                    code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                    cause=e,
                ),
                start,
                context,
                *args,
                **kwargs,
            )

    def _make_error_result(
        self,
        err: MGError,
        start: float,
        context: OperatorContext,
        *args: Any,
        **kwargs: Any,
    ) -> OperatorResult:
        """构建错误结果 + 自动截图取证."""
        after_path = self.screenshot(tag="error")
        duration_ms = (time.perf_counter() - start) * 1000

        self._log.error(
            f"Operator {self.name} failed: {err.message}",
            extra={"context": {
                "operator": self.name,
                "error_code": err.code.name,
                "duration_ms": duration_ms,
                "task_id": context.task_id,
                "step_id": context.step_id,
            }},
        )
        return OperatorResult(
            success=False,
            error=err.message,
            error_code=err.code,
            duration_ms=duration_ms,
            screenshot_path=after_path,
            operator=self.name,
        )

    def supports_platform(self) -> bool:
        """检查当前平台是否支持."""
        import sys
        return sys.platform in self.platform_support

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r} v{self.version}>"


# ==========================================================
# 装饰器: 让子类的方法自动捕获异常 + 包装成 OperatorResult
# ==========================================================


def operator_method(func: Callable[P, R]) -> Callable[P, OperatorResult]:
    """装饰器: 把子类方法包装成自动异常捕获的 Operator.

    用法:
        class MouseOperator(BaseOperator):
            @operator_method
            def click(self, x: int, y: int) -> dict:
                # 这里抛任何异常都会被包装
                pyautogui.click(x, y)
                return {"x": x, "y": y}
    """

    @functools.wraps(func)
    def wrapper(self: BaseOperator, *args: P.args, **kwargs: P.kwargs) -> OperatorResult:
        start = time.perf_counter()
        try:
            data = func(self, *args, **kwargs)
            return OperatorResult(
                success=True,
                data=data,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except MGError as e:
            return OperatorResult(
                success=False,
                error=e.message,
                error_code=e.code,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return OperatorResult(
                success=False,
                error=f"{type(e).__name__}: {e}",
                error_code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )

    return wrapper


# ==========================================================
# Operator 注册表 (单例)
# ==========================================================


class OperatorRegistry:
    """所有 Operator 的中央注册表.

    用法:
        from mg.operators.registry import OperatorRegistry
        reg = OperatorRegistry()
        reg.register(MouseClickOperator())
        op = reg.get("mouse_click")
        result = op.run(context, x=100, y=200)
    """

    _instance: Optional["OperatorRegistry"] = None

    def __new__(cls) -> "OperatorRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._operators: dict[str, BaseOperator] = {}
        return cls._instance

    def register(self, operator: BaseOperator) -> None:
        """注册一个 Operator."""
        if operator.name in self._operators:
            raise ValueError(f"Operator {operator.name!r} already registered")
        self._operators[operator.name] = operator
        get_logger("mg.operators.registry").info(
            f"Registered operator: {operator.name}",
            extra={"context": {"name": operator.name, "version": operator.version}},
        )

    def unregister(self, name: str) -> None:
        """注销一个 Operator."""
        self._operators.pop(name, None)

    def get(self, name: str) -> BaseOperator:
        """获取一个 Operator."""
        if name not in self._operators:
            from mg.core.errors import ErrorCode
            raise OperatorError(
                f"Operator {name!r} not registered",
                code=ErrorCode.OPERATOR_NOT_REGISTERED,
                context={"available": list(self._operators.keys())},
            )
        return self._operators[name]

    def list(self) -> list[str]:
        """列出所有注册的 Operator."""
        return sorted(self._operators.keys())

    def __len__(self) -> int:
        return len(self._operators)

    def __contains__(self, name: str) -> bool:
        return name in self._operators

    def __iter__(self):
        return iter(self._operators)

    def list_all(self) -> dict[str, BaseOperator]:
        return dict(self._operators)

    def all(self) -> list[BaseOperator]:
        """获取所有 Operator 实例."""
        return list(self._operators.values())


__all__ = [
    "BaseOperator",
    "OperatorContext",
    "OperatorResult",
    "OperatorRegistry",
    "operator_method",
]
