"""
MG Agent系统 V3.0
基于ReAct模式的智能Agent - 因果DAG执行 / 工具调用 / 安全沙箱 / 流式输出
"""
import os
import re
import json
import time
import logging
import traceback
from typing import Optional, Dict, List, Any, Callable, Generator
from dataclasses import dataclass, field

from config import MGConfig

logger = logging.getLogger("mg.agent")


@dataclass
class Tool:
    """工具定义"""
    name: str
    description: str
    parameters: Dict[str, Any]
    function: Callable
    require_confirmation: bool = False
    group: str = "action"  # "knowledge" / "reasoning" / "action"


@dataclass
class AgentStep:
    """Agent执行步骤记录"""
    thought: str = ""
    action: Optional[str] = None
    action_input: Optional[Dict] = None
    observation: str = ""
    step_number: int = 0
    timestamp: float = field(default_factory=time.time)
    success: bool = True
    duration_ms: float = 0.0


class ToolRegistry:
    """工具注册表 - 支持分组和插件化发现"""

    def __init__(self):
        self._tools: Dict[str, Tool] = {}

    def register(self, tool: Tool):
        self._tools[tool.name] = tool
        logger.debug(f"Registered tool [{tool.group}]: {tool.name}")

    def unregister(self, name: str):
        if name in self._tools:
            del self._tools[name]

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def list_tools(self) -> List[Tool]:
        return list(self._tools.values())

    def list_tool_names(self) -> List[str]:
        """公开方法: 列出所有工具名称"""
        return list(self._tools.keys())

    def get_tools_by_group(self, group: str) -> List[Tool]:
        """按分组获取工具"""
        return [t for t in self._tools.values() if t.group == group]

    def get_tools_prompt(self) -> str:
        """生成工具列表提示"""
        if not self._tools:
            return "暂无可用工具。"

        lines = ["可用工具:"]
        for group_name in ["knowledge", "reasoning", "action"]:
            group_tools = self.get_tools_by_group(group_name)
            if group_tools:
                lines.append(f"\n[{group_name.upper()}]")
                for tool in group_tools:
                    params = json.dumps(tool.parameters, ensure_ascii=False)
                    lines.append(f"  - {tool.name}: {tool.description}")
                    lines.append(f"    参数: {params}")
        return "\n".join(lines)

    @property
    def count(self) -> int:
        return len(self._tools)


class MGAgent:
    """
    MG智能Agent V3.0

    使用ReAct (Reasoning + Acting) 模式:
    1. 思考(Thought): 分析当前状态, 决定下一步
    2. 行动(Action): 调用工具获取信息
    3. 观察(Observation): 处理工具返回结果
    4. 循环直到找到答案

    V3.0 改进:
    - 解析失败自动重试
    - 动态历史窗口
    - 安全沙箱 (blocked_paths + 命令白名单)
    - 流式输出支持
    - 工具分组 (knowledge/reasoning/action)
    """

    def __init__(self, brain, config: MGConfig, memory=None):
        """
        Args:
            brain: LLMBrain实例 (推理引擎)
            config: MGConfig实例
            memory: 记忆系统(可选)
        """
        self.brain = brain
        self.config = config
        self.memory = memory

        self.tools = ToolRegistry()
        self._history: List[AgentStep] = []
        self._conversation: List[Dict[str, str]] = []

        # Agent配置
        self.max_iterations = config.get("agent", "max_iterations", default=15)
        self.temperature = config.get("agent", "temperature", default=0.7)
        self.system_prompt = config.get("agent", "system_prompt", default="You are MG, a local AI assistant.")

        # ReAct标签 (可配置)
        react_cfg = config.get("agent", "react", default={})
        self.thought_tag = react_cfg.get("thought_tag", "思考") if isinstance(react_cfg, dict) else "思考"
        self.action_tag = react_cfg.get("action_tag", "行动") if isinstance(react_cfg, dict) else "行动"
        self.observation_tag = react_cfg.get("observation_tag", "观察") if isinstance(react_cfg, dict) else "观察"
        self.answer_tag = react_cfg.get("answer_tag", "回答") if isinstance(react_cfg, dict) else "回答"
        self.parse_retry_count = react_cfg.get("parse_retry_count", 2) if isinstance(react_cfg, dict) else 2
        self.history_window = react_cfg.get("history_window", 0) if isinstance(react_cfg, dict) else 0

        # 安全配置
        self._blocked_paths = config.get_blocked_paths()
        sandbox_cfg = config.get("security", "sandbox", default={})
        self._sandbox_enabled = sandbox_cfg.get("enabled", True) if isinstance(sandbox_cfg, dict) else True
        self._blocked_patterns = sandbox_cfg.get("blocked_patterns", []) if isinstance(sandbox_cfg, dict) else []
        self._command_timeout = sandbox_cfg.get("timeout", 30) if isinstance(sandbox_cfg, dict) else 30

        # 按操作系统加载允许命令列表
        import platform
        os_name = platform.system()
        if os_name == "Windows":
            self._allowed_commands = sandbox_cfg.get("allowed_commands_windows", []) if isinstance(sandbox_cfg, dict) else []
        elif os_name == "Linux":
            self._allowed_commands = sandbox_cfg.get("allowed_commands_linux", []) if isinstance(sandbox_cfg, dict) else []
        else:
            self._allowed_commands = sandbox_cfg.get("allowed_commands", []) if isinstance(sandbox_cfg, dict) else []

        # 如果没读到分组配置，回退到通用 allowed_commands
        if not self._allowed_commands and isinstance(sandbox_cfg, dict):
            self._allowed_commands = sandbox_cfg.get("allowed_commands", [])

        # 注册内置工具
        self._register_builtin_tools()

        # 注册插件工具
        self._discover_plugin_tools()

    def _register_builtin_tools(self):
        """注册内置工具 - 分组注册"""

        # === Knowledge 组 ===
        self.tools.register(Tool(
            name="read_file",
            description="读取文件内容",
            parameters={"path": {"type": "string", "description": "文件路径"}},
            function=self._tool_read_file,
            group="knowledge",
        ))

        self.tools.register(Tool(
            name="search_files",
            description="在文件系统中搜索文件",
            parameters={
                "pattern": {"type": "string", "description": "搜索模式, 如 *.py"},
                "directory": {"type": "string", "description": "搜索目录", "default": "."},
            },
            function=self._tool_search_files,
            group="knowledge",
        ))

        self.tools.register(Tool(
            name="list_directory",
            description="列出目录内容",
            parameters={"path": {"type": "string", "description": "目录路径", "default": "."}},
            function=self._tool_list_directory,
            group="knowledge",
        ))

        # === Reasoning 组 ===
        self.tools.register(Tool(
            name="think",
            description="记录思考过程, 用于复杂推理和中间规划",
            parameters={"thought": {"type": "string", "description": "思考内容"}},
            function=self._tool_think,
            group="reasoning",
        ))

        # === Action 组 ===
        self.tools.register(Tool(
            name="write_file",
            description="写入内容到文件",
            parameters={
                "path": {"type": "string", "description": "文件路径"},
                "content": {"type": "string", "description": "要写入的内容"},
            },
            function=self._tool_write_file,
            require_confirmation=True,
            group="action",
        ))

        self.tools.register(Tool(
            name="run_command",
            description="执行系统命令 (受沙箱保护)",
            parameters={"command": {"type": "string", "description": "要执行的命令"}},
            function=self._tool_run_command,
            require_confirmation=True,
            group="action",
        ))

        self.tools.register(Tool(
            name="get_time",
            description="获取当前日期和时间",
            parameters={},
            function=self._tool_get_time,
            group="action",
        ))

    def _discover_plugin_tools(self):
        """自动发现 mg/tools/ 目录下的插件工具"""
        tools_dir = os.path.join(os.path.dirname(__file__), "tools")
        if not os.path.isdir(tools_dir):
            return

        for filename in os.listdir(tools_dir):
            if filename.endswith(".py") and not filename.startswith("_"):
                module_name = filename[:-3]
                try:
                    import importlib
                    module = importlib.import_module(f".tools.{module_name}", package="mg")
                    if hasattr(module, "register_tools"):
                        module.register_tools(self)
                        logger.info(f"Loaded plugin tools from: {module_name}")
                except Exception as e:
                    logger.warning(f"Failed to load plugin tools from {module_name}: {e}")

    # ============================================================
    # 内置工具实现 - 带安全校验
    # ============================================================

    def _normalize_path(self, path: str) -> str:
        """将模型可能生成的 Linux 路径映射到当前 OS 路径"""
        if not path:
            return path

        # 先展开用户目录 (~ → 实际路径)
        path = os.path.expanduser(path)

        # 常见 Linux → Windows 映射
        import platform
        if platform.system() == "Windows":
            linux_to_win = {
                "/home/user/desktop": os.path.join(os.path.expanduser("~"), "Desktop"),
                "/home/user": os.path.expanduser("~"),
                "/tmp": os.environ.get("TEMP", "C:\\temp"),
                "/": "C:\\",
            }

            path_normalized = path.replace("\\", "/").lower()
            for linux, win in linux_to_win.items():
                if path_normalized.startswith(linux):
                    # 保留剩余路径部分
                    remaining = path[len(linux):]
                    if remaining.startswith("/"):
                        remaining = remaining[1:]
                    path = os.path.join(win, remaining)
                    break

        return os.path.normpath(path)

    def _check_path_security(self, path: str) -> Optional[str]:
        """检查路径安全性, 返回错误信息或 None"""
        path = self._normalize_path(path)
        abs_path = os.path.abspath(path)
        for blocked in self._blocked_paths:
            blocked_abs = os.path.abspath(blocked)
            if abs_path.startswith(blocked_abs):
                return f"安全限制: 路径 '{path}' 在禁止访问列表中"
        return None

    def _tool_read_file(self, path: str) -> str:
        """读取文件 - 带安全校验和路径自动修正"""
        path = self._normalize_path(path)
        security_error = self._check_path_security(path)
        if security_error:
            return security_error

        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read(5000)
                if len(content) >= 5000:
                    content += "\n...(文件过长, 已截断)"
                return content
        except FileNotFoundError:
            return f"文件不存在: {path}"
        except PermissionError:
            return f"权限不足, 无法读取: {path}"
        except Exception as e:
            return f"读取失败: {e}"

    def _tool_write_file(self, path: str, content: str) -> str:
        """写入文件 - 带安全校验和路径自动修正"""
        path = self._normalize_path(path)
        security_error = self._check_path_security(path)
        if security_error:
            return security_error

        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            return f"已写入 {len(content)} 字符到 {path}"
        except PermissionError:
            return f"权限不足, 无法写入: {path}"
        except Exception as e:
            return f"写入失败: {e}"

    def _tool_run_command(self, command: str) -> str:
        """执行命令 - 带沙箱保护"""
        import subprocess
        import shlex

        # 沙箱检查
        if self._sandbox_enabled:
            # 检查禁止模式
            for pattern in self._blocked_patterns:
                if re.search(pattern, command, re.IGNORECASE):
                    return f"安全限制: 命令匹配禁止模式 '{pattern}'"

            # 检查命令白名单 (如果配置了)
            if self._allowed_commands:
                cmd_base = command.strip().split()[0] if command.strip() else ""
                # Windows下可能带路径, 取最后一段
                cmd_base = os.path.basename(cmd_base)
                if cmd_base not in self._allowed_commands:
                    return f"安全限制: 命令 '{cmd_base}' 不在白名单中。允许的命令: {', '.join(self._allowed_commands[:10])}"

        # Shell注入防护: 检测危险模式
        shell_injection_patterns = [
            r';\s*rm\s', r'&&\s*rm\s', r'\|\s*rm\s',
            r';\s*del\s', r'&&\s*del\s',
            r'\bformat\s+[a-zA-Z]:', r'\bdd\s+if=',
            r':\(\)\{.*;\}\s*;',  # fork bomb
        ]
        for pattern in shell_injection_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                return f"安全限制: 命令包含潜在危险操作"

        try:
            import shlex
            # 使用shlex分割命令，shell=False防止注入
            args = shlex.split(command, posix=False)
            result = subprocess.run(
                args, shell=False, capture_output=True, text=True,
                timeout=self._command_timeout
            )
            output = result.stdout.strip() or result.stderr.strip()
            if not output:
                output = "(无输出, 命令已执行)"
            return output[:3000]
        except subprocess.TimeoutExpired:
            return f"命令执行超时 ({self._command_timeout}秒)"
        except (ValueError, OSError) as e:
            # ValueError: shlex.split失败（无效引号等）
            # OSError: 命令执行失败
            return f"命令执行失败: {e}"

    def _tool_search_files(self, pattern: str, directory: str = ".") -> str:
        """搜索文件 - 带路径自动修正"""
        import glob
        directory = self._normalize_path(directory)
        try:
            results = glob.glob(os.path.join(directory, pattern), recursive=True)
            if not results:
                return f"在 {directory} 中未找到匹配 {pattern} 的文件"
            return "\n".join(results[:50])
        except Exception as e:
            return f"搜索失败: {e}"

    def _tool_list_directory(self, path: str = ".") -> str:
        """列出目录内容 - 带路径自动修正"""
        path = self._normalize_path(path)
        try:
            entries = os.listdir(path)
            if not entries:
                return f"目录 {path} 为空"

            lines = []
            for entry in sorted(entries)[:100]:
                full_path = os.path.join(path, entry)
                if os.path.isdir(full_path):
                    lines.append(f"📁 {entry}/")
                else:
                    size = os.path.getsize(full_path)
                    lines.append(f"📄 {entry} ({size} bytes)")
            return "\n".join(lines)
        except FileNotFoundError:
            return f"目录不存在: {path}"
        except PermissionError:
            return f"权限不足: {path}"
        except Exception as e:
            return f"列出目录失败: {e}"

    def _tool_think(self, thought: str) -> str:
        """记录思考"""
        logger.info(f"[思考] {thought}")
        return f"已记录思考: {thought[:200]}..."

    def _tool_get_time(self) -> str:
        """获取时间"""
        return time.strftime("%Y-%m-%d %H:%M:%S %A")

    # ============================================================
    # ReAct Agent核心循环 V3.0
    # ============================================================

    def _build_react_prompt(self, user_query: str, history: List[AgentStep]) -> str:
        """构建ReAct提示 - 使用可配置标签，注入环境信息和对话历史"""
        from datetime import datetime
        import platform

        prompt_parts = []

        # 系统提示 - 动态添加当前时间和环境信息
        current_time = datetime.now().strftime("%Y年%m月%d日 %H:%M:%S (%A)")
        os_name = platform.system()
        home_dir = os.path.expanduser("~")
        desktop_dir = os.path.join(home_dir, "Desktop") if os.path.exists(os.path.join(home_dir, "Desktop")) else home_dir
        cwd = os.getcwd()

        env_info = f"""
【环境信息 - 必须遵守】
- 操作系统: {os_name} ({platform.release()})
- 当前工作目录: {cwd}
- 用户主目录: {home_dir}
- 桌面路径: {desktop_dir}
- 当前时间: {current_time} (UTC+8)

【路径规范 - 违反将导致工具失败】
- 当前是 {os_name} 系统，所有路径必须使用 {os_name} 格式
- Windows 路径格式: C:\\Users\\... (使用反斜杠)
- 禁止使用 Linux 路径格式如 /home/user/... 或 /tmp/...
- 如果用户提到"桌面"，使用: {desktop_dir}
"""

        time_aware_prompt = f"""{self.system_prompt}
{env_info}
请基于上述信息回答用户问题。"""
        prompt_parts.append(time_aware_prompt)
        prompt_parts.append("")

        # 注入跨轮次对话历史 (从 ShortTermMemory)
        if self.memory and not self.memory.is_empty:
            memory_msgs = self.memory.get_messages()
            # 排除系统消息和观察消息，只保留用户-助手对话
            dialog_msgs = [m for m in memory_msgs if m.get("role") in ["user", "assistant"]][-8:]
            if dialog_msgs:
                prompt_parts.append("【对话历史 - 这是你和用户的真实对话记录】")
                for msg in dialog_msgs:
                    role_label = "用户" if msg["role"] == "user" else "助手"
                    content = msg["content"][:300]
                    prompt_parts.append(f"{role_label}: {content}")
                prompt_parts.append("")

        # 工具列表
        prompt_parts.append(self.tools.get_tools_prompt())
        prompt_parts.append("")

        # ReAct指令 - 强化铁律
        prompt_parts.append(f"""使用以下格式回复:

{self.thought_tag}: [你对当前状态的分析]
{self.action_tag}: [工具名称]
{self.action_tag}输入: [JSON格式的工具参数]
{self.observation_tag}: [工具执行结果 - 必须如实记录]
...
{self.answer_tag}: [你对用户的最终答复]

【铁律 - 违反将导致严重错误】
1. 如果工具返回错误（如"文件不存在""权限不足""网络失败"），你必须在 Observation 中如实写出原始错误信息，绝对不允许编造结果、修改路径或假装成功。
2. 当前操作系统是 {os_name}，所有路径必须使用 {os_name} 格式。禁止使用 /home/user/... 等 Linux 路径。
3. 如果某个工具失败，尝试其他方法，但不要编造不存在的路径或结果。
4. 当你有了足够信息，直接给出{self.answer_tag}。
5. 每次只执行一个行动，思考要简洁有力。
6. 行动输入必须是有效JSON。
7. 如果不确定路径是否存在，先用 list_directory 或 view 确认，不要假设。

【代码编辑最佳实践 - 重要】
- 修改代码前，先用 view 工具查看文件内容（带行号）
- 做精确修改时，使用 edit_file 工具（搜索旧文本替换为新文本），而不是 write_file 覆盖整个文件
- 需要插入新代码时，使用 insert_lines 工具（指定 after_line）
- 需要删除代码时，使用 delete_lines 工具（指定 start_line/end_line）
- 搜索代码时，使用 grep 工具（支持正则表达式，比 search_files 更强大）
- 查看项目结构时，使用 view 工具的 recursive 模式
- write_file 只用于创建新文件，不要用于修改已有文件
""")

        # 历史步骤 - 动态窗口 (当前 ReAct 循环内的步骤)
        if history:
            visible_history = self._get_visible_history(history)
            if visible_history:
                prompt_parts.append("--- 当前任务之前的步骤 ---")
                for step in visible_history:
                    prompt_parts.append(f"{self.thought_tag}: {step.thought}")
                    if step.action:
                        prompt_parts.append(f"{self.action_tag}: {step.action}")
                        prompt_parts.append(f"{self.action_tag}输入: {json.dumps(step.action_input, ensure_ascii=False) if step.action_input else '{}'}")
                        prompt_parts.append(f"{self.observation_tag}: {step.observation[:500]}")
                    prompt_parts.append("")

        # 当前查询
        prompt_parts.append(f"--- 当前任务 ---")
        prompt_parts.append(f"用户: {user_query}")
        prompt_parts.append("助手: ")

        return "\n".join(prompt_parts)

    def _get_visible_history(self, history: List[AgentStep]) -> List[AgentStep]:
        """获取可见的历史步骤 - 动态窗口"""
        if self.history_window > 0:
            # 固定窗口
            return history[-self.history_window:]
        else:
            # 动态窗口: 保留关键步骤 (第一步 + 最近5步 + 所有失败步骤)
            if len(history) <= 8:
                return history

            visible = []
            # 第一步 (初始分析)
            if history:
                visible.append(history[0])
            # 最近5步
            visible.extend(history[-5:])
            # 中间失败步骤
            for step in history[1:-5]:
                if not step.success:
                    visible.append(step)

            # 去重并按顺序排列
            seen = set()
            result = []
            for step in visible:
                if step.step_number not in seen:
                    seen.add(step.step_number)
                    result.append(step)
            result.sort(key=lambda s: s.step_number)
            return result

    def _parse_react_response(self, response: str) -> Dict[str, Any]:
        """解析ReAct格式的响应 - 使用可配置标签"""
        result = {
            "type": "unknown",
            "thought": "",
            "action": None,
            "action_input": None,
            "final_answer": None,
        }

        # 尝试提取思考
        thought_pattern = rf"{self.thought_tag}[:：]\s*(.+?)(?=\n(?:{self.action_tag}|{self.answer_tag}|$))"
        thought_match = re.search(thought_pattern, response, re.DOTALL)
        if thought_match:
            result["thought"] = thought_match.group(1).strip()

        # 检查是否是最终回答
        answer_pattern = rf"{self.answer_tag}[:：]\s*(.+)"
        final_match = re.search(answer_pattern, response, re.DOTALL)
        if final_match:
            result["type"] = "final"
            result["final_answer"] = final_match.group(1).strip()
            return result

        # 尝试提取行动
        action_pattern = rf"{self.action_tag}[:：]\s*(\w+)"
        action_match = re.search(action_pattern, response)
        if action_match:
            result["type"] = "action"
            result["action"] = action_match.group(1).strip()

            # 提取行动输入
            input_pattern = rf"{self.action_tag}输入[:：]\s*(\{{.+?\}})"
            input_match = re.search(input_pattern, response, re.DOTALL)
            if input_match:
                try:
                    result["action_input"] = json.loads(input_match.group(1))
                except json.JSONDecodeError:
                    result["action_input"] = {}
            else:
                result["action_input"] = {}

        # 如果都不是, 返回解析错误，让外层重试
        if result["type"] == "unknown":
            result["type"] = "parse_error"
            result["final_answer"] = None
            result["thought"] = f"响应格式无法识别: {response[:100]}..."

        return result

    def run(self, query: str, use_task_model: bool = False) -> Dict[str, Any]:
        """
        运行Agent处理查询

        Args:
            query: 用户查询
            use_task_model: 是否使用Task模型(复杂任务)

        Returns:
            {"answer": str, "steps": List[AgentStep], "tokens": int, "time": float}
        """
        self._history = []
        start_time = time.time()

        logger.info(f"Agent starting: {query[:80]}...")

        for i in range(self.max_iterations):
            step = AgentStep(step_number=i + 1)
            step_start = time.time()

            # 构建ReAct提示
            prompt = self._build_react_prompt(query, self._history)

            # 解析失败重试机制
            parsed = None
            for retry in range(self.parse_retry_count + 1):
                try:
                    messages = [{"role": "user", "content": prompt}]
                    result = self.brain.chat(
                        messages, temperature=self.temperature,
                        max_tokens=1024, use_task_model=use_task_model
                    )
                    response = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                except Exception as e:
                    logger.error(f"LLM call failed: {e}")
                    return {
                        "answer": f"推理引擎错误: {e}",
                        "steps": self._history,
                        "success": False,
                        "error": str(e),
                        "time": time.time() - start_time,
                    }

                parsed = self._parse_react_response(response)

                if parsed["type"] != "unknown" and parsed["type"] != "final":
                    break  # 成功解析

                if parsed["type"] == "final" and parsed["final_answer"]:
                    break  # 得到了最终回答

                if retry < self.parse_retry_count:
                    # 追加格式引导重试
                    logger.warning(f"Parse attempt {retry+1} failed, retrying with format hint...")
                    prompt += (
                        f"\n\n注意: 你的回复格式不正确。"
                        f"请使用以下格式:\n"
                        f"{self.thought_tag}: [你的分析]\n"
                        f"{self.action_tag}: [工具名]\n"
                        f"{self.action_tag}输入: {{\"param\": \"value\"}}\n"
                    )

            if parsed is None:
                parsed = {"type": "final", "final_answer": response, "thought": ""}

            step.thought = parsed.get("thought", "")
            step.duration_ms = (time.time() - step_start) * 1000

            if parsed["type"] == "final":
                step.observation = parsed["final_answer"]
                self._history.append(step)
                logger.info(f"Agent finished in {i+1} steps")
                return {
                    "answer": parsed["final_answer"],
                    "steps": self._history,
                    "success": True,
                    "iterations": i + 1,
                    "time": time.time() - start_time,
                }

            elif parsed["type"] == "parse_error":
                # 解析失败，记录错误并尝试重试（通过循环继续）
                step.observation = f"格式错误: 无法解析响应。请使用正确的格式: {self.thought_tag}: ... / {self.action_tag}: ... / {self.answer_tag}: ..."
                step.success = False
                self._history.append(step)
                logger.warning(f"Parse error at step {i+1}, will retry with format hint")
                # 继续循环，下次 prompt 会包含错误信息引导模型
                continue

            elif parsed["type"] == "action":
                action_name = parsed["action"]
                action_input = parsed.get("action_input", {})
                step.action = action_name
                step.action_input = action_input

                # 执行工具
                tool = self.tools.get(action_name)
                if tool:
                    logger.info(f"Step {i+1}: Calling tool {action_name}")
                    try:
                        observation = tool.function(**action_input)
                        step.observation = str(observation)
                        step.success = True
                    except TypeError as e:
                        step.observation = f"工具参数错误: {e}"
                        step.success = False
                    except Exception as e:
                        step.observation = f"工具执行错误: {e}\n{traceback.format_exc()}"
                        step.success = False
                else:
                    available = self.tools.list_tool_names()
                    step.observation = f"工具 '{action_name}' 不存在。可用工具: {', '.join(available)}"
                    step.success = False

                self._history.append(step)
            else:
                # 其他未知类型，记录并尝试继续
                step.observation = f"响应类型未知: {parsed.get('type', 'unknown')}"
                step.success = False
                self._history.append(step)
                logger.warning(f"Unknown response type at step {i+1}, retrying...")
                continue

        # 超时 - 返回当前状态
        logger.warning(f"Agent reached max iterations ({self.max_iterations})")
        return {
            "answer": f"任务超时, 已执行{len(self._history)}个步骤。最后观察: {self._history[-1].observation[:200] if self._history else '无'}",
            "steps": self._history,
            "success": False,
            "error": "max_iterations_reached",
            "iterations": self.max_iterations,
            "time": time.time() - start_time,
        }

    def run_streaming(self, query: str, use_task_model: bool = False) -> Generator[Dict[str, Any], None, None]:
        """
        流式运行Agent - 逐步 yield 状态

        Yields:
            {"type": "thought"/"action"/"observation"/"answer",
             "content": str, "step": int, ...}
        """
        self._history = []
        start_time = time.time()

        yield {"type": "start", "query": query, "time": start_time}

        for i in range(self.max_iterations):
            step = AgentStep(step_number=i + 1)
            prompt = self._build_react_prompt(query, self._history)

            try:
                # 流式生成推理
                full_response = ""
                yield {"type": "thinking", "step": i + 1}

                messages = [{"role": "user", "content": prompt}]
                for token in self.brain.generate_streaming(
                    prompt=prompt, temperature=self.temperature,
                    max_tokens=1024, use_task_model=use_task_model
                ):
                    full_response += token
                    yield {"type": "token", "content": token, "step": i + 1}

            except Exception as e:
                yield {"type": "error", "content": str(e)}
                return

            # 解析响应
            parsed = self._parse_react_response(full_response)
            step.thought = parsed.get("thought", "")

            if parsed["type"] == "final":
                yield {"type": "answer", "content": parsed["final_answer"], "step": i + 1}
                self._history.append(step)
                return

            elif parsed["type"] == "parse_error":
                step.observation = f"格式错误: 无法解析响应。请使用正确的格式。"
                step.success = False
                self._history.append(step)
                yield {"type": "observation", "content": step.observation, "step": i + 1}
                continue

            elif parsed["type"] == "action":
                action_name = parsed["action"]
                action_input = parsed.get("action_input", {})
                step.action = action_name
                step.action_input = action_input

                yield {"type": "action", "tool": action_name, "input": action_input, "step": i + 1}

                tool = self.tools.get(action_name)
                if tool:
                    try:
                        observation = tool.function(**action_input)
                        step.observation = str(observation)
                        step.success = True
                    except Exception as e:
                        step.observation = f"工具执行错误: {e}"
                        step.success = False
                else:
                    step.observation = f"工具 '{action_name}' 不存在"
                    step.success = False

                yield {"type": "observation", "content": step.observation[:500], "step": i + 1}
                self._history.append(step)
            else:
                yield {"type": "answer", "content": full_response, "step": i + 1}
                return

        yield {"type": "timeout", "iterations": self.max_iterations}

    def chat(self, message: str) -> str:
        """简单对话模式 (不使用ReAct循环)"""
        try:
            result = self.brain.chat(
                [{"role": "user", "content": message}],
                temperature=self.temperature,
                max_tokens=512,
            )
            return result.get("choices", [{}])[0].get("message", {}).get("content", "")
        except Exception as e:
            return f"对话错误: {e}"

    def chat_streaming(self, message: str) -> Generator[str, None, None]:
        """流式简单对话"""
        yield from self.brain.generate_streaming(
            prompt=message, temperature=self.temperature, max_tokens=512
        )

    def clear_history(self):
        """清除对话历史"""
        self._history = []
        self._conversation = []

    def register_tool(self, tool: Tool):
        """注册自定义工具"""
        self.tools.register(tool)

    def get_status(self) -> dict:
        """获取Agent状态"""
        return {
            "tools_count": self.tools.count,
            "tools": self.tools.list_tool_names(),
            "tools_by_group": {
                g: [t.name for t in self.tools.get_tools_by_group(g)]
                for g in ["knowledge", "reasoning", "action"]
            },
            "history_steps": len(self._history),
            "max_iterations": self.max_iterations,
            "sandbox_enabled": self._sandbox_enabled,
        }
