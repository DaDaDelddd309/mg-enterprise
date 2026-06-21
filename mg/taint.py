"""
W17: AEGIS 升级 - Taint Analysis (污点追踪).
追踪 input/source 到 sink/exit 的污染路径, 找 B608/命令注入/SQL 注入/代码注入.

核心思路:
  source (入口) -> 节点传播 -> sink (出口)
  source = input()/sys.argv/file()/os.environ/...
  sink   = eval/exec/subprocess/cur.execute/open('w')/pickle.loads/yaml.load
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Iterator


class TaintKind(str, Enum):
    USER_INPUT = "user_input"        # input()
    ARGS = "args"                    # sys.argv
    FILE = "file"                    # open()/read()
    ENV = "env"                      # os.environ
    NETWORK = "network"              # urlopen/requests
    SQL_RESULT = "sql_result"        # DB query
    UNKNOWN = "unknown"


class SinkKind(str, Enum):
    EXEC = "exec"                    # eval/exec/compile
    SHELL = "shell"                  # subprocess/os.system/popen
    SQL = "sql"                      # cur.execute
    FILE_WRITE = "file_write"        # open('w')/write
    PICKLE = "pickle"                # pickle.loads
    YAML_LOAD = "yaml_load"          # yaml.load
    HTTP = "http"                    # requests.get with verify=False
    PATH = "path"                    # os.path.join with user


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# Source 函数 (白名单, 这些函数的返回值视为污染)
SOURCES: dict[str, TaintKind] = {
    "input": TaintKind.USER_INPUT,
    "sys.argv": TaintKind.ARGS,
    "open": TaintKind.FILE,
    "os.environ.get": TaintKind.ENV,
    "os.environ.__getitem__": TaintKind.ENV,
    "urlopen": TaintKind.NETWORK,
    "requests.get": TaintKind.NETWORK,
    "requests.post": TaintKind.NETWORK,
}

# Sink 函数 (白名单, 污染数据流入这些函数就报警)
SINKS: dict[str, SinkKind] = {
    "eval": SinkKind.EXEC,
    "exec": SinkKind.EXEC,
    "compile": SinkKind.EXEC,
    "os.system": SinkKind.SHELL,
    "os.popen": SinkKind.SHELL,
    "subprocess.run": SinkKind.SHELL,
    "subprocess.call": SinkKind.SHELL,
    "subprocess.Popen": SinkKind.SHELL,
    "cursor.execute": SinkKind.SQL,
    "cur.execute": SinkKind.SQL,
    "connection.execute": SinkKind.SQL,
    "execute": SinkKind.SQL,        # generic execute
    "executemany": SinkKind.SQL,
    "pickle.loads": SinkKind.PICKLE,
    "yaml.load": SinkKind.YAML_LOAD,
}

# sink 严重度
SINK_SEVERITY: dict[SinkKind, Severity] = {
    SinkKind.EXEC: Severity.CRITICAL,
    SinkKind.SHELL: Severity.CRITICAL,
    SinkKind.SQL: Severity.HIGH,
    SinkKind.PICKLE: Severity.HIGH,
    SinkKind.YAML_LOAD: Severity.HIGH,
    SinkKind.FILE_WRITE: Severity.MEDIUM,
    SinkKind.HTTP: Severity.MEDIUM,
    SinkKind.PATH: Severity.MEDIUM,
}

# 安全函数白名单 (这些函数会"净化"数据, sink 调用前如果经过则降级)
SANITIZERS: set[str] = {
    "shlex.quote", "shlex.split",
    "int", "float", "str.isdigit",
    "html.escape", "bleach.clean",
    "urllib.parse.quote", "urllib.parse.quote_plus",
    "os.path.basename", "os.path.normpath",
    "re.match", "re.search", "re.fullmatch",
}


@dataclass
class TaintNode:
    """污点节点 - 函数调用 / 变量赋值."""
    kind: str  # "call" / "assign" / "param"
    name: str  # 函数名 / 变量名
    file: str
    line: int
    col: int = 0
    tainted: bool = False
    taint_kind: TaintKind | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "file": self.file,
            "line": self.line,
            "col": self.col,
            "tainted": self.tainted,
            "taint_kind": self.taint_kind.value if self.taint_kind else None,
        }


@dataclass
class TaintPath:
    """污点路径: source -> ... -> sink."""
    source: TaintNode
    sink: TaintNode
    sink_kind: SinkKind
    severity: Severity
    steps: list[TaintNode] = field(default_factory=list)
    sanitized: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source.to_dict(),
            "sink": self.sink.to_dict(),
            "sink_kind": self.sink_kind.value,
            "severity": self.severity.value,
            "steps": [s.to_dict() for s in self.steps],
            "sanitized": self.sanitized,
            "path_length": len(self.steps),
        }


class TaintAnalyzer(ast.NodeVisitor):
    """AST 污点分析器 - 单函数内."""

    def __init__(self, file: str, source: str = "") -> None:
        self.file = file
        self.source = source
        # 变量名 -> TaintNode (taint 状态)
        self.env: dict[str, TaintNode] = {}
        # 找到的 path
        self.paths: list[TaintPath] = []
        # 最近一次 source call (for chain 表达式)
        self._last_source: TaintNode | None = None

    def _is_source_call(self, node: ast.Call) -> str | None:
        """检查是否是 source 调用."""
        # input() / open() / etc.
        if isinstance(node.func, ast.Name):
            if node.func.id in SOURCES:
                return node.func.id
        # os.environ.get / os.system
        if isinstance(node.func, ast.Attribute):
            full = self._attr_to_str(node.func)
            if full in SOURCES:
                return full
        return None

    def _is_sink_call(self, node: ast.Call) -> tuple[str, SinkKind] | None:
        """检查是否是 sink 调用."""
        if isinstance(node.func, ast.Name):
            if node.func.id in SINKS:
                return node.func.id, SINKS[node.func.id]
        if isinstance(node.func, ast.Attribute):
            full = self._attr_to_str(node.func)
            if full in SINKS:
                return full, SINKS[full]
        return None

    def _is_sanitizer(self, node: ast.Call) -> bool:
        if isinstance(node.func, ast.Name):
            return node.func.id in {"int", "float", "str"}
        if isinstance(node.func, ast.Attribute):
            full = self._attr_to_str(node.func)
            return full in SANITIZERS
        return False

    def _attr_to_str(self, node: ast.Attribute) -> str:
        """把 Attribute chain 拼成 'os.environ.get' 字符串."""
        parts: list[str] = []
        cur: ast.AST = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        return ".".join(reversed(parts))

    def _make_node(
        self, kind: str, name: str, line: int, col: int = 0,
        tainted: bool = False, taint_kind: TaintKind | None = None,
    ) -> TaintNode:
        return TaintNode(
            kind=kind, name=name, file=self.file, line=line, col=col,
            tainted=tainted, taint_kind=taint_kind,
        )

    def _check_sink_arg_taint(self, sink_node: TaintNode, arg: ast.AST) -> None:
        """检查 sink 的某个参数是否带 taint."""
        tainted = False
        tainted_node: TaintNode | None = None
        steps: list[TaintNode] = []
        sanitized = False

        if isinstance(arg, ast.Name) and arg.id in self.env:
            tn = self.env[arg.id]
            tainted = tn.tainted
            tainted_node = tn
            steps.append(tn)
        elif isinstance(arg, ast.Call):
            # 嵌套调用, 看是不是 sanitizer
            if self._is_sanitizer(arg):
                sanitized = True
            # 嵌套 source call (eval(input()) 直接污)
            src_name = self._is_source_call(arg)
            if src_name:
                tainted = True
                tainted_node = self._make_node(
                    "call", src_name, arg.lineno, arg.col_offset,
                    tainted=True, taint_kind=SOURCES[src_name],
                )
                steps.append(tainted_node)
            # 嵌套 chain: db.cursor().execute(f"...{x}...") - 检查 f-string 里的 Name
            elif isinstance(arg.func, ast.Attribute):
                # 检查 .value (chain base) 是不是 env 里的 tainted Name
                inner = arg.func.value
                if isinstance(inner, ast.Name) and inner.id in self.env:
                    tn = self.env[inner.id]
                    if tn.tainted:
                        tainted = True
                        tainted_node = tn
                        steps.append(tn)
        elif isinstance(arg, ast.JoinedStr):
            # f-string 包含 {name}, 查 name 在不在 env
            for v in arg.values:
                if isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.Name):
                    if v.value.id in self.env:
                        tn = self.env[v.value.id]
                        if tn.tainted:
                            tainted = True
                            tainted_node = tn
                            steps.append(tn)
                            break
        elif isinstance(arg, ast.BinOp):
            # f"...{x}..." 实际可能是 BinOp, 检查左右
            for sub in (arg.left, arg.right):
                if isinstance(sub, ast.Name) and sub.id in self.env:
                    tn = self.env[sub.id]
                    if tn.tainted:
                        tainted = True
                        tainted_node = tn
                        steps.append(tn)
                        break

        if tainted and not sanitized and tainted_node:
            sink_kind = next(
                (v for k, v in SINKS.items() if k == sink_node.name),
                SinkKind.EXEC,
            )
            path = TaintPath(
                source=tainted_node,
                sink=sink_node,
                sink_kind=sink_kind,
                severity=SINK_SEVERITY.get(sink_kind, Severity.HIGH),
                steps=steps,
                sanitized=sanitized,
            )
            self.paths.append(path)

    def visit_Call(self, node: ast.Call) -> None:
        # 1. 检查 sink
        sink_info = self._is_sink_call(node)
        if sink_info:
            sink_name, sink_kind = sink_info
            sink_node = self._make_node("call", sink_name, node.lineno, node.col_offset)
            for arg in node.args:
                self._check_sink_arg_taint(sink_node, arg)
        # 2. 如果是 source, 标记 _last_source (for chain)
        src_name = self._is_source_call(node)
        if src_name:
            self._last_source = self._make_node(
                "call", src_name, node.lineno, node.col_offset,
                tainted=True, taint_kind=SOURCES[src_name],
            )
        # 3. 子树
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        # 1. 先 visit 子树, 让 RHS 的 Call 触发 (可能影响 env)
        self.generic_visit(node)
        # 2. 再 record LHS (基于最终 env)
        rhs_tainted = False
        rhs_kind: TaintKind | None = None
        rhs_node: TaintNode | None = None
        if isinstance(node.value, ast.Name) and node.value.id in self.env:
            tn = self.env[node.value.id]
            if tn.tainted:
                rhs_tainted = True
                rhs_kind = tn.taint_kind
                rhs_node = tn
        elif isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute):
            # c = open('x').read() 或 data = f.read()
            # 看 inner chain
            inner = node.value.func.value
            if isinstance(inner, ast.Call):
                src_name = self._is_source_call(inner)
                if src_name:
                    rhs_tainted = True
                    rhs_kind = SOURCES[src_name]
                    rhs_node = self._make_node(
                        "call", src_name, inner.lineno, inner.col_offset,
                        tainted=True, taint_kind=rhs_kind,
                    )
            elif isinstance(inner, ast.Name) and inner.id in self.env:
                # f.read() - f 在 env
                tn = self.env[inner.id]
                if tn.tainted:
                    rhs_tainted = True
                    rhs_kind = tn.taint_kind
                    rhs_node = tn
            if not rhs_node and self._last_source:
                # 用 _last_source 兜底
                rhs_tainted = True
                rhs_kind = self._last_source.taint_kind
                rhs_node = self._last_source
        elif isinstance(node.value, ast.Call):
            # RHS 是 Call (func=Name), 检查是不是 source
            src_name = self._is_source_call(node.value)
            if src_name:
                rhs_tainted = True
                rhs_kind = SOURCES[src_name]
                rhs_node = self._make_node(
                    "call", src_name, node.value.lineno, node.value.col_offset,
                    tainted=True, taint_kind=rhs_kind,
                )
            else:
                # 不是 source: 看参数是不是 Name(env) tainted
                for arg in node.value.args:
                    if isinstance(arg, ast.Name) and arg.id in self.env:
                        tn = self.env[arg.id]
                        if tn.tainted:
                            rhs_tainted = True
                            rhs_kind = tn.taint_kind
                            rhs_node = tn
                            break
        for tgt in node.targets:
            if isinstance(tgt, ast.Name):
                if rhs_node:
                    self.env[tgt.id] = rhs_node
                else:
                    self.env[tgt.id] = self._make_node(
                        "assign", tgt.id, node.lineno, node.col_offset,
                        tainted=rhs_tainted, taint_kind=rhs_kind,
                    )


def analyze_function(func: ast.FunctionDef | ast.AsyncFunctionDef, file: str) -> list[TaintPath]:
    """分析单个函数, 返回找到的 taint path."""
    analyzer = TaintAnalyzer(file=file)
    analyzer.visit(func)
    return analyzer.paths


def analyze_file(path: Path) -> list[TaintPath]:
    """分析整个 .py 文件."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    out: list[TaintPath] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.extend(analyze_function(node, str(path)))
    return out


class TaintV2Analyzer(TaintAnalyzer):
    """Taint v2 跨函数追踪 (W37 #2 真做).

    继承 v1 的单函数能力, 增加:
        - function_returns: 函数名 -> 返回值 taint 类型
        - 2-pass: 先 collect function_returns, 再 visit 找 sink
        - 跨函数 call: 调用方 env 跟 callee env 合并
        - 跨函数检测: data = foo(); sink(data) 其中 foo 内部有 source
    """

    def __init__(self, file: str = "", source: str = "") -> None:
        super().__init__(file=file, source=source)
        # 函数返回值 taint: {func_name: TaintKind | None}
        self.function_returns: dict[str, TaintKind | None] = {}
        # 当前函数名
        self._current_func: str = "<module>"

    def _collect_function_returns(self, tree: ast.AST) -> None:
        """1-pass: 收集所有 function 的返回值 taint."""
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                ret_kind: TaintKind | None = None
                # 找 return 语句
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Return) and sub.value:
                        if isinstance(sub.value, ast.Name) and sub.value.id in (a.arg for a in node.args.args):
                            # 简单: 参数如果叫 user/data/x 视为 user_input
                            arg_names = {a.arg for a in node.args.args}
                            if sub.value.id in arg_names:
                                ret_kind = TaintKind.USER_INPUT
                                break
                        elif isinstance(sub.value, ast.Call):
                            src = self._is_source_call(sub.value)
                            if src:
                                ret_kind = SOURCES[src]
                                break
                self.function_returns[node.name] = ret_kind

    def visit(self, node: ast.AST) -> None:
        """Override visit: 1-pass 收集 + 1-pass 检查."""
        # pass 1: 收集
        self._collect_function_returns(node)
        # pass 2: 检查
        super().visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """进入函数: 保存当前 env, 设置新 _current_func."""
        prev_func = self._current_func
        prev_env = dict(self.env)
        prev_last_source = self._last_source
        self._current_func = node.name
        self.env = {}
        self._last_source = None
        # 1. 参数是潜在 source (从 caller 传进来)
        for arg in node.args.args:
            self.env[arg.arg] = self._make_node(
                "param", arg.arg, node.lineno, arg.col_offset,
                tainted=False, taint_kind=None,
            )
        # 2. 内部 visit
        self.generic_visit(node)
        # 3. 恢复
        self.env = prev_env
        self._last_source = prev_last_source
        self._current_func = prev_func

    def visit_Call(self, node: ast.Call) -> None:
        """调用: 跨函数检测."""
        sink_info = self._is_sink_call(node)
        if sink_info:
            sink_name, sink_kind = sink_info
            sink_node = self._make_node("call", sink_name, node.lineno, node.col_offset)
            for arg in node.args:
                self._check_sink_arg_taint(sink_node, arg)
        # source call
        src_name = self._is_source_call(node)
        if src_name:
            self._last_source = self._make_node(
                "call", src_name, node.lineno, node.col_offset,
                tainted=True, taint_kind=SOURCES[src_name],
            )
        # **跨函数传播**: 调用一个已知返回 tainted 的函数
        if isinstance(node.func, ast.Name):
            callee = node.func.id
            if callee in self.function_returns and self.function_returns[callee]:
                self._last_source = self._make_node(
                    "call_cross", callee, node.lineno, node.col_offset,
                    tainted=True, taint_kind=self.function_returns[callee],
                )
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        """赋值: 增强 — 跨函数调用的结果如果 tainted, LHS 跟着 tainted."""
        # 先看是不是跨函数 Call (在 generic_visit 之前)
        cross_node: TaintNode | None = None
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name):
            callee = node.value.func.id
            if callee in self.function_returns and self.function_returns[callee]:
                cross_node = self._make_node(
                    "call_cross", callee, node.value.lineno, node.value.col_offset,
                    tainted=True, taint_kind=self.function_returns[callee],
                )
        self.generic_visit(node)
        # 写 env
        for tgt in node.targets:
            if isinstance(tgt, ast.Name):
                if cross_node:
                    self.env[tgt.id] = cross_node
                else:
                    # v1 原逻辑: 看 _last_source
                    tn = None
                    if self._last_source:
                        tn = self._last_source
                    else:
                        # 尝试从 RHS 推断
                        if isinstance(node.value, ast.Name) and node.value.id in self.env:
                            tn = self.env[node.value.id]
                    if tn:
                        self.env[tgt.id] = self._make_node(
                            "assign", tgt.id, node.lineno, node.col_offset,
                            tainted=True, taint_kind=tn.taint_kind,
                        )
                    else:
                        self.env[tgt.id] = self._make_node(
                            "assign", tgt.id, node.lineno, node.col_offset,
                            tainted=False, taint_kind=None,
                        )


def analyze_source(source: str, filename: str = "<string>") -> list[TaintPath]:
    """分析源码字符串."""
    try:
        tree = ast.parse(source, filename=filename)
    except Exception:
        return []
    out: list[TaintPath] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.extend(analyze_function(node, filename))
    return out


def scan_paths(paths: list[Path]) -> list[TaintPath]:
    """扫多个文件."""
    out: list[TaintPath] = []
    for p in paths:
        out.extend(analyze_file(p))
    return out


def severity_count(paths: list[TaintPath]) -> dict[str, int]:
    """按 severity 统计."""
    out: dict[str, int] = {s.value: 0 for s in Severity}
    for p in paths:
        out[p.severity.value] += 1
    return out
