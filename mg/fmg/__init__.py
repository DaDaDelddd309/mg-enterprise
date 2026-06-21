"""MG W108: F 版 MG (V3.0) 接入.

从 F:/MG/mg 真 import, 不覆盖 D 版 mg.causal/mg.tianji 等.
D 版 90 模块, F 版 16 模块, 两版互补.

F 版特点 (V3.0):
- causal_dag.py 53KB (D 版 causal.py 19KB, ~3 倍)
- planner V3.1 长链规划 (50+ 步长任务)
- tianji_smart V3.2 智能决策 (LLM 驱动)
- agent V3.0 ReAct 模式 + 沙箱 + 流式
- executor V3.1 偏离检测 + 验证门 + 自动重试
"""
from __future__ import annotations
import sys
import importlib.util
from pathlib import Path

# F 版路径
_FMG_PATH = Path(__file__).parent / "_fmg_source"
_FMG_PATH.mkdir(exist_ok=True)

def _import_from_fmg(name: str):
    """从 F 版路径真 import 一个模块."""
    src = _FMG_PATH / f"{name}.py"
    if not src.exists():
        raise ImportError(f"F 版模块不存在: {name}")
    spec = importlib.util.spec_from_file_location(f"mg.fmg.{name}", src)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法创建 spec: {name}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod

# 真 import F 版 16 模块
from mg.fmg._loader import (
    # 因果引擎
    CausalNode, CausalEdge, Checkpoint, VerifyGate,
    DeviationDetector, ParallelExecutor,
    # 长链规划
    LongChainPlanner, PlanNode, PlanEdge,
    # 天机 OS
    TianjiSmart, IntentAnalyzer, StrategySelector,
    # Agent
    MGAgent, ReActLoop, ToolSandbox,
    # 执行器
    TaskExecutor, DeviationCheck, VerificationGate,
)
