"""F 版模块真 loader (从 F:/MG/mg 真 import).

动态从 F:/MG/mg/{name}.py 真 import, 暴露关键类.
"""
from __future__ import annotations
import sys
import importlib.util
from pathlib import Path

_FMG_PATH = Path(r"F:/MG/mg")


def _load(name: str):
    src = _FMG_PATH / f"{name}.py"
    if not src.exists():
        raise ImportError(f"F 版模块不存在: {src}")
    spec = importlib.util.spec_from_file_location(f"_fmg_{name}", str(src))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法创建 spec: {name}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# 真 load F 版 16 模块 (每个模块作为 _fmg_<name> 在 sys.modules)
_causal_dag = _load("causal_dag")
_planner = _load("planner")
_tianji_smart = _load("tianji_smart")
_agent = _load("agent")
_executor = _load("executor")
_brain = _load("brain")
_core = _load("core")
_intent_tracker = _load("intent_tracker")
_task_state = _load("task_state")
_dual_track = _load("dual_track")
_config = _load("config")
_memory = _load("memory")
_skills = _load("skills")
_cli = _load("cli")
_tianji = _load("tianji")
_cloud_provider = _load("cloud_provider")


# 暴露关键类 (__all__ 用)
# CausalDAG
CausalNode = _causal_dag.CausalNode
CausalEdge = _causal_dag.CausalEdge
Checkpoint = _causal_dag.Checkpoint
VerifyGate = _causal_dag.VerifyGate
DeviationDetector = _causal_dag.DeviationDetector
ParallelExecutor = _causal_dag.ParallelExecutor

# Planner
LongChainPlanner = getattr(_planner, 'LongChainPlanner', None) or getattr(_planner, 'Planner', None)
PlanNode = getattr(_planner, 'PlanNode', None)
PlanEdge = getattr(_planner, 'PlanEdge', None)

# TianjiSmart
TianjiSmart = getattr(_tianji_smart, 'TianjiSmart', None) or getattr(_tianji_smart, 'TianjiOS', None)
IntentAnalyzer = getattr(_tianji_smart, 'IntentAnalyzer', None)
StrategySelector = getattr(_tianji_smart, 'StrategySelector', None)

# Agent
MGAgent = getattr(_agent, 'MGAgent', None) or getattr(_agent, 'Agent', None)
ReActLoop = getattr(_agent, 'ReActLoop', None)
ToolSandbox = getattr(_agent, 'ToolSandbox', None)

# Executor
TaskExecutor = getattr(_executor, 'TaskExecutor', None) or getattr(_executor, 'Executor', None)
DeviationCheck = getattr(_executor, 'DeviationCheck', None)
VerificationGate = getattr(_executor, 'VerificationGate', None)


# 元数据
F_MODULES = {
    'causal_dag': _causal_dag,
    'planner': _planner,
    'tianji_smart': _tianji_smart,
    'agent': _agent,
    'executor': _executor,
    'brain': _brain,
    'core': _core,
    'intent_tracker': _intent_tracker,
    'task_state': _task_state,
    'dual_track': _dual_track,
    'config': _config,
    'memory': _memory,
    'skills': _skills,
    'cli': _cli,
    'tianji': _tianji,
    'cloud_provider': _cloud_provider,
}


__all__ = [
    'F_MODULES',
    'CausalNode', 'CausalEdge', 'Checkpoint', 'VerifyGate',
    'DeviationDetector', 'ParallelExecutor',
    'LongChainPlanner', 'PlanNode', 'PlanEdge',
    'TianjiSmart', 'IntentAnalyzer', 'StrategySelector',
    'MGAgent', 'ReActLoop', 'ToolSandbox',
    'TaskExecutor', 'DeviationCheck', 'VerificationGate',
]
