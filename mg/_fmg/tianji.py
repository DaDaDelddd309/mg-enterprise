"""
天机OS V3.0 - 任务调度决策引擎
负责: 意图分析 → 策略选择 → 权重计算 → Plan-then-Execute
"""
import re
import json
import logging
import time
from typing import Optional, Dict, List, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger("mg.tianji")


class Strategy(Enum):
    """执行策略"""
    DIRECT_CHAT = "direct_chat"          # 简单对话, 无需工具
    REACT_LOOP = "react_loop"            # ReAct循环, 逐步推理
    PLAN_THEN_EXECUTE = "plan_then_execute"  # 先规划再执行
    CAUSAL_DAG = "causal_dag"            # 因果DAG执行 (V3.0 遗留)
    LONG_CHAIN = "long_chain"            # 长链规划器 (V3.1 新增，对标 Claude CLI)


class TaskComplexity(Enum):
    """任务复杂度"""
    SIMPLE = "simple"        # 简单问答
    MEDIUM = "medium"        # 需要工具调用
    COMPLEX = "complex"      # 多步骤复杂任务
    OPEN_ENDED = "open_ended"  # 开放式创造性任务


@dataclass
class TianJiScore:
    """天机评分结果"""
    strategy: Strategy
    complexity: TaskComplexity
    confidence: float  # 0-1
    scores: Dict[str, float]  # 各维度得分
    reasoning: str  # 决策理由


class TianJiOS:
    """
    天机OS V3.0 - 任务调度决策引擎

    职责:
    1. 意图分析: 规则引擎识别任务类型和所需工具
    2. 复杂度评估: 评估任务需要多少步、什么级别的推理
    3. 策略选择: direct_chat / react_loop / plan_then_execute / causal_dag
    4. 动态权重: 不再固定C维度50%, 按任务动态调整
    5. Plan-then-Execute: 复杂任务先规划再执行
    """

    # 意图识别规则 (规则引擎, 不依赖LLM)
    INTENT_RULES = [
        # (pattern, intent, required_tools, complexity)
        # 注意: 优先级从高到低, "修改"要在"下载"前面
        # 简单计算应该是SIMPLE复杂度 - 增加更多匹配模式
        (r"(计算|算一下|等于多少|等于几|等于.*？|等于多少|math|calculate|1\+1|2\+2)", "computation", [], TaskComplexity.SIMPLE),
        # 系统管理任务 - 最高优先级，让它能够匹配
        (r"(清理|清一下|腾出|释放|瘦身).*(c盘|c:|系统盘|磁盘|硬盘|空间|垃圾)", "system_cleanup", ["system_tools"], TaskComplexity.COMPLEX),
        (r"(c盘|c:|系统盘|磁盘|硬盘).*(清理|分析|检查|释放|腾出|优化)", "system_cleanup", ["system_tools"], TaskComplexity.COMPLEX),
        (r"(系统|电脑).*(加速|优化|清理|变慢|卡|状态)", "system_management", ["system_tools"], TaskComplexity.MEDIUM),
        (r"(修改|编辑|更新|改|modify|edit|update)", "modify", ["read_file", "write_file"], TaskComplexity.MEDIUM),
        (r"(搜索|查找|找一下|search|find|google)", "search", ["search_files", "web_search"], TaskComplexity.MEDIUM),
        (r"(读取|看看|查看|read|cat|open)", "file_read", ["read_file"], TaskComplexity.SIMPLE),
        (r"(写入|保存|创建|write|save|create)", "file_write", ["write_file"], TaskComplexity.MEDIUM),
        (r"(运行|执行|跑一下|run|execute)", "code_execution", ["run_command"], TaskComplexity.MEDIUM),
        (r"(列出|目录|ls|dir|list)", "directory_list", ["list_directory"], TaskComplexity.SIMPLE),
        (r"(分析|总结|解释|analyze|summarize|explain)", "analysis", [], TaskComplexity.MEDIUM),
        (r"(下载|安装|配置|download|install|setup)", "download_install", ["run_command", "web_search"], TaskComplexity.COMPLEX),
        (r"(开发|写代码|编程|code|program|develop)", "development", ["write_file", "run_command", "read_file"], TaskComplexity.COMPLEX),
        (r"(调试|修复|debug|fix|troubleshoot)", "debugging", ["read_file", "run_command", "write_file"], TaskComplexity.COMPLEX),
        (r"(帮我|请帮我|请给|帮我完成|帮我做)", "assistance", [], TaskComplexity.COMPLEX),
        (r"(为什么|怎么做到|原理是什么|how does|why)", "deep_reasoning", [], TaskComplexity.OPEN_ENDED),
    ]

    def __init__(self, config, brain=None):
        self.config = config
        self.brain = brain

        # 权重配置
        weights_cfg = config.get("tianji", "weights", default={})
        self.weights = {
            "task_complexity": weights_cfg.get("task_complexity", 0.35) if isinstance(weights_cfg, dict) else 0.35,
            "tool_availability": weights_cfg.get("tool_availability", 0.25) if isinstance(weights_cfg, dict) else 0.25,
            "model_capability": weights_cfg.get("model_capability", 0.25) if isinstance(weights_cfg, dict) else 0.25,
            "resource_cost": weights_cfg.get("resource_cost", 0.15) if isinstance(weights_cfg, dict) else 0.15,
        }

        self.default_strategy = config.get("tianji", "default_strategy", default="causal_dag")
        self._decision_history: List[TianJiScore] = []

    def decide_strategy(self, query: str) -> str:
        """
        决策执行策略

        Args:
            query: 用户查询

        Returns:
            策略名称: "direct_chat" / "react_loop" / "plan_then_execute" / "causal_dag"
        """
        score = self._evaluate(query)
        self._decision_history.append(score)
        logger.info(f"TianJi decision: {score.strategy.value} (confidence={score.confidence:.2f}, "
                     f"complexity={score.complexity.value}) - {score.reasoning}")
        return score.strategy.value

    def _evaluate(self, query: str) -> TianJiScore:
        """评估任务并选择策略"""
        # 1. 规则引擎识别意图
        intent, required_tools, complexity = self._match_intent(query)

        # 2. 各维度评分
        scores = {}

        # 2a. 任务复杂度评分
        complexity_scores = {
            TaskComplexity.SIMPLE: 0.2,
            TaskComplexity.MEDIUM: 0.5,
            TaskComplexity.COMPLEX: 0.8,
            TaskComplexity.OPEN_ENDED: 0.9,
        }
        scores["task_complexity"] = complexity_scores.get(complexity, 0.5)

        # 2b. 工具可用性评分
        if not required_tools:
            scores["tool_availability"] = 1.0  # 不需要工具
        else:
            # 检查所需工具是否都可用
            available = self._check_tool_availability(required_tools)
            scores["tool_availability"] = len(available) / len(required_tools) if required_tools else 1.0

        # 2c. 模型能力评分 (基于模型大小估算)
        model_score = self._estimate_model_capability()
        scores["model_capability"] = model_score

        # 2d. 资源成本评分 (复杂度越高成本越高, 得分越低)
        scores["resource_cost"] = 1.0 - scores["task_complexity"]

        # 3. 加权综合得分
        weighted_score = sum(
            scores[dim] * self.weights[dim]
            for dim in self.weights
        )

        # 4. 选择策略 (V3.1 更新: 复杂任务优先走 LONG_CHAIN)
        if complexity == TaskComplexity.SIMPLE and not required_tools:
            strategy = Strategy.DIRECT_CHAT
            confidence = 0.9
            reasoning = f"简单问答, 无需工具 (意图={intent})"
        elif scores["task_complexity"] >= 0.8 and scores["tool_availability"] >= 0.5:
            # V3.1: 复杂多步任务使用长链规划器 (替代 causal_dag)
            strategy = Strategy.LONG_CHAIN
            confidence = min(weighted_score + 0.1, 1.0)
            reasoning = f"复杂多步任务 → 长链规划器 (意图={intent}, 复杂度={complexity.value})"
        elif scores["task_complexity"] >= 0.4:
            # 中等复杂度也走 LONG_CHAIN，让规划器自行判断是否需要多步
            # 阈值0.4确保MEDIUM(0.5)也能触发LONG_CHAIN
            strategy = Strategy.LONG_CHAIN
            confidence = weighted_score
            reasoning = f"中等复杂度 → 长链规划器动态规划 (意图={intent})"
        elif required_tools:
            strategy = Strategy.REACT_LOOP
            confidence = weighted_score
            reasoning = f"需要工具调用 (意图={intent}, 工具={required_tools})"
        else:
            # 默认不再直接聊天，让 ReAct 循环自行判断是否需要工具
            strategy = Strategy.REACT_LOOP
            confidence = 0.65
            reasoning = f"默认走 ReAct 循环，由模型判断是否需要工具 (意图={intent})"

        return TianJiScore(
            strategy=strategy,
            complexity=complexity,
            confidence=confidence,
            scores=scores,
            reasoning=reasoning,
        )

    def _match_intent(self, query: str) -> Tuple[str, List[str], TaskComplexity]:
        """规则引擎匹配意图"""
        query_lower = query.lower()

        for pattern, intent, tools, complexity in self.INTENT_RULES:
            if re.search(pattern, query_lower):
                return intent, tools, complexity

        # === 智能兜底判断: 不再默认 simple_chat ===
        # 检查是否涉及文件/路径操作
        file_keywords = ["文件", "文件夹", "目录", "路径", "desktop", "桌面", "document",
                         "文档", "打开", "查看", "读取", "列出", "有什么", "内容", "txt", "py", "md"]
        if any(kw in query_lower for kw in file_keywords):
            return "file_operation", ["read_file", "list_directory"], TaskComplexity.MEDIUM

        # 检查是否涉及搜索/查询
        search_keywords = ["搜索", "查找", "查询", "是什么", "什么是", "怎么样",
                           "为什么", "如何", "怎么", "谁", "哪里", "多少", "最新", "新闻"]
        if any(kw in query_lower for kw in search_keywords):
            return "information_search", ["web_search"], TaskComplexity.MEDIUM

        # 检查是否涉及代码/计算
        code_keywords = ["代码", "编程", "写个", "实现", "函数", "脚本", "程序",
                         "计算", "等于", "公式", "运行", "执行", "debug", "bug"]
        if any(kw in query_lower for kw in code_keywords):
            return "development", ["write_file", "run_command"], TaskComplexity.COMPLEX

        # 纯闲聊关键词 (短句且只有这些词)
        chat_keywords = ["你好", "在吗", "谢谢", "再见", "嗨", "hello", "hi", "hey"]
        is_chat = any(kw in query_lower for kw in chat_keywords) and len(query) < 20
        # 检查是否只有寒暄词
        only_chat = all(any(kw in w for kw in chat_keywords) or len(w) < 2
                        for w in query_lower.split())

        if is_chat or only_chat:
            return "simple_chat", [], TaskComplexity.SIMPLE

        # 根据查询长度和特征做进一步判断
        word_count = len(query.split())
        has_multiple_questions = query.count("?") + query.count("？") > 1
        has_chain_words = any(w in query for w in ["然后", "接着", "之后", "再", "and then", "after that"])

        if has_multiple_questions or has_chain_words:
            return "multi_step", [], TaskComplexity.COMPLEX
        elif word_count > 30:
            return "long_query", [], TaskComplexity.MEDIUM
        else:
            # 默认不再 simple_chat，让 ReAct 判断
            return "general_task", [], TaskComplexity.MEDIUM

    def _check_tool_availability(self, required_tools: List[str]) -> List[str]:
        """检查工具可用性"""
        # 这里无法直接访问 agent.tools, 因为 agent 可能还未创建
        # 返回假设可用的工具 (内置工具总是可用的)
        builtin_tools = {"read_file", "write_file", "run_command", "search_files",
                         "list_directory", "think", "get_time"}
        return [t for t in required_tools if t in builtin_tools]

    def _estimate_model_capability(self) -> float:
        """估算模型能力评分"""
        if not self.brain:
            return 0.3

        # 基于已注册模型的大小估算
        model_sizes = [m.size_gb for m in self.brain.models.values()]
        if not model_sizes:
            return 0.2

        max_size = max(model_sizes)
        # 0.5B → 0.2, 3.8B → 0.5, 7B → 0.7, 14B+ → 0.9
        if max_size >= 14:
            return 0.9
        elif max_size >= 7:
            return 0.7
        elif max_size >= 3:
            return 0.5
        elif max_size >= 1:
            return 0.3
        else:
            return 0.2

    def plan_and_execute(self, query: str, agent) -> Dict[str, Any]:
        """
        Plan-then-Execute 模式

        1. 让LLM生成执行计划 (简化格式, 不要求JSON)
        2. 按计划逐步执行 ReAct 循环
        """
        if not agent:
            return {"answer": "Agent未初始化", "success": False}

        # 生成计划
        plan = self._generate_plan(query, agent)

        if not plan or not plan.get("steps"):
            # 计划生成失败, 退化为普通 ReAct
            logger.warning("Plan generation failed, falling back to ReAct")
            return agent.run(query)

        # 执行计划
        logger.info(f"Executing plan with {len(plan['steps'])} steps")
        results = []
        for i, step_desc in enumerate(plan["steps"]):
            step_query = f"执行计划步骤 {i+1}/{len(plan['steps'])}: {step_desc}"
            result = agent.run(step_query)
            results.append(result)

            # 如果某步失败, 记录但继续
            if not result.get("success", True):
                logger.warning(f"Step {i+1} failed: {result.get('answer', '')[:100]}")

        # 综合结果
        final_answers = [r.get("answer", "") for r in results if r.get("answer")]
        final_answer = "\n\n".join(f"步骤{i+1}结果:\n{a}" for i, a in enumerate(final_answers))

        return {
            "answer": final_answer,
            "success": any(r.get("success", True) for r in results),
            "plan": plan,
            "steps_results": results,
        }

    def _generate_plan(self, query: str, agent) -> Optional[Dict]:
        """生成执行计划 (简化格式)"""
        plan_prompt = f"""分析以下任务, 生成执行计划。

任务: {query}

请按以下格式输出计划 (每行一步):

步骤1: [描述]
步骤2: [描述]
...

只输出步骤, 不需要其他内容。"""

        try:
            plan_text = agent.brain.generate(plan_prompt, temperature=0.3, max_tokens=512)

            # 解析步骤
            steps = []
            for line in plan_text.strip().split("\n"):
                line = line.strip()
                # 匹配 "步骤N:" 或 "N." 或 "N:" 格式
                match = re.match(r'(?:步骤\s*)?(\d+)[.::：]\s*(.+)', line)
                if match:
                    steps.append(match.group(2).strip())
                elif line and not line.startswith("#") and len(line) > 5:
                    # 纯文本步骤
                    steps.append(line)

            return {"steps": steps, "raw_plan": plan_text}
        except Exception as e:
            logger.error(f"Plan generation failed: {e}")
            return None

    def get_status(self) -> dict:
        """获取天机OS状态"""
        return {
            "enabled": True,
            "default_strategy": self.default_strategy,
            "weights": self.weights,
            "decisions_made": len(self._decision_history),
            "last_strategy": self._decision_history[-1].strategy.value if self._decision_history else None,
        }
