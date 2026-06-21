"""
MG 工具插件包 - 动态注册版本
"""
import os
import logging
from pathlib import Path

logger = logging.getLogger("mg.tools")

# 工具注册表（动态加载）
_TOOL_REGISTRY = {}


def register_tool(name: str, func, description: str = ""):
    """注册工具"""
    _TOOL_REGISTRY[name] = {
        "function": func,
        "description": description
    }
    logger.info(f"Tool registered: {name}")


def get_tool(name: str):
    """获取工具"""
    tool = _TOOL_REGISTRY.get(name)
    return tool["function"] if tool else None


def list_tools():
    """列出所有已注册的工具"""
    return list(_TOOL_REGISTRY.keys())


def get_all_tools():
    """获取所有工具详情"""
    return _TOOL_REGISTRY.copy()


def call_tool(name: str, **kwargs):
    """调用工具"""
    tool = get_tool(name)
    if tool:
        return tool(**kwargs)
    else:
        available = list_tools()
        return f"错误: 工具 {name} 未注册。可用工具: {', '.join(available)}"


# === 动态加载工具 ===

# 不应该作为工具的模块名（MG核心模块）
_NON_TOOL_MODULES = {
    'agent', 'brain', 'causal_dag', 'cli', 'cloud_provider', 'config',
    'core', 'dual_track', 'executor', 'intent_tracker', 'memory',
    'planner', 'task_state', 'tianji', 'tianji_smart', 'tools', '__init__'
}


def load_all_tools():
    """动态加载所有工具模块"""
    import importlib
    import inspect
    
    tools_dir = Path(__file__).parent
    
    for file_path in tools_dir.glob("*.py"):
        module_name = file_path.stem
        
        # 跳过非工具模块
        if module_name.startswith('_') or module_name in _NON_TOOL_MODULES:
            continue
        
        # 尝试加载并注册（如果模块有register_tools函数）
        try:
            module = importlib.import_module(f"mg.tools.{module_name}")
            
            # 调用注册函数（如果存在）
            if hasattr(module, 'register_tools'):
                sig = inspect.signature(module.register_tools)
                if len(sig.parameters) == 0:
                    # 无参数，直接调用
                    module.register_tools()
                    logger.info(f"Loaded tools from {module_name}")
                else:
                    # 有参数（需要agent）
                    # 创建一个mock agent，让工具能注册到全局注册表
                    try:
                        _register_tools_via_mock(module.register_tools)
                        logger.info(f"Loaded tools from {module_name} (via mock agent)")
                    except Exception as e:
                        logger.debug(f"Skipping {module_name} (requires agent parameter): {e}")
        except Exception as e:
            logger.warning(f"Failed to load tools from {module_name}: {e}")


def _register_tools_via_mock(register_func):
    """通过创建一个mock agent来注册需要agent参数的工具"""
    from mg.agent import Tool
    
    class MockToolRegistry:
        def __init__(self):
            self.tools = []
        
        def register(self, tool_spec):
            self.tools.append(tool_spec)
            # 同时注册到全局注册表
            if hasattr(tool_spec, 'name'):
                register_tool(
                    name=tool_spec.name,
                    func=tool_spec.function,
                    description=tool_spec.description
                )
    
    class MockAgent:
        def __init__(self):
            self.tools = MockToolRegistry()
        
        def register_tool(self, *args, **kwargs):
            """
            支持两种调用方式:
            1. register_tool(name, func, description='', ...) - 简单参数
            2. register_tool(Tool(...)) - Tool对象
            """
            if len(args) == 1 and hasattr(args[0], 'name') and hasattr(args[0], 'function'):
                # 传入Tool对象
                tool = args[0]
                self.tools.register(tool)
            else:
                # 传入简单参数
                name = args[0] if len(args) > 0 else kwargs.get('name')
                func = args[1] if len(args) > 1 else kwargs.get('func') or kwargs.get('function')
                description = args[2] if len(args) > 2 else kwargs.get('description', '')
                
                class SimpleTool:
                    def __init__(self, n, f, d):
                        self.name = n
                        self.function = f
                        self.description = d
                
                tool = SimpleTool(name, func, description)
                self.tools.register(tool)
    
    mock_agent = MockAgent()
    register_func(mock_agent)


# 系统启动时自动加载所有工具
load_all_tools()
