"""MG operators module - 原子操作员 (鼠标/键盘/截屏/...).

架构:
    - BaseOperator: 抽象基类 (mg/operators/base.py)
    - OperatorRegistry: 单例注册表 (mg/operators/base.py)
    - 具体 Operator: 各 .py 文件 (mouse / keyboard / screen / ...)

所有 Operator 必须:
    1. 继承 BaseOperator
    2. 定义 class attribute: name / description / version
    3. 重写 execute() 方法
    4. 可选: 重写 can_execute() / screenshot() / validate_params()
"""

# noqa: A-G01 (god module by design)


from mg.operators.base import (
    BaseOperator,
    OperatorContext,
    OperatorRegistry,
    OperatorResult,
    operator_method,
)
from mg.operators.audio import AudioOperator
from mg.operators.browser import BrowserOperator
from mg.operators.cron import CronOperator
from mg.operators.file import FileOperator
from mg.operators.git_op import GitOperator
from mg.operators.keyboard import KeyboardOperator
from mg.operators.llm import LLMOperator
from mg.operators.mouse import MouseOperator
from mg.operators.process import ProcessOperator
from mg.operators.screen import ScreenOperator
from mg.operators.shell import ShellOperator
from mg.operators.undo import UndoOperator
from mg.operators.vision import VisionOperator
from mg.operators.websearch import WebSearchOperator
from mg.operators.window import WindowOperator

__all__ = [
    # 基类
    "BaseOperator",
    "OperatorContext",
    "OperatorResult",
    "OperatorRegistry",
    "operator_method",
    # 16 个 Operator (W1 D3 WebSearch, D4 Git, W2 D1 Cron, D2 Undo)
    "ScreenOperator",
    "FileOperator",
    "MouseOperator",
    "KeyboardOperator",
    "WindowOperator",
    "ProcessOperator",
    "ShellOperator",
    "BrowserOperator",
    "VisionOperator",
    "AudioOperator",
    "LLMOperator",
    "WebSearchOperator",
    "GitOperator",
    "CronOperator",
    "UndoOperator",
]


def register_all() -> dict[str, type]:
    """注册所有 Operator 到全局 Registry (幂等: 已注册跳过, 不 raise)."""
    reg = OperatorRegistry()
    ops: list[type] = [
        ScreenOperator,
        FileOperator,
        MouseOperator,
        KeyboardOperator,
        WindowOperator,
        ProcessOperator,
        ShellOperator,
        BrowserOperator,
        VisionOperator,
        AudioOperator,
        LLMOperator,
        WebSearchOperator,
        GitOperator,
        CronOperator,
        UndoOperator,
    ]
    for op_cls in ops:
        try:
            reg.register(op_cls)
        except ValueError:
            pass  # 已注册, 跳过 (幂等)
    return {op_cls.name: op_cls for op_cls in ops if op_cls.name in reg}
