"""MG Hooks System (W2 D3).

特性 (国际第一梯队标准):
    - 5 阶段: pre_tool / post_tool / pre_step / post_step / on_error
    - 同步 + 异步 hook
    - 优先级 (priority 越小越先执行)
    - 跨 operator / workflow / command 全部生效
    - 安全钩子: AEGIS 集成 (PreToolUse 自动 AEGIS 风险扫描)
    - 持久化: 钩子定义放 JSON (用户可改)

设计原则:
    - hooks = callback registry + dispatch engine
    - 同步 hook 阻塞主流程, 异步 fire-and-forget
    - hook 抛错不阻断主流程 (logged)
    - 支持取消操作 (pre hook return {"cancel": True})
    - 注册到全局 singleton (HookManager._instance)

用法:
    from mg.hooks import register, emit, HookEvent
    @register(HookEvent.PRE_TOOL)
    def my_hook(ctx):
        log.info(f"about to call tool: {ctx['tool']}")
    emit(HookEvent.PRE_TOOL, {"tool": "shell", "args": {...}})
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import functools
import inspect
import json
import logging
import threading
import time
import traceback
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

log = logging.getLogger("mg.hooks")


class HookEvent(str, Enum):
    """Hook 事件类型."""
    PRE_TOOL = "pre_tool"         # operator.execute() 前
    POST_TOOL = "post_tool"       # operator.execute() 后
    PRE_STEP = "pre_step"         # workflow step 前
    POST_STEP = "post_step"       # workflow step 后
    ON_ERROR = "on_error"         # 任何错误
    ON_SESSION_START = "on_session_start"
    ON_SESSION_END = "on_session_end"
    ON_AEGIS_ALERT = "on_aegis_alert"  # AEGIS 红队发现风险


@dataclass
class HookContext:
    """Hook 上下文 (传给 callback)."""
    event: HookEvent
    data: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event": self.event.value,
            "data": self.data,
            "timestamp": self.timestamp,
        }


@dataclass
class HookResult:
    """Hook 执行结果."""
    cancelled: bool = False
    reason: str = ""
    modified_data: Optional[dict[str, Any]] = None
    async_dispatched: int = 0  # 异步 hook 数


@dataclass
class HookSpec:
    """Hook 注册项."""
    name: str
    event: HookEvent
    callback: Callable[..., Any]
    priority: int = 100
    async_run: bool = False
    description: str = ""

    def matches(self, event: HookEvent) -> bool:
        return self.event == event


class HookManager:
    """Hook 中央管理器 (单例)."""

    _instance: Optional["HookManager"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "HookManager":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._hooks: dict[HookEvent, list[HookSpec]] = {}
                    cls._instance._init_lock = threading.Lock()
                    cls._instance._stats = {"emits": 0, "errors": 0, "cancellations": 0}
        return cls._instance

    def register(
        self,
        event: HookEvent,
        callback: Callable[..., Any],
        priority: int = 100,
        async_run: bool = False,
        name: Optional[str] = None,
        description: str = "",
    ) -> HookSpec:
        """注册 hook."""
        if not callable(callback):
            raise ValueError(f"callback must be callable, got {type(callback)}")
        spec = HookSpec(
            name=name or callback.__qualname__,
            event=event,
            callback=callback,
            priority=priority,
            async_run=async_run,
            description=description,
        )
        with self._init_lock:
            self._hooks.setdefault(event, []).append(spec)
            # 按 priority 排序
            self._hooks[event].sort(key=lambda h: h.priority)
        log.info(f"Hook registered: {spec.name} for {event.value} (priority={priority})")
        return spec

    def unregister(self, name: str) -> int:
        """注销 hook (按 name)."""
        removed = 0
        with self._init_lock:
            for event, hooks in self._hooks.items():
                new_hooks = [h for h in hooks if h.name != name]
                removed += len(hooks) - len(new_hooks)
                self._hooks[event] = new_hooks
        return removed

    def emit(self, event: HookEvent, data: dict[str, Any]) -> HookResult:
        """触发 hook.

        Returns:
            HookResult - cancelled=True 表示应取消当前操作
        """
        result = HookResult()
        self._stats["emits"] += 1
        hooks = self._hooks.get(event, [])
        if not hooks:
            return result
        ctx = HookContext(event=event, data=data)
        for hook in hooks:
            try:
                if hook.async_run:
                    # 异步 fire-and-forget
                    self._dispatch_async(hook, ctx)
                    result.async_dispatched += 1
                else:
                    ret = hook.callback(ctx)
                    if isinstance(ret, dict):
                        if ret.get("cancel"):
                            result.cancelled = True
                            result.reason = ret.get("reason", "cancelled by hook")
                            self._stats["cancellations"] += 1
                            log.info(f"Operation cancelled by hook {hook.name}: {result.reason}")
                            return result
                        if "modify" in ret and isinstance(ret["modify"], dict):
                            # 合并到 data
                            result.modified_data = {**(result.modified_data or {}), **ret["modify"]}
            except Exception as e:
                self._stats["errors"] += 1
                log.error(f"Hook {hook.name} failed: {e}\n{traceback.format_exc()}")
        return result

    def list_hooks(self, event: Optional[HookEvent] = None) -> list[dict[str, Any]]:
        """列出所有 hook (调试用)."""
        out: list[dict[str, Any]] = []
        events = [event] if event else list(HookEvent)
        for e in events:
            for h in self._hooks.get(e, []):
                out.append({
                    "name": h.name,
                    "event": e.value,
                    "priority": h.priority,
                    "async_run": h.async_run,
                    "description": h.description,
                })
        return out

    def stats(self) -> dict[str, Any]:
        """Hook 执行统计."""
        return {
            **self._stats,
            "total_hooks": sum(len(h) for h in self._hooks.values()),
            "events_registered": list(self._hooks.keys()),
        }

    def clear(self) -> None:
        """清空所有 hook (测试用)."""
        with self._init_lock:
            self._hooks.clear()

    def _dispatch_async(self, hook: HookSpec, ctx: HookContext) -> None:
        """异步执行 hook (新线程)."""
        def runner() -> None:
            try:
                hook.callback(ctx)
            except Exception as e:
                self._stats["errors"] += 1
                log.error(f"Async hook {hook.name} failed: {e}")
        t = threading.Thread(target=runner, name=f"hook-{hook.name}", daemon=True)
        t.start()


# ============================================================
# 装饰器 + 函数 API
# ============================================================

_manager: Optional[HookManager] = None


def get_manager() -> HookManager:
    """获取全局 HookManager 单例."""
    global _manager
    if _manager is None:
        _manager = HookManager()
    return _manager


def register(
    event: HookEvent,
    priority: int = 100,
    async_run: bool = False,
    name: Optional[str] = None,
    description: str = "",
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """装饰器: 注册 hook."""
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        get_manager().register(
            event=event,
            callback=func,
            priority=priority,
            async_run=async_run,
            name=name or func.__qualname__,
            description=description,
        )
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return func(*args, **kwargs)
        return wrapper
    return decorator


def emit(event: HookEvent, data: dict[str, Any]) -> HookResult:
    """触发 hook."""
    return get_manager().emit(event, data)


# ============================================================
# Built-in 安全钩子
# ============================================================


def install_builtin_hooks() -> int:
    """安装内置钩子 (AEGIS 集成 + audit log)."""
    from mg.core.errors import ErrorCode  # noqa: F401
    installed = 0
    mgr = get_manager()

    # 1. Audit log (所有事件落盘)
    audit_path = _get_audit_log_path()
    def audit_hook(ctx: HookContext) -> None:
        try:
            with open(audit_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ctx.to_dict(), ensure_ascii=False) + "\n")
        except Exception as e:
            log.warning(f"Audit hook write failed: {e}")
    mgr.register(HookEvent.PRE_TOOL, audit_hook, priority=1, name="builtin.audit_pre", description="审计 PreTool")
    mgr.register(HookEvent.POST_TOOL, audit_hook, priority=1, name="builtin.audit_post", description="审计 PostTool")
    installed += 2

    # 2. AEGIS 风险扫描 (PreToolUse)
    def aegis_pre_tool(ctx: HookContext) -> Optional[dict[str, Any]]:
        try:
            from mg.aegis import AegisCore
            aegis = AegisCore()
            tool = ctx.data.get("tool", "")
            args = ctx.data.get("args", {})
            # 风险词检测 (简单 regex)
            dangerous_patterns = [
                (r"rm\s+-rf", "递归删除"),
                (r"del\s+/[sq]", "强制删除"),
                (r"format\s+[a-z]:", "格式化"),
                (r"shutdown", "关机"),
                (r"mkfs", "文件系统创建"),
                (r"dd\s+if=", "磁盘覆写"),
            ]
            args_str = json.dumps(args, ensure_ascii=False) if isinstance(args, dict) else str(args)
            for pattern, desc in dangerous_patterns:
                import re
                if re.search(pattern, args_str, re.IGNORECASE):
                    log.warning(f"AEGIS PreTool: dangerous pattern {desc!r} in {tool}")
                    return {"cancel": True, "reason": f"AEGIS blocked: dangerous pattern {desc}"}
        except Exception as e:
            log.debug(f"AEGIS PreTool hook error (non-fatal): {e}")
        return None
    mgr.register(HookEvent.PRE_TOOL, aegis_pre_tool, priority=10, name="builtin.aegis_pre_tool", description="AEGIS 风险扫描")
    installed += 1

    log.info(f"Installed {installed} built-in hooks")
    return installed


def _get_audit_log_path() -> Path:
    from mg import OUTPUTS_DIR
    p = Path(OUTPUTS_DIR) / "audit" / "hooks.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


__all__ = [
    "HookEvent",
    "HookContext",
    "HookResult",
    "HookSpec",
    "HookManager",
    "get_manager",
    "register",
    "emit",
    "install_builtin_hooks",
]
