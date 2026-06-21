"""
MG 子任务执行引擎 V3.1
负责执行单个子任务，内部使用强化版 ReAct 循环
集成: 偏离检测 · 验证门 · 自动重试 · 代码质量检查
"""
import os
import re
import ast
import json
import time
import logging
from typing import Dict, List, Any, Optional, Tuple, Generator
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger("mg.executor")


class SubtaskState(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_CLARIFICATION = "needs_clarification"
    ROLLED_BACK = "rolled_back"


@dataclass
class SubTask:
    """子任务定义"""
    id: str
    description: str
    tool_candidates: List[str] = field(default_factory=list)
    success_criteria: List[str] = field(default_factory=list)
    max_attempts: int = 3
    # 执行结果
    state: SubtaskState = SubtaskState.PENDING
    attempt: int = 0
    output: str = ""
    error_message: str = ""
    duration_ms: float = 0.0
    # 执行日志
    execution_log: List[Dict] = field(default_factory=list)
    # 是否允许并行 (如果与其他子任务无依赖)
    parallel: bool = True
    # 回滚策略: "retry_same" | "retry_alternative" | "skip" | "escalate"
    rollback_strategy: str = "retry_alternative"


class VerifyGateV2:
    """增强版验证门 — 针对代码/文件操作做深度验证"""

    def __init__(self, config):
        self.config = config

    def verify(self, subtask: SubTask, output: str, tool_used: str = "") -> Tuple[bool, str]:
        if not output or not output.strip():
            return False, "输出为空"

        # 1. 失败词检测 (带恢复豁免)
        failure_indicators = ["无法", "做不到", "不可能", "失败", "错误",
                              "can't", "failed", "error", "impossible", "unable"]
        recovery_words = ["但是", "不过", "已经", "现在可以", "已修复", "已解决",
                          "however", "but", "now", "fixed", "resolved", "success"]
        has_recovery = any(w in output for w in recovery_words)
        if not has_recovery and len(output) < 150:
            for word in failure_indicators:
                if word in output.lower():
                    return False, f"输出包含失败词且无恢复信号: '{word}'"

        # 2. 成功标准检查
        if subtask.success_criteria:
            criteria_met = 0
            for criterion in subtask.success_criteria:
                # 简化的成功标准检查: 看输出中是否包含关键信息
                key_parts = re.findall(r'\w+', criterion.lower())
                if key_parts:
                    matched = sum(1 for p in key_parts if p in output.lower())
                    if matched / len(key_parts) > 0.3:
                        criteria_met += 1
            if criteria_met == 0 and len(output) < 100:
                return False, "未满足任何成功标准"

        # 3. 代码语法检查 (如果是代码相关任务)
        if self._is_code_task(subtask, tool_used):
            syntax_error = self._check_code_syntax(output)
            if syntax_error:
                return False, f"代码语法错误: {syntax_error}"

        return True, "验证通过"

    @staticmethod
    def _is_code_task(subtask: SubTask, tool_used: str) -> bool:
        code_tools = ["write_file", "edit_file", "insert_lines", "code_execute"]
        if tool_used in code_tools:
            return True
        desc_lower = subtask.description.lower()
        code_keywords = ["代码", "python", "script", "函数", "class", "def ", "import ", "编写", "修改代码"]
        return any(kw in desc_lower for kw in code_keywords)

    @staticmethod
    def _check_code_syntax(content: str) -> Optional[str]:
        code_blocks = re.findall(r'```(?:python)?\s*\n(.*?)```', content, re.DOTALL)
        if not code_blocks:
            # 尝试直接解析整个内容
            code_blocks = [content]
        for code in code_blocks:
            code = code.strip()
            if len(code) < 10:
                continue
            try:
                ast.parse(code)
            except SyntaxError as e:
                return f"line {e.lineno}: {e.msg}"
        return None


class DeviationDetectorV2:
    """增强版偏离检测器 — 追踪子任务级偏离"""

    def __init__(self, config):
        self.threshold = config.get("planner", "deviation_threshold", default=0.5)
        self._subtask_goals: Dict[str, str] = {}  # subtask_id -> goal
        self._trajectory: Dict[str, List[str]] = {}  # subtask_id -> steps

    def set_subtask_goal(self, subtask_id: str, goal: str):
        self._subtask_goals[subtask_id] = goal
        self._trajectory[subtask_id] = []

    def check_deviation(self, subtask_id: str, current_output: str, step_description: str) -> Tuple[bool, float]:
        self._trajectory.setdefault(subtask_id, []).append(step_description)
        score = 1.0

        # 1. 输出是否为空或错误开头
        if not current_output or current_output.startswith(("错误", "失败", "【搜索失败")):
            score -= 0.3

        # 2. 消极词检测
        negative = ["无法", "做不到", "不可能", "不行", "can't", "impossible", "unable"]
        if any(w in current_output.lower() for w in negative):
            score -= 0.4

        # 3. 循环检测
        traj = self._trajectory.get(subtask_id, [])
        if len(traj) > 2:
            recent = traj[-3:]
            if len(set(recent)) < len(recent):
                score -= 0.3

        # 4. 输出长度异常
        if len(current_output) < 15:
            score -= 0.2

        is_deviated = score < self.threshold
        if is_deviated:
            logger.warning(f"[Subtask {subtask_id}] Deviation detected (score={score:.2f})")
        return is_deviated, score


class SubtaskExecutor:
    """
    子任务执行器 — 执行单个子任务的完整 ReAct 循环
    对标 Claude CLI 的单步执行能力
    """

    def __init__(self, brain, agent, config):
        self.brain = brain
        self.agent = agent
        self.config = config
        self.verify_gate = VerifyGateV2(config)
        self.deviation_detector = DeviationDetectorV2(config)

    def execute(self, subtask: SubTask, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """同步执行子任务"""
        start = time.time()
        self.deviation_detector.set_subtask_goal(subtask.id, subtask.description)
        subtask.state = SubtaskState.RUNNING

        # 构建子任务专用的 ReAct prompt
        prompt = self._build_subtask_prompt(subtask, context)

        for attempt in range(subtask.max_attempts):
            subtask.attempt = attempt + 1
            logger.info(f"[Subtask {subtask.id}] Attempt {attempt + 1}/{subtask.max_attempts}")

            # 让 LLM 生成执行计划 (思考 + 工具选择)
            llm_response = self._call_llm(prompt)
            if not llm_response:
                subtask.error_message = "LLM 无响应"
                continue

            # 解析 LLM 响应: 期望格式是 JSON 或 ReAct 格式
            parsed = self._parse_llm_response(llm_response)

            if parsed["type"] == "direct_answer":
                # LLM 认为可以直接回答，不需要工具
                output = parsed["content"]
                subtask.output = output
                passed, reason = self.verify_gate.verify(subtask, output)
                if passed:
                    subtask.state = SubtaskState.COMPLETED
                    subtask.duration_ms = (time.time() - start) * 1000
                    return {"success": True, "output": output, "tool_used": "llm_direct"}
                else:
                    subtask.execution_log.append({"attempt": attempt + 1, "error": reason, "output": output[:200]})
                    prompt += f"\n\n[验证失败] {reason}\n请修正后重试。"
                    continue

            elif parsed["type"] == "tool_call":
                # 执行工具调用
                tool_name = parsed["tool_name"]
                tool_args = parsed["tool_args"]
                output = self._execute_tool(tool_name, tool_args)

                subtask.output = output
                passed, reason = self.verify_gate.verify(subtask, output, tool_name)

                # 偏离检测
                is_deviated, dev_score = self.deviation_detector.check_deviation(
                    subtask.id, output, f"{tool_name}({json.dumps(tool_args, ensure_ascii=False)[:100]})"
                )

                if passed and not is_deviated:
                    subtask.state = SubtaskState.COMPLETED
                    subtask.duration_ms = (time.time() - start) * 1000
                    return {"success": True, "output": output, "tool_used": tool_name}
                else:
                    error_msg = reason if not passed else f"偏离检测触发 (score={dev_score:.2f})"
                    subtask.execution_log.append({
                        "attempt": attempt + 1,
                        "tool": tool_name,
                        "error": error_msg,
                        "output": output[:200]
                    })
                    prompt += f"\n\n[执行反馈] 工具 {tool_name} 执行结果:\n{output[:500]}\n\n[问题] {error_msg}\n请尝试其他方法或调整参数后重试。"
                    continue

            else:
                # 无法解析
                subtask.execution_log.append({"attempt": attempt + 1, "error": "无法解析 LLM 响应"})
                prompt += f"\n\n[格式错误] 请使用以下格式回复:\n思考: ...\n行动: ...\n参数: {{...}}\n或直接给出答案。"
                continue

        # 所有尝试失败
        subtask.state = SubtaskState.FAILED
        subtask.duration_ms = (time.time() - start) * 1000
        return {"success": False, "output": subtask.error_message or "所有尝试均失败", "tool_used": "none"}

    def execute_streaming(self, subtask: SubTask, context: Dict[str, Any] = None) -> Generator[Dict[str, Any], None, None]:
        """流式执行子任务"""
        start = time.time()
        self.deviation_detector.set_subtask_goal(subtask.id, subtask.description)
        subtask.state = SubtaskState.RUNNING

        yield {"type": "subtask_start", "subtask_id": subtask.id, "description": subtask.description}

        prompt = self._build_subtask_prompt(subtask, context)

        for attempt in range(subtask.max_attempts):
            subtask.attempt = attempt + 1
            yield {"type": "subtask_attempt", "subtask_id": subtask.id, "attempt": attempt + 1}

            llm_response = self._call_llm(prompt)
            if not llm_response:
                yield {"type": "subtask_error", "subtask_id": subtask.id, "error": "LLM 无响应"}
                continue

            parsed = self._parse_llm_response(llm_response)

            if parsed["type"] == "direct_answer":
                output = parsed["content"]
                subtask.output = output
                passed, reason = self.verify_gate.verify(subtask, output)
                if passed:
                    subtask.state = SubtaskState.COMPLETED
                    subtask.duration_ms = (time.time() - start) * 1000
                    yield {"type": "subtask_complete", "subtask_id": subtask.id, "output": output}
                    return
                else:
                    yield {"type": "subtask_verify_failed", "subtask_id": subtask.id, "reason": reason}
                    prompt += f"\n\n[验证失败] {reason}\n请修正后重试。"
                    continue

            elif parsed["type"] == "tool_call":
                tool_name = parsed["tool_name"]
                tool_args = parsed["tool_args"]
                yield {"type": "subtask_tool_call", "subtask_id": subtask.id,
                       "tool": tool_name, "args": tool_args}

                output = self._execute_tool(tool_name, tool_args)
                yield {"type": "subtask_tool_result", "subtask_id": subtask.id,
                       "tool": tool_name, "output": output[:300]}

                subtask.output = output
                passed, reason = self.verify_gate.verify(subtask, output, tool_name)
                is_deviated, dev_score = self.deviation_detector.check_deviation(
                    subtask.id, output, tool_name
                )

                if passed and not is_deviated:
                    subtask.state = SubtaskState.COMPLETED
                    subtask.duration_ms = (time.time() - start) * 1000
                    yield {"type": "subtask_complete", "subtask_id": subtask.id, "output": output}
                    return
                else:
                    error_msg = reason if not passed else f"偏离检测触发 (score={dev_score:.2f})"
                    yield {"type": "subtask_retry", "subtask_id": subtask.id, "reason": error_msg}
                    prompt += f"\n\n[执行反馈] {error_msg}\n输出: {output[:300]}\n请调整策略后重试。"
                    continue
            else:
                yield {"type": "subtask_parse_error", "subtask_id": subtask.id}
                prompt += "\n\n[格式错误] 请使用正确格式。"
                continue

        subtask.state = SubtaskState.FAILED
        subtask.duration_ms = (time.time() - start) * 1000
        yield {"type": "subtask_failed", "subtask_id": subtask.id, "error": subtask.error_message or "所有尝试均失败"}

    def _build_subtask_prompt(self, subtask: SubTask, context: Dict[str, Any] = None) -> str:
        import platform
        os_name = platform.system()
        cwd = os.getcwd()

        parts = [
            "你是 MG (Machine Genius) 的执行代理。当前正在执行一个子任务。",
            "",
            f"【子任务】{subtask.description}",
        ]

        if subtask.success_criteria:
            parts.append("【成功标准】")
            for c in subtask.success_criteria:
                parts.append(f"- {c}")

        parts.append(f"【环境】操作系统: {os_name}, 当前目录: {cwd}")

        if context:
            parts.append("【上下文信息】")
            for k, v in context.items():
                v_str = str(v)[:300]
                parts.append(f"- {k}: {v_str}")

        if subtask.tool_candidates:
            parts.append(f"【可用工具】{', '.join(subtask.tool_candidates)}")

        parts.extend([
            "",
            "请按以下格式回复:",
            "",
            "格式1 - 需要工具执行:",
            "思考: [你的分析]",
            "行动: [工具名称]",
            "参数: {\"参数名\": \"参数值\"}",
            "",
            "格式2 - 直接回答:",
            "回答: [你的完整回答]",
            "",
            "规则:",
            "1. 如果任务需要操作文件/代码，请使用工具",
            "2. 如果任务只需推理/分析，可直接回答",
            "3. 参数必须是合法 JSON",
            "4. 路径必须使用当前操作系统格式",
            "5. 如果工具执行失败，在思考中分析原因并尝试其他方法",
        ])

        return "\n".join(parts)

    def _call_llm(self, prompt: str, max_tokens: int = 1024) -> Optional[str]:
        """调用 LLM 生成响应"""
        if not self.brain or self.brain.is_fallback_mode:
            return None
        try:
            return self.brain.generate(prompt, temperature=0.3, max_tokens=max_tokens)
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            return None

    def _parse_llm_response(self, response: str) -> Dict[str, Any]:
        """解析 LLM 响应"""
        response = response.strip()

        # 检查是否是直接回答格式
        answer_match = re.search(r'^(?:回答|answer)\s*[:：]\s*(.+)', response, re.IGNORECASE | re.DOTALL)
        if answer_match:
            return {"type": "direct_answer", "content": answer_match.group(1).strip()}

        # 检查 ReAct 格式
        thought_match = re.search(r'(?:思考|thought)\s*[:：]\s*(.+?)(?=\n(?:行动|action)\s*[:：])', response, re.DOTALL | re.IGNORECASE)
        action_match = re.search(r'(?:行动|action)\s*[:：]\s*(\S+)', response, re.IGNORECASE)
        param_match = re.search(r'(?:参数|args|parameters?|输入)\s*[:：]\s*(\{.*\})', response, re.DOTALL | re.IGNORECASE)

        if action_match:
            tool_name = action_match.group(1).strip()
            tool_args = {}
            if param_match:
                try:
                    tool_args = json.loads(param_match.group(1).strip())
                except json.JSONDecodeError:
                    # 尝试修复常见的 JSON 错误
                    try:
                        fixed = param_match.group(1).strip().replace("'", '"')
                        tool_args = json.loads(fixed)
                    except (json.JSONDecodeError, ValueError):
                        tool_args = {"raw": param_match.group(1).strip()}
            return {
                "type": "tool_call",
                "tool_name": tool_name,
                "tool_args": tool_args,
                "thought": thought_match.group(1).strip() if thought_match else ""
            }

        # 如果什么都没匹配到，但响应较长，视为直接回答
        if len(response) > 30:
            return {"type": "direct_answer", "content": response}

        return {"type": "unknown", "raw": response}

    def _execute_tool(self, tool_name: str, tool_args: Dict[str, Any]) -> str:
        """执行工具调用"""
        if not self.agent:
            return "错误: Agent 未初始化"

        tool = self.agent.tools.get(tool_name)
        if not tool:
            # 尝试匹配相似工具名
            available = list(self.agent.tools._tools.keys()) if hasattr(self.agent.tools, '_tools') else []
            similar = [t for t in available if tool_name.lower() in t.lower() or t.lower() in tool_name.lower()]
            if similar:
                return f"错误: 工具 '{tool_name}' 不存在。你是否想使用: {', '.join(similar)}?"
            return f"错误: 工具 '{tool_name}' 不存在。可用工具: {', '.join(available[:10])}"

        try:
            result = tool.function(**tool_args)
            return str(result) if result is not None else "(无输出)"
        except TypeError as e:
            # 参数错误，尝试提供参数信息
            import inspect
            sig = inspect.signature(tool.function)
            params = list(sig.parameters.keys())
            return f"错误: 参数不匹配。工具 '{tool_name}' 需要参数: {params}。你提供了: {list(tool_args.keys())}。详情: {e}"
        except Exception as e:
            return f"错误: 工具执行异常: {e}"
