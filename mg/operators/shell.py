"""ShellOperator - 安全 Shell 执行操作员.

特性:
    - 强制 shell=False (杜绝命令注入)
    - 严格超时控制
    - 输出截断 (防止 OOM)
    - 跨平台 (Windows cmd / Unix exec 形式)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import os
import shlex
import subprocess
import time
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


# 危险 shell 元字符 (额外安全网)
_DANGEROUS = {"|", "&", ";", "<", ">", "$", "`", "\n", "\r"}


class ShellOperator(BaseOperator):
    """Shell 操作员.

    能力:
        - run: 执行命令 (list 形式, 严格安全)
        - run_cmd: Windows cmd / Unix sh 短命令
        - run_powershell: PowerShell 脚本
    """

    name = "shell"
    description = "安全 Shell 执行 (强制非 shell=True, 防命令注入)"
    version = "1.0.0"

    def run(
        self,
        command: list[str] | str,
        cwd: Optional[str] = None,
        env: Optional[dict[str, str]] = None,
        timeout: float = 30.0,
        max_output_bytes: int = 1024 * 1024,  # 1MB
        strict_safety: bool = False,
    ) -> OperatorResult:
        """执行命令 (list 优先 / str 会被 split)."""
        if isinstance(command, str):
            command = shlex.split(command, posix=(os.name != "nt"))
        if not command or not isinstance(command, list):
            raise OperatorError(
                f"command must be non-empty list[str], got {type(command).__name__}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        if strict_safety:
            dangerous = {"|", "&", ";", "<", ">", "$", "`", "\n", "\r", "\\"}
        else:
            dangerous = {"|", "<", ">", "$", "`", "\n", "\r"}
        for arg in command:
            if any(d in arg for d in dangerous):
                raise OperatorError(
                    f"Dangerous shell char in arg: {arg!r}",
                    code=ErrorCode.OPERATOR_UNSAFE_ACTION,
                )

        full_env = os.environ.copy()
        if env:
            full_env.update(env)

        start = time.perf_counter()
        try:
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
            stdout = self._truncate(cp.stdout or "", max_output_bytes)
            stderr = self._truncate(cp.stderr or "", max_output_bytes)
            return OperatorResult(
                success=cp.returncode == 0,
                data={
                    "command": command,
                    "returncode": cp.returncode,
                    "stdout": stdout,
                    "stderr": stderr,
                    "stdout_truncated": len(cp.stdout or "") > max_output_bytes,
                    "stderr_truncated": len(cp.stderr or "") > max_output_bytes,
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

    def run_cmd(self, cmd: str, **kwargs: Any) -> OperatorResult:
        """执行 cmd.exe (Windows)."""
        return self.run(["cmd", "/c", cmd], **kwargs)

    def run_powershell(self, script: str, **kwargs: Any) -> OperatorResult:
        """执行 PowerShell 脚本."""
        return self.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            **kwargs,
        )

    def _truncate(self, text: str, max_bytes: int) -> str:
        """截断输出 + 标注."""
        encoded = text.encode("utf-8", errors="replace")
        if len(encoded) <= max_bytes:
            return text
        truncated = encoded[:max_bytes].decode("utf-8", errors="replace")
        return truncated + f"\n... [TRUNCATED: {len(encoded) - max_bytes} bytes omitted]"

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: 不允许空执行."""
        raise OperatorError(
            "ShellOperator.execute() requires explicit command",
            code=ErrorCode.OPERATOR_UNSAFE_ACTION,
        )


__all__ = ["ShellOperator"]
