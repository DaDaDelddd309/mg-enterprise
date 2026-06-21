"""ProcessOperator - 进程管理操作员.

依赖: psutil (pip install psutil)
特性:
    - list / find (按名/PID)
    - info / is_running / children
    - start (subprocess.Popen, 严格非 shell, 防注入)
    - stop (优雅 SIGTERM) / kill (强制 SIGKILL)
    - resources (CPU/内存/线程/IO)
    - wait
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import os
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


class ProcessOperator(BaseOperator):
    """进程操作员.

    能力:
        - 查询: list / find / info / is_running / children
        - 启动: start (subprocess, 安全参数列表)
        - 控制: stop / kill / wait
        - 资源: resources (CPU/内存/线程/IO)
    """

    name = "process"
    description = "进程管理 (查询/启动/停止/资源监控)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._psutil: Any = None
        self._load_deps()

    def _load_deps(self) -> None:
        """懒加载 psutil."""
        if self._psutil is None:
            try:
                import psutil
                self._psutil = psutil
            except ImportError as e:
                raise OperatorError(
                    "psutil not installed. Run: pip install psutil",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )

    # ==========================================================
    # 查询
    # ==========================================================

    def list(
        self,
        name_filter: Optional[str] = None,
        pid: Optional[int] = None,
    ) -> OperatorResult:
        """列所有进程 (可按名/PID 过滤)."""
        procs: list[dict[str, Any]] = []
        for p in self._psutil.process_iter(["pid", "name", "exe", "username", "status"]):
            try:
                info = p.info
                if name_filter and name_filter.lower() not in info["name"].lower():
                    continue
                if pid is not None and info["pid"] != pid:
                    continue
                procs.append(info)
            except (self._psutil.NoSuchProcess, self._psutil.AccessDenied):
                continue
        return OperatorResult(
            success=True,
            data={"processes": procs, "count": len(procs), "filter": {"name": name_filter, "pid": pid}},
            operator=self.name,
        )

    def find(self, name: str) -> OperatorResult:
        """按名查找进程 (返回所有匹配)."""
        return self.list(name_filter=name)

    def info(self, pid: int) -> OperatorResult:
        """获取进程详细信息."""
        try:
            p = self._psutil.Process(pid)
            with p.oneshot():
                info: dict[str, Any] = {
                    "pid": p.pid,
                    "name": p.name(),
                    "exe": p.exe() if p.exe() else None,
                    "cwd": p.cwd() if hasattr(p, "cwd") else None,
                    "status": p.status(),
                    "username": p.username() if hasattr(p, "username") else None,
                    "create_time": p.create_time(),
                    "cpu_percent": p.cpu_percent(interval=0.1),
                    "memory_info": dict(p.memory_info()._asdict()) if p.memory_info() else None,
                    "num_threads": p.num_threads(),
                    "cmdline": p.cmdline() if hasattr(p, "cmdline") else None,
                }
            return OperatorResult(success=True, data=info, operator=self.name)
        except self._psutil.NoSuchProcess:
            raise OperatorError(f"Process not found: {pid}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        except self._psutil.AccessDenied:
            raise OperatorError(f"Access denied: {pid}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)

    def is_running(self, pid: int) -> OperatorResult:
        """检查进程是否存活."""
        try:
            p = self._psutil.Process(pid)
            running = p.is_running() and p.status() != self._psutil.STATUS_ZOMBIE
        except self._psutil.NoSuchProcess:
            running = False
        return OperatorResult(
            success=True, data={"pid": pid, "running": running}, operator=self.name,
        )

    def children(self, pid: int, recursive: bool = False) -> OperatorResult:
        """获取子进程."""
        try:
            p = self._psutil.Process(pid)
            kids = p.children(recursive=recursive)
            return OperatorResult(
                success=True,
                data={
                    "pid": pid,
                    "children": [{"pid": c.pid, "name": c.name()} for c in kids],
                    "count": len(kids),
                },
                operator=self.name,
            )
        except self._psutil.NoSuchProcess:
            raise OperatorError(f"Process not found: {pid}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)

    # ==========================================================
    # 启动
    # ==========================================================

    def start(
        self,
        command: list[str] | str,
        cwd: Optional[str | Path] = None,
        env: Optional[dict[str, str]] = None,
        timeout: float = 30.0,
        capture_output: bool = True,
        strict_safety: bool = False,
    ) -> OperatorResult:
        """启动子进程 (安全, 强制非 shell).

        Args:
            command: 命令 (list 优先 / str 会自动 split)
            cwd: 工作目录
            env: 环境变量
            timeout: 超时 (秒)
            capture_output: 是否同步捕获 (True=等完成, False=后台)
            strict_safety: 严格安全模式 - 拒绝所有 shell 元字符 (含 ;|&<>$`).
                          False (默认) 只拒绝会被 shell 解析的危险模式 (| & < > $ ` \\n \\r),
                          允许 ; 因为 python -c / powershell -Command 之类的子解释器
                          需要它,反正我们 shell=False,不会经过 cmd 解析.
        """
        if isinstance(command, str):
            command = shlex.split(command, posix=(os.name != "nt"))
        if not command or not isinstance(command, list):
            raise OperatorError(
                f"command must be non-empty list[str], got {type(command).__name__}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        # 拒绝 shell 元字符 (额外安全网)
        if strict_safety:
            dangerous = {"|", "&", ";", "<", ">", "$", "`", "\n", "\r", "\\"}
        else:
            # 默认: 只拒绝真正能被 shell 解析的字符
            # (| < > $ ` \n \r 都可被 cmd/bash 解释)
            # ; 在 sub-interpreter (python -c) 内合法, 放行
            dangerous = {"|", "<", ">", "$", "`", "\n", "\r"}
        for c in command:
            if any(d in c for d in dangerous):
                raise OperatorError(
                    f"Dangerous shell char in command: {c!r}",
                    code=ErrorCode.OPERATOR_UNSAFE_ACTION,
                )

        full_env = os.environ.copy()
        if env:
            full_env.update(env)

        start = time.perf_counter()
        try:
            if capture_output:
                # 同步执行, 等完成
                cp = subprocess.run(
                    command,
                    cwd=str(cwd) if cwd else None,
                    env=full_env,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    shell=False,
                    check=False,
                )
                return OperatorResult(
                    success=cp.returncode == 0,
                    data={
                        "pid": None,
                        "command": command,
                        "returncode": cp.returncode,
                        "stdout": cp.stdout,
                        "stderr": cp.stderr,
                        "duration_ms": (time.perf_counter() - start) * 1000,
                    },
                    operator=self.name,
                )
            else:
                # 异步执行, 立即返回 PID
                cp = subprocess.Popen(
                    command,
                    cwd=str(cwd) if cwd else None,
                    env=full_env,
                    shell=False,
                )
                return OperatorResult(
                    success=True,
                    data={
                        "pid": cp.pid,
                        "command": command,
                        "returncode": None,
                        "stdout": None,
                        "stderr": None,
                        "duration_ms": (time.perf_counter() - start) * 1000,
                    },
                    operator=self.name,
                )
        except subprocess.TimeoutExpired:
            return OperatorResult(
                success=False,
                error=f"Command timeout after {timeout}s: {command}",
                error_code=ErrorCode.OPERATOR_TIMEOUT,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except FileNotFoundError as e:
            raise OperatorError(
                f"Command not found: {command[0]!r}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    # ==========================================================
    # 控制
    # ==========================================================

    def stop(self, pid: int, timeout: float = 5.0, force: bool = False) -> OperatorResult:
        """停止进程 (优雅: SIGTERM; 强制: SIGKILL)."""
        try:
            p = self._psutil.Process(pid)
            if force:
                p.kill()
                method = "SIGKILL"
            else:
                p.terminate()
                try:
                    p.wait(timeout=timeout)
                    method = "SIGTERM"
                except self._psutil.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=timeout)
                    method = "SIGTERM-then-SIGKILL"
            return OperatorResult(
                success=True,
                data={"pid": pid, "method": method, "stopped": True},
                operator=self.name,
            )
        except self._psutil.NoSuchProcess:
            raise OperatorError(f"Process not found: {pid}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        except self._psutil.AccessDenied:
            raise OperatorError(
                f"Access denied (need admin to stop {pid})",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )

    def wait(self, pid: int, timeout: Optional[float] = None) -> OperatorResult:
        """等待进程结束."""
        try:
            p = self._psutil.Process(pid)
            try:
                returncode = p.wait(timeout=timeout)
                return OperatorResult(
                    success=True,
                    data={"pid": pid, "returncode": returncode, "exited": True},
                    operator=self.name,
                )
            except self._psutil.TimeoutExpired:
                return OperatorResult(
                    success=False,
                    error=f"Process {pid} still running after {timeout}s",
                    error_code=ErrorCode.OPERATOR_TIMEOUT,
                    operator=self.name,
                )
        except self._psutil.NoSuchProcess:
            return OperatorResult(
                success=True,
                data={"pid": pid, "returncode": None, "exited": True, "already_dead": True},
                operator=self.name,
            )

    def kill(self, pid: int) -> OperatorResult:
        """强制杀进程 (kill -9)."""
        return self.stop(pid, force=True)

    # ==========================================================
    # 资源监控
    # ==========================================================

    def resources(self, pid: int) -> OperatorResult:
        """获取进程资源占用 (CPU/内存/线程/IO)."""
        try:
            p = self._psutil.Process(pid)
            with p.oneshot():
                mem = p.memory_info()
                return OperatorResult(
                    success=True,
                    data={
                        "pid": pid,
                        "cpu_percent": p.cpu_percent(interval=0.1),
                        "memory_rss": mem.rss,
                        "memory_vms": mem.vms,
                        "num_threads": p.num_threads(),
                        "num_fds": len(p.open_files()) if hasattr(p, "open_files") else 0,
                        "io_counters": dict(p.io_counters()._asdict()) if p.io_counters() else None,
                    },
                    operator=self.name,
                )
        except self._psutil.NoSuchProcess:
            raise OperatorError(f"Process not found: {pid}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: list 全部进程."""
        return self.list()


__all__ = ["ProcessOperator"]
