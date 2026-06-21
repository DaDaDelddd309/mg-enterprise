"""BaseWorkflow - 工作流抽象基类.

设计:
    - 步骤声明: list[WorkflowStep]
    - 输入输出: pydantic BaseModel schema
    - 上下文: WorkflowContext (共享变量 + 截图 + trace)
    - 缓存键: 自动 hash(inputs) → 缓存结果
    - 重试: 单步可配 max_retries + backoff
    - 回放: WorkflowResult 完整保存 trace
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import functools
import hashlib
import inspect
import json
import time
import traceback
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

from pydantic import BaseModel, Field

from mg.core.errors import ErrorCode, OperatorError
from mg.core.types import LogLevel
from mg.utils.logger import get_logger


_log = get_logger(__name__)


# ==========================================================
# 枚举
# ==========================================================

class WorkflowStatus(str, Enum):
    """工作流状态."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"  # 部分步骤成功
    CACHED = "cached"
    CANCELLED = "cancelled"


class StepStatus(str, Enum):
    """步骤状态."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    CACHED = "cached"


# ==========================================================
# 数据类
# ==========================================================

@dataclass
class WorkflowStep:
    """工作流步骤.

    Attributes:
        name: 步骤名 (唯一)
        action: 步骤函数 (可同步/异步, 输入 context + params, 输出 dict)
        depends_on: 依赖的步骤名列表
        max_retries: 最大重试次数 (默认 0)
        backoff: 重试退避秒数 (默认 1.0, 指数增长)
        timeout: 步骤超时 (秒, None=不限)
        cache_ttl: 缓存 TTL (秒, None=不缓存)
        critical: 是否关键步骤 (失败=整体失败)
    """
    name: str
    action: Callable[..., Any]
    depends_on: list[str] = field(default_factory=list)
    max_retries: int = 0
    backoff: float = 1.0
    timeout: Optional[float] = None
    cache_ttl: Optional[int] = None
    critical: bool = True


@dataclass
class StepResult:
    """单步执行结果."""
    name: str
    status: StepStatus
    output: Any = None
    error: Optional[str] = None
    error_code: Optional[int] = None
    duration_ms: float = 0.0
    retries: int = 0
    cached: bool = False
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    screenshot_path: Optional[str] = None


@dataclass
class WorkflowContext:
    """工作流执行上下文 (跨步骤共享).

    用法:
        ctx = WorkflowContext(inputs={...})
        ctx.set("user_name", "alice")
        name = ctx.get("user_name", default="bob")
        ctx.screenshot("after_login", path)
    """
    workflow_name: str
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)  # 步骤输出
    variables: dict[str, Any] = field(default_factory=dict)  # 中间变量
    screenshots: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    started_at: datetime = field(default_factory=datetime.now)

    def get(self, key: str, default: Any = None) -> Any:
        """获取变量."""
        return self.variables.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """设置变量."""
        self.variables[key] = value

    def screenshot(self, tag: str, path: str | Path) -> str:
        """记录截图."""
        p = str(path)
        self.screenshots.append(p)
        _log.debug(f"[{self.workflow_name}] screenshot[{tag}]: {p}")
        return p

    def to_dict(self) -> dict[str, Any]:
        """序列化 (用于 trace/缓存)."""
        return {
            "workflow_name": self.workflow_name,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "variables": self.variables,
            "screenshots": self.screenshots,
            "metadata": self.metadata,
            "started_at": self.started_at.isoformat(),
        }


@dataclass
class WorkflowResult:
    """工作流执行结果."""
    workflow_name: str
    status: WorkflowStatus
    inputs: dict[str, Any]
    outputs: dict[str, Any]
    step_results: list[StepResult] = field(default_factory=list)
    error: Optional[str] = None
    error_code: Optional[int] = None
    duration_ms: float = 0.0
    cached: bool = False
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None

    @property
    def success(self) -> bool:
        return self.status in (WorkflowStatus.SUCCESS, WorkflowStatus.CACHED, WorkflowStatus.PARTIAL)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_name": self.workflow_name,
            "status": self.status.value,
            "success": self.success,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "step_results": [
                {
                    "name": sr.name,
                    "status": sr.status.value,
                    "output": sr.output,
                    "error": sr.error,
                    "duration_ms": sr.duration_ms,
                    "retries": sr.retries,
                    "cached": sr.cached,
                }
                for sr in self.step_results
            ],
            "error": self.error,
            "error_code": self.error_code,
            "duration_ms": self.duration_ms,
            "cached": self.cached,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
        }


# ==========================================================
# 抽象基类
# ==========================================================

class BaseWorkflow(ABC):
    """工作流抽象基类.

    子类必须:
        1. 定义 name / description / version
        2. 定义 input_schema / output_schema (pydantic BaseModel)
        3. 实现 define_steps() 返回 list[WorkflowStep]
        可选:
            - cache_ttl: 默认缓存 TTL (None=不缓存)
            - max_duration: 总超时

    自动注册: 子类化时自动注册到 WorkflowRegistry.
    """

    # 元数据
    name: str = ""
    description: str = ""
    version: str = "1.0.0"
    category: str = "general"  # query / resource / auto / media / data
    stealth: int = 0  # 反爬等级 0-3
    tags: list[str] = []  # 分类标签, 用于意图路由

    # Schema (子类覆盖) - 默认是空的 Pydantic 模型 (接受任意输入)
    input_schema: type[BaseModel] = None  # type: ignore[assignment]
    output_schema: Optional[type[BaseModel]] = None

    # 默认行为
    cache_ttl: Optional[int] = None  # 全局缓存 TTL (秒)
    max_duration: Optional[float] = None  # 全局超时 (秒)
    fail_fast: bool = True  # 关键步骤失败立即中止

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """子类化时自动注册到 WorkflowRegistry.

        同时自动绑定 input_schema / output_schema:
        1. 如果子类没显式设 input_schema, 在同模块找 XxxInput 类自动绑
        2. 如果子类没显式设 output_schema, 在同模块找 XxxOutput 类自动绑
        """
        super().__init_subclass__(**kwargs)
        # 只处理有 name 的具体类
        if cls.__name__ == "BaseWorkflow":
            return
        # 1. 自动绑定 input_schema / output_schema
        try:
            import sys as _sys
            mod = _sys.modules.get(cls.__module__)
            if mod is not None:
                # 找 XxxInput
                if getattr(cls, "input_schema", None) is None:
                    expected_in = cls.__name__.replace("Workflow", "Input").replace("Workflow", "Input")
                    # 也试 "Input" 后缀
                    for attr_name in dir(mod):
                        attr = getattr(mod, attr_name, None)
                        if (isinstance(attr, type) and
                                issubclass(attr, BaseModel) and
                                attr is not BaseModel and
                                not attr.__name__.endswith("Output")):
                            # 启发式匹配
                            if attr.__name__ == expected_in or attr.__name__ == cls.__name__.replace("Workflow", "Input"):
                                cls.input_schema = attr
                                break
                            # 也匹配名字前缀 (CSVStatsWorkflow -> CSVStatsInput)
                            cls_name_no_wf = cls.__name__.replace("Workflow", "")
                            attr_name_no_in = attr.__name__.replace("Input", "")
                            # 标准化: 移除 Query/Workflow/Work 等后缀
                            cls_norm = cls_name_no_wf.replace("Query", "").replace("Work", "")
                            # 取首字母缩写 (TextToSpeech -> tts)
                            import re as _re
                            initials = "".join(part[0].lower() for part in _re.findall(r"[A-Z][a-z]*", cls_name_no_wf) if part)
                            if cls_name_no_wf and (
                                attr_name_no_in.startswith(cls_name_no_wf)
                                or cls_name_no_wf.startswith(attr_name_no_in)  # FlightQueryWorkflow <-> FlightInput
                                or attr_name_no_in in cls_name_no_wf  # Flight in FlightQuery
                                or attr_name_no_in in cls_norm  # TTS in TextToSpeech
                                or attr_name_no_in.lower() in cls_norm.lower()  # TTS in TextToSpeech
                                or attr_name_no_in.lower() in cls_name_no_wf.lower()
                                or attr_name_no_in.lower() == initials  # TTS == tts
                            ):
                                cls.input_schema = attr
                                break
                # 找 XxxOutput
                if getattr(cls, "output_schema", None) is None:
                    expected_out = cls.__name__.replace("Workflow", "Output")
                    cls_name_no_wf = cls.__name__.replace("Workflow", "")
                    cls_norm = cls_name_no_wf.replace("Query", "").replace("Work", "")
                    import re as _re2
                    initials_out = "".join(part[0].lower() for part in _re2.findall(r"[A-Z][a-z]*", cls_name_no_wf) if part)
                    for attr_name in dir(mod):
                        attr = getattr(mod, attr_name, None)
                        if (isinstance(attr, type) and
                                issubclass(attr, BaseModel) and
                                attr is not BaseModel and
                                attr.__name__.endswith("Output") and
                                not attr.__name__.endswith("Schema")):
                            attr_name_no_out = attr.__name__.replace("Output", "")
                            if (attr.__name__ == expected_out
                                    or attr_name_no_out in cls_name_no_wf
                                    or attr_name_no_out in cls_norm
                                    or attr_name_no_out.lower() in cls_name_no_wf.lower()
                                    or attr_name_no_out.lower() == initials_out):
                                cls.output_schema = attr
                                break
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        # 2. 注册
        name = getattr(cls, "name", "")
        if not name:
            return
        try:
            from mg.workflows.registry import WorkflowRegistry
            reg = WorkflowRegistry()
            if name not in reg.list_all():
                reg.register(cls)
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    def __init__(self) -> None:
        if not self.name:
            raise ValueError(f"{self.__class__.__name__} must define name")
        self.steps: list[WorkflowStep] = self.define_steps()
        self._validate_steps()

    @property
    def input_model(self) -> type[BaseModel]:
        """获取 input_schema (兼容子类覆盖).

        策略:
        1. 如果 input_schema 是具体的 Pydantic 类, 用它
        2. 否则: 扫描 step action 签名, 找第一个有 typed annotation 的 Pydantic BaseModel 子类作为 fallback
        3. 最后 fallback: 接受任意字段的空 BaseModel
        """
        if self.input_schema is not None and self.input_schema is not BaseModel:
            return self.input_schema
        # 尝试从 step 签名推断
        for step in self.steps:
            sig = inspect.signature(step.action)
            for param in sig.parameters.values():
                if param.annotation is type or not isinstance(param.annotation, type):
                    continue
                try:
                    if issubclass(param.annotation, BaseModel):
                        return param.annotation
                except TypeError:
                    continue
        # 最后 fallback
        class _EmptyInput(BaseModel):
            model_config = {"extra": "allow"}
        return _EmptyInput

    @abstractmethod
    def define_steps(self) -> list[WorkflowStep]:
        """子类实现: 返回步骤列表."""
        return []

    def _validate_steps(self) -> None:
        """校验步骤定义."""
        names = {s.name for s in self.steps}
        if len(names) != len(self.steps):
            raise ValueError(f"[{self.name}] Duplicate step names")
        for s in self.steps:
            for dep in s.depends_on:
                if dep not in names:
                    raise ValueError(
                        f"[{self.name}] Step {s.name!r} depends on unknown {dep!r}",
                    )

    # ==========================================================
    # 执行
    # ==========================================================

    def run(
        self,
        inputs: dict[str, Any] | BaseModel,
        cache: Optional[Any] = None,  # WorkflowCache | None
        use_cache: bool = True,
    ) -> WorkflowResult:
        """执行工作流.

        Args:
            inputs: 输入 (dict 或 input_schema 实例)
            cache: 缓存实例 (None=不缓存)
            use_cache: 是否使用缓存

        Returns:
            WorkflowResult
        """
        start = time.perf_counter()
        started_at = datetime.now()

        # 1. 校验输入
        if isinstance(inputs, BaseModel):
            inputs_dict = inputs.model_dump()
        else:
            inputs_dict = dict(inputs)
        # 用 input_model (自动用 Pydantic 校验 + 填 default)
        try:
            input_model_cls = self.input_model
            validated = input_model_cls(**inputs_dict)
            inputs_dict = validated.model_dump()
        except Exception as e:
            return WorkflowResult(
                workflow_name=self.name,
                status=WorkflowStatus.FAILED,
                inputs=inputs_dict,
                outputs={},
                error=f"Input validation failed: {e}",
                error_code=ErrorCode.WORKFLOW_INVALID_INPUT,
                duration_ms=(time.perf_counter() - start) * 1000,
                started_at=started_at,
                ended_at=datetime.now(),
            )

        # 2. 检查缓存
        cache_key = None
        if use_cache and self.cache_ttl and cache is not None:
            cache_key = self._cache_key(inputs_dict)
            cached = cache.get(self.name, cache_key)
            if cached is not None:
                _log.info(f"[{self.name}] cache hit: {cache_key[:16]}...")
                return WorkflowResult(
                    workflow_name=self.name,
                    status=WorkflowStatus.CACHED,
                    inputs=inputs_dict,
                    outputs=cached.get("outputs", {}),
                    step_results=[],
                    duration_ms=(time.perf_counter() - start) * 1000,
                    cached=True,
                    started_at=started_at,
                    ended_at=datetime.now(),
                )

        # 3. 执行
        ctx = WorkflowContext(workflow_name=self.name, inputs=inputs_dict)
        result = self._execute_steps(ctx, start, started_at)

        # 4. 校验输出
        if result.status == WorkflowStatus.SUCCESS and self.output_schema is not None:
            # 只校验最后一步的 output (final step 的输出 = 整个工作流的输出)
            if self.steps:
                last_step = self.steps[-1]
                last_output = result.outputs.get(last_step.name)
                if last_output is not None:
                    try:
                        self.output_schema(**last_output)
                    except Exception as e:
                        _log.warning(
                            f"[{self.name}] output validation failed: {e} "
                            f"(output: {last_output})",
                        )

        # 5. 写缓存
        if (result.success and self.cache_ttl and cache is not None and cache_key):
            cache.set(self.name, cache_key, result.outputs, ttl=self.cache_ttl)

        return result

    def _execute_steps(
        self,
        ctx: WorkflowContext,
        start: float,
        started_at: datetime,
    ) -> WorkflowResult:
        """执行所有步骤 (按依赖关系)."""
        step_results: dict[str, StepResult] = {}
        executed: set[str] = set()

        # 拓扑排序 (简单实现: 多次扫描直到无变化)
        remaining = {s.name: s for s in self.steps}
        order: list[WorkflowStep] = []
        max_iter = len(self.steps) * 2
        i = 0
        while remaining and i < max_iter:
            for name, step in list(remaining.items()):
                if all(dep in executed for dep in step.depends_on):
                    order.append(step)
                    executed.add(name)
                    del remaining[name]
            i += 1
        if remaining:
            return WorkflowResult(
                workflow_name=self.name,
                status=WorkflowStatus.FAILED,
                inputs=ctx.inputs,
                outputs={},
                step_results=list(step_results.values()),
                error=f"Circular dependency or missing deps: {list(remaining.keys())}",
                error_code=ErrorCode.WORKFLOW_CIRCULAR_DEP,
                duration_ms=(time.perf_counter() - start) * 1000,
                started_at=started_at,
                ended_at=datetime.now(),
            )

        # 执行
        overall_status = WorkflowStatus.SUCCESS
        overall_error: Optional[str] = None
        overall_error_code: Optional[int] = None

        for step in order:
            sr = self._execute_step(step, ctx, step_results)
            step_results[step.name] = sr
            if sr.status == StepStatus.FAILED:
                if step.critical:
                    overall_status = WorkflowStatus.FAILED
                    overall_error = f"Critical step {step.name!r} failed: {sr.error}"
                    overall_error_code = sr.error_code
                    if self.fail_fast:
                        # 标记剩余步骤为 SKIPPED
                        for s2 in order:
                            if s2.name not in step_results:
                                step_results[s2.name] = StepResult(
                                    name=s2.name, status=StepStatus.SKIPPED,
                                )
                        break
                else:
                    # 非关键步骤失败 → 部分成功
                    if overall_status == WorkflowStatus.SUCCESS:
                        overall_status = WorkflowStatus.PARTIAL

        return WorkflowResult(
            workflow_name=self.name,
            status=overall_status,
            inputs=ctx.inputs,
            outputs=ctx.outputs,
            step_results=list(step_results.values()),
            error=overall_error,
            error_code=overall_error_code,
            duration_ms=(time.perf_counter() - start) * 1000,
            started_at=started_at,
            ended_at=datetime.now(),
        )

    def _execute_step(
        self,
        step: WorkflowStep,
        ctx: WorkflowContext,
        step_results: dict[str, StepResult],
    ) -> StepResult:
        """执行单步 (含重试)."""
        started = datetime.now()
        attempt = 0
        last_error: Optional[str] = None
        last_error_code: Optional[int] = None
        last_output: Any = None

        while attempt <= step.max_retries:
            step_start = time.perf_counter()
            try:
                # 调用 action (ctx, **deps_outputs, **inputs)
                args = self._build_step_args(step, ctx, step_results)
                if step.timeout:
                    output = self._run_with_timeout(step.action, args, step.timeout)
                else:
                    output = step.action(**args)
                # 输出合并到 ctx
                if isinstance(output, dict):
                    ctx.outputs[step.name] = output
                else:
                    ctx.outputs[step.name] = {"result": output}
                return StepResult(
                    name=step.name,
                    status=StepStatus.SUCCESS,
                    output=ctx.outputs[step.name],
                    duration_ms=(time.perf_counter() - step_start) * 1000,
                    retries=attempt,
                    started_at=started,
                    ended_at=datetime.now(),
                )
            except Exception as e:
                attempt += 1
                last_error = str(e)
                last_error_code = getattr(e, "code", ErrorCode.WORKFLOW_STEP_FAILED)
                _log.warning(
                    f"[{ctx.workflow_name}] step {step.name!r} failed "
                    f"(attempt {attempt}/{step.max_retries + 1}): {e}",
                )
                if attempt <= step.max_retries:
                    time.sleep(step.backoff * (2 ** (attempt - 1)))

        return StepResult(
            name=step.name,
            status=StepStatus.FAILED,
            error=last_error,
            error_code=last_error_code,
            retries=attempt - 1,
            started_at=started,
            ended_at=datetime.now(),
        )

    def _build_step_args(
        self,
        step: WorkflowStep,
        ctx: WorkflowContext,
        step_results: dict[str, StepResult],
    ) -> dict[str, Any]:
        """构造步骤调用参数.

        规则:
            - step.action 签名形如 (ctx, **kwargs) 或 (ctx, dep1, dep2, ...)
            - 自动按参数名注入: ctx + 依赖步骤的 output
        """
        sig = inspect.signature(step.action)
        args: dict[str, Any] = {}
        for pname, param in sig.parameters.items():
            if pname == "ctx":
                args["ctx"] = ctx
            elif pname == "inputs":
                args["inputs"] = ctx.inputs
            elif pname in step.depends_on:
                if pname in step_results:
                    out = step_results[pname].output
                    args[pname] = out if out is not None else {}
                else:
                    args[pname] = {}
            elif pname in ctx.variables:
                args[pname] = ctx.variables[pname]
        return args

    def _run_with_timeout(
        self,
        action: Callable[..., Any],
        args: dict[str, Any],
        timeout: float,
    ) -> Any:
        """带超时的执行 (threading 实现, 简单)."""
        import threading
        result: list[Any] = [None]
        exc: list[Optional[BaseException]] = [None]

        def runner() -> None:
            try:
                result[0] = action(**args)
            except BaseException as e:
                exc[0] = e

        t = threading.Thread(target=runner, daemon=True)
        t.start()
        t.join(timeout=timeout)
        if t.is_alive():
            raise OperatorError(
                f"Step timeout after {timeout}s",
                code=ErrorCode.OPERATOR_TIMEOUT,
            )
        if exc[0] is not None:
            raise exc[0]
        return result[0]

    # ==========================================================
    # 工具
    # ==========================================================

    def _cache_key(self, inputs: dict[str, Any]) -> str:
        """生成缓存键 (输入 hash)."""
        canonical = json.dumps(inputs, sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """元数据."""
        return {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "category": self.category,
            "stealth": self.stealth,
            "step_count": len(self.steps),
            "step_names": [s.name for s in self.steps],
            "cache_ttl": self.cache_ttl,
            "max_duration": self.max_duration,
        }


__all__ = [
    "BaseWorkflow",
    "WorkflowContext",
    "WorkflowResult",
    "WorkflowStatus",
    "WorkflowStep",
    "StepStatus",
    "StepResult",
]
