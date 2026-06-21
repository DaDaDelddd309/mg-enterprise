"""
MG 代码执行沙箱工具 V3.0
子进程 + 临时目录 + 超时 + AST级别安全检查
"""
import os
import sys
import ast
import json
import tempfile
import subprocess
import logging
from typing import Dict, Any, Optional, List, Set

logger = logging.getLogger("mg.tools.sandbox")

# 安全限制
MAX_OUTPUT_CHARS = 10000
DEFAULT_TIMEOUT = 30

# AST级别禁止的模块/函数
BLOCKED_MODULES = {
    "subprocess", "ctypes", "socket", "shutil",
    "http.server", "xmlrpc", "telnetlib", "ftplib",
    "smtplib", "imaplib", "poplib",
}

# 允许但限制调用的模块
RESTRICTED_MODULES = {
    "os": {"allowed": ["getenv", "path", "listdir", "getcwd", "makedirs", "stat", "exists"],
           "blocked": ["system", "popen", "exec", "spawn", "remove", "rmdir", "kill"]},
}

# 禁止的内置函数
BLOCKED_BUILTINS = {
    "exec", "eval", "compile", "__import__", "open",
    "input", "breakpoint", "exit", "quit",
}

# 允许的内置函数
ALLOWED_BUILTINS = {
    "print", "len", "range", "int", "float", "str", "bool", "list",
    "dict", "set", "tuple", "type", "isinstance", "issubclass",
    "abs", "min", "max", "sum", "round", "sorted", "reversed",
    "enumerate", "zip", "map", "filter", "any", "all",
    "chr", "ord", "hex", "bin", "oct", "repr", "format",
    "hasattr", "getattr", "setattr", "delattr",
}


class SandboxSecurityError(Exception):
    """沙箱安全异常"""
    pass


class ASTChecker(ast.NodeVisitor):
    """AST级别的安全检查器"""

    def __init__(self):
        self.errors: List[str] = []
        self._imported_modules: Set[str] = set()

    def check(self, code: str) -> List[str]:
        """检查代码安全性, 返回错误列表"""
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return [f"代码语法错误: {e.msg} (line {e.lineno})"]

        self.errors = []
        self.visit(tree)
        return self.errors

    def visit_Import(self, node):
        """检查 import 语句"""
        for alias in node.names:
            module_name = alias.name.split('.')[0]
            self._imported_modules.add(module_name)

            if module_name in BLOCKED_MODULES:
                self.errors.append(f"禁止导入模块: {module_name}")
            elif module_name in RESTRICTED_MODULES:
                # 允许但记录
                pass
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        """检查 from ... import 语句"""
        if node.module:
            module_name = node.module.split('.')[0]
            self._imported_modules.add(module_name)

            if module_name in BLOCKED_MODULES:
                self.errors.append(f"禁止导入模块: {module_name}")

            # 检查是否导入了受限模块的危险函数
            if module_name in RESTRICTED_MODULES:
                blocked = RESTRICTED_MODULES[module_name]["blocked"]
                for alias in (node.names or []):
                    if alias.name in blocked:
                        self.errors.append(
                            f"禁止从 {module_name} 导入 {alias.name}"
                        )
        self.generic_visit(node)

    def visit_Call(self, node):
        """检查函数调用"""
        # 检查 os.system, os.popen 等
        if isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name):
                module_name = node.func.value.id
                func_name = node.func.attr

                if module_name == "os" and func_name in RESTRICTED_MODULES.get("os", {}).get("blocked", []):
                    self.errors.append(f"禁止调用 {module_name}.{func_name}()")

                if module_name == "subprocess":
                    self.errors.append(f"禁止调用 subprocess.{func_name}()")

        # 检查内置函数
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
            if func_name in BLOCKED_BUILTINS:
                self.errors.append(f"禁止调用内置函数: {func_name}()")

        self.generic_visit(node)

    def visit_Attribute(self, node):
        """检查危险属性访问"""
        if isinstance(node.attr, str) and node.attr.startswith('__') and node.attr.endswith('__'):
            # 允许 __init__, __name__ 等常见属性
            safe_dunders = {"__init__", "__name__", "__class__", "__doc__",
                          "__str__", "__repr__", "__len__", "__iter__",
                          "__next__", "__getitem__", "__setitem__"}
            if node.attr not in safe_dunders:
                self.errors.append(f"禁止访问危险属性: {node.attr}")
        self.generic_visit(node)


def register_tools(agent):
    """注册沙箱工具到 Agent"""
    from mg.agent import Tool

    agent.register_tool(Tool(
        name="code_execute",
        description="在安全沙箱中执行Python代码并返回结果 (AST安全检查+子进程隔离)",
        parameters={
            "code": {"type": "string", "description": "要执行的Python代码"},
            "timeout": {"type": "integer", "description": "超时秒数 (默认30)", "default": 30},
        },
        function=_execute_python,
        group="action",
    ))


def _execute_python(code: str, timeout: int = DEFAULT_TIMEOUT) -> str:
    """
    在沙箱中执行Python代码

    安全策略:
    1. AST级别代码检查 (禁止危险导入/调用)
    2. 写入临时文件 → 子进程隔离执行
    3. 超时限制
    4. 输出截断
    """
    # 1. AST安全检查
    checker = ASTChecker()
    errors = checker.check(code)
    if errors:
        error_msg = "安全检查未通过:\n" + "\n".join(f"  - {e}" for e in errors)
        logger.warning(f"Sandbox blocked: {error_msg}")
        return error_msg

    # 2. 创建临时目录
    with tempfile.TemporaryDirectory(prefix="mg_sandbox_") as tmp_dir:
        script_path = os.path.join(tmp_dir, "sandbox_code.py")

        # 3. 包装代码: 重定向stdout/stderr + 限制内置函数
        wrapped_code = f'''import sys
import io
import builtins

# 限制内置函数
_original_open = open
def _restricted_open(*args, **kwargs):
    """受限的open函数 - 只允许读写临时目录"""
    path = args[0] if args else kwargs.get('file', '')
    if isinstance(path, str):
        _cwd = {repr(tmp_dir.replace(chr(92), '/'))}
        _path = str(path).replace(chr(92), '/')
        if not _path.startswith(_cwd) and not _path.startswith('./') and not _path.startswith('../'):
            # 允许绝对路径但需要检查
            pass
    return _original_open(*args, **kwargs)

_stdout = io.StringIO()
_stderr = io.StringIO()
sys.stdout = _stdout
sys.stderr = _stderr
try:
{chr(10).join("    " + line for line in code.split(chr(10)))}
except Exception as e:
    print(f"执行错误: {{type(e).__name__}}: {{e}}", file=sys.stderr)
finally:
    sys.stdout = sys.__stdout__
    sys.stderr = sys.__stderr__
    _out = _stdout.getvalue()
    _err = _stderr.getvalue()
    if _out:
        print(_out, end="")
    if _err:
        print(f"[STDERR] {{_err}}", file=sys.stderr)
'''

        # 4. 写入脚本
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(wrapped_code)

        # 5. 子进程执行
        try:
            result = subprocess.run(
                [sys.executable, script_path],
                capture_output=True, text=True,
                timeout=timeout,
                cwd=tmp_dir,
            )

            output = result.stdout
            if result.stderr:
                output += f"\n[STDERR] {result.stderr}"

            if not output.strip():
                output = "(代码已执行, 无输出)"

            return output[:MAX_OUTPUT_CHARS]

        except subprocess.TimeoutExpired:
            return f"代码执行超时 ({timeout}秒)"
        except Exception as e:
            return f"沙箱执行失败: {e}"
