"""
天机OS V3.2 - 智能决策引擎 (重构版)
负责: 多维度意图分析 → 动态策略选择 → 自适应执行

核心改进:
1. 不再硬编码规则，使用LLM做意图分析
2. 多维度评分：任务复杂度、工具匹配度、历史成功率、系统资源
3. 动态策略调整：根据执行结果反馈优化决策
4. 支持C盘清理等系统管理任务
"""
import re
import json
import logging
import time
from typing import Optional, Dict, List, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict

logger = logging.getLogger("mg.tianji_smart")


class Strategy(Enum):
    """执行策略"""
    DIRECT_CHAT = "direct_chat"          # 简单对话, 无需工具
    REACT_LOOP = "react_loop"            # ReAct循环, 逐步推理
    LONG_CHAIN = "long_chain"            # 长链规划器 (复杂任务)
    SYSTEM_TASK = "system_task"          # 系统管理任务 (新增)


class TaskComplexity(Enum):
    """任务复杂度"""
    SIMPLE = "simple"        # 简单问答
    MEDIUM = "medium"        # 需要工具调用
    COMPLEX = "complex"      # 多步骤复杂任务
    SYSTEM = "system"        # 系统级任务 (新增)


@dataclass
class DecisionRecord:
    """决策记录（用于学习和优化）"""
    query: str
    intent: str
    strategy: str
    complexity: str
    success: bool
    execution_time: float
    timestamp: float
    feedback_score: Optional[float] = None  # 用户反馈评分


@dataclass
class TianJiScore:
    """天机评分结果"""
    strategy: Strategy
    complexity: TaskComplexity
    confidence: float  # 0-1
    scores: Dict[str, float]  # 各维度得分
    reasoning: str  # 决策理由
    intent_analysis: Dict[str, Any]  # 意图分析结果


class SmartTianJi:
    """
    天机OS V3.2 - 智能决策引擎
    
    改进点:
    1. LLM辅助意图分析（不再硬编码）
    2. 多维度动态评分
    3. 历史决策学习
    4. 系统任务识别（C盘清理等）
    """
    
    def __init__(self, config, brain=None):
        self.config = config
        self.brain = brain
        
        # 决策历史（用于学习）
        self.decision_history: List[DecisionRecord] = []
        
        # 意图分析缓存（避免重复分析）
        self.intent_cache: Dict[str, Dict] = {}
        
        # 系统任务关键词（这类任务需要特殊处理逻辑）
        self.system_task_patterns = [
            r"(清理|清一下|腾出|释放).*空间",
            r"(c盘|c:|系统盘).*(清理|空间|垃圾|临时文件)",
            r"(磁盘|硬盘).*(分析|检查|清理)",
            r"(系统|电脑).*(加速|优化|清理)",
            r"电脑.*(变慢|卡|空间不足)",
        ]
        
        logger.info("SmartTianJi V3.2 initialized")

    def decide_strategy(self, query: str) -> str:
        """
        决策执行策略（智能版）
        
        流程:
        1. 检查缓存
        2. LLM意图分析
        3. 多维度评分
        4. 策略选择
        5. 记录决策
        """
        # 1. 检查缓存（相同查询直接使用历史决策）
        query_norm = self._normalize_query(query)
        if query_norm in self.intent_cache:
            cached = self.intent_cache[query_norm]
            logger.info(f"Using cached decision for: {query[:30]}...")
            return cached["strategy"]
        
        # 2. 意图分析（LLM辅助 + 规则兜底）
        intent_analysis = self._analyze_intent(query)
        
        # 3. 多维度评分
        score = self._evaluate(query, intent_analysis)
        
        # 4. 记录决策历史
        record = DecisionRecord(
            query=query,
            intent=intent_analysis["intent"],
            strategy=score.strategy.value,
            complexity=score.complexity.value,
            success=False,  # 待执行后更新
            execution_time=0.0,
            timestamp=time.time()
        )
        self.decision_history.append(record)
        
        # 5. 缓存意图分析结果
        self.intent_cache[query_norm] = {
            "intent": intent_analysis["intent"],
            "strategy": score.strategy.value,
            "complexity": score.complexity.value,
        }
        
        logger.info(f"SmartTianJi decision: {score.strategy.value} "
                   f"(confidence={score.confidence:.2f}, intent={intent_analysis['intent']})"
                   f"\n  Reasoning: {score.reasoning}")
        
        return score.strategy.value

    def _analyze_intent(self, query: str) -> Dict[str, Any]:
        """
        意图分析（LLM辅助）
        
        返回:
        {
            "intent": "system_cleanup|Coding|simple_chat|...",
            "task_type": "system_management|code_editing|information_query|...",
            "required_capabilities": ["file_access", "command_execution", ...],
            "estimated_steps": 3,  # 预估需要的步骤数
            "priority": "high|medium|low",
            "analysis": "LLM的意图分析文本"
        }
        """
        # 先检查是否是系统任务（这类任务优先处理）
        if self._is_system_task(query):
            return {
                "intent": "system_cleanup",
                "task_type": "system_management",
                "required_capabilities": ["file_access", "command_execution", "disk_analysis"],
                "estimated_steps": 5,
                "priority": "high",
                "analysis": "系统管理任务：需要分析磁盘空间并清理"
            }
        
        # 使用LLM做意图分析（如果brain可用）
        if self.brain:
            try:
                analysis = self._llm_intent_analysis(query)
                if analysis:
                    return analysis
            except Exception as e:
                logger.warning(f"LLM intent analysis failed: {e}")
        
        # 兜底：规则-based分析
        return self._rule_based_intent_analysis(query)

    def _is_system_task(self, query: str) -> bool:
        """检查是否是系统管理任务"""
        query_lower = query.lower()
        return any(re.search(pattern, query_lower) for pattern in self.system_task_patterns)

    def _llm_intent_analysis(self, query: str) -> Optional[Dict[str, Any]]:
        """使用LLM进行意图分析"""
        prompt = f"""分析以下用户查询的意图，以JSON格式输出。

用户查询: {query}

请分析以下维度:
1. intent: 主要意图（如 system_cleanup, code_editing, information_query, simple_chat, file_management, web_search等）
2. task_type: 任务类型（system_management, code_editing, information_query, casual_chat, file_operation等）
3. required_capabilities: 需要的系统能力列表（如 file_access, command_execution, web_search, code_execution等）
4. estimated_steps: 预估完成任务需要的步骤数（1-10）
5. priority: 任务优先级（high, medium, low）
6. analysis: 简短的意图分析说明

只输出JSON，不要输出其他内容。"""

        try:
            response = self.brain.generate(prompt, temperature=0.3, max_tokens=512)
            
            # 解析JSON
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                analysis = json.loads(json_match.group())
                return analysis
        except Exception as e:
            logger.error(f"LLM intent analysis error: {e}")
        
        return None

    def _rule_based_intent_analysis(self, query: str) -> Dict[str, Any]:
        """基于规则的意图分析（兜底方案）"""
        query_lower = query.lower()
        
        # 简单对话
        chat_patterns = ["你好", "在吗", "谢谢", "再见", "嗨", "hello", "hi"]
        if any(p in query_lower for p in chat_patterns) and len(query) < 20:
            return {
                "intent": "simple_chat",
                "task_type": "casual_chat",
                "required_capabilities": [],
                "estimated_steps": 1,
                "priority": "low",
                "analysis": "简单对话"
            }
        
        # 文件操作
        file_patterns = ["文件", "文件夹", "目录", "读取", "查看", "打开", "编辑", "修改"]
        if any(p in query_lower for p in file_patterns):
            return {
                "intent": "file_operation",
                "task_type": "file_management",
                "required_capabilities": ["file_access"],
                "estimated_steps": 3,
                "priority": "medium",
                "analysis": "文件操作任务"
            }
        
        # 代码相关
        code_patterns = ["代码", "编程", "写", "函数", "脚本", "程序", "debug"]
        if any(p in query_lower for p in code_patterns):
            return {
                "intent": "code_editing",
                "task_type": "code_editing",
                "required_capabilities": ["file_access", "code_execution"],
                "estimated_steps": 5,
                "priority": "high",
                "analysis": "代码编辑任务"
            }
        
        # 搜索查询
        search_patterns = ["搜索", "查找", "查询", "是什么", "最新", "新闻"]
        if any(p in query_lower for p in search_patterns):
            return {
                "intent": "information_query",
                "task_type": "information_retrieval",
                "required_capabilities": ["web_search"],
                "estimated_steps": 2,
                "priority": "medium",
                "analysis": "信息检索任务"
            }
        
        # 默认：中等复杂度任务
        return {
            "intent": "general_task",
            "task_type": "general",
            "required_capabilities": ["file_access"],
            "estimated_steps": 3,
            "priority": "medium",
            "analysis": "通用任务"
        }

    def _evaluate(self, query: str, intent_analysis: Dict) -> TianJiScore:
        """多维度评分并选择策略"""
        scores = {}
        
        # 1. 任务复杂度评分
        estimated_steps = intent_analysis.get("estimated_steps", 3)
        if estimated_steps <= 1:
            complexity = TaskComplexity.SIMPLE
            scores["task_complexity"] = 0.2
        elif estimated_steps <= 3:
            complexity = TaskComplexity.MEDIUM
            scores["task_complexity"] = 0.5
        elif estimated_steps <= 7:
            complexity = TaskComplexity.COMPLEX
            scores["task_complexity"] = 0.8
        else:
            complexity = TaskComplexity.SYSTEM
            scores["task_complexity"] = 0.9
        
        # 2. 工具匹配度评分
        required_caps = intent_analysis.get("required_capabilities", [])
        if not required_caps:
            scores["tool_match"] = 1.0
        else:
            # 检查MG是否支持这些能力
            supported_caps = self._get_supported_capabilities()
            matched = sum(1 for cap in required_caps if cap in supported_caps)
            scores["tool_match"] = matched / len(required_caps) if required_caps else 1.0
        
        # 3. 历史成功率评分
        intent = intent_analysis.get("intent", "general")
        historical_success = self._get_historical_success_rate(intent)
        scores["historical_success"] = historical_success
        
        # 4. 系统资源评分
        scores["resource_availability"] = self._check_system_resources()
        
        # 5. 任务优先级评分
        priority = intent_analysis.get("priority", "medium")
        priority_scores = {"high": 1.0, "medium": 0.6, "low": 0.3}
        scores["priority"] = priority_scores.get(priority, 0.6)
        
        # 综合评分
        weighted_score = (
            scores["task_complexity"] * 0.3 +
            scores["tool_match"] * 0.25 +
            scores["historical_success"] * 0.2 +
            scores["resource_availability"] * 0.15 +
            scores["priority"] * 0.1
        )
        
        # 策略选择
        intent = intent_analysis.get("intent", "")
        
        if intent == "system_cleanup":
            # 系统清理任务 → SYSTEM_TASK策略
            strategy = Strategy.SYSTEM_TASK
            confidence = 0.95
            reasoning = "系统管理任务：需要分析磁盘空间并清理"
        
        elif complexity == TaskComplexity.SIMPLE and not required_caps:
            # 简单任务且不需要工具 → DIRECT_CHAT
            strategy = Strategy.DIRECT_CHAT
            confidence = 0.9
            reasoning = "简单问答，无需工具"
        
        elif estimated_steps >= 5 or complexity in [TaskComplexity.COMPLEX, TaskComplexity.SYSTEM]:
            # 复杂任务 → LONG_CHAIN
            strategy = Strategy.LONG_CHAIN
            confidence = min(weighted_score + 0.1, 1.0)
            reasoning = f"复杂任务（预估{estimated_steps}步）→ 长链规划器"
        
        elif required_caps:
            # 需要工具 → REACT_LOOP
            strategy = Strategy.REACT_LOOP
            confidence = weighted_score
            reasoning = f"需要工具调用：{required_caps}"
        
        else:
            # 默认 → REACT_LOOP
            strategy = Strategy.REACT_LOOP
            confidence = 0.65
            reasoning = "默认走ReAct循环"
        
        return TianJiScore(
            strategy=strategy,
            complexity=complexity,
            confidence=confidence,
            scores=scores,
            reasoning=reasoning,
            intent_analysis=intent_analysis
        )

    def _get_supported_capabilities(self) -> List[str]:
        """获取MG当前支持的能力列表"""
        return [
            "file_access",
            "command_execution",
            "web_search",
            "code_execution",
            "disk_analysis",      # 新增：磁盘分析
            "system_cleanup",     # 新增：系统清理
        ]

    def _get_historical_success_rate(self, intent: str) -> float:
        """获取某类意图的历史成功率"""
        relevant_records = [r for r in self.decision_history if r.intent == intent]
        if not relevant_records:
            return 0.5  # 没有历史记录，默认0.5
        
        success_count = sum(1 for r in relevant_records if r.success)
        return success_count / len(relevant_records)

    def _check_system_resources(self) -> float:
        """检查系统资源可用性（CPU/内存/磁盘）"""
        # 简化版：返回固定值
        # 实际应该检查：CPU使用率、内存占用、磁盘空间
        return 0.8

    def _normalize_query(self, query: str) -> str:
        """标准化查询（用于缓存）"""
        # 去除多余空格、转小写
        return " ".join(query.lower().split())

    def update_decision_result(self, query: str, success: bool, execution_time: float):
        """更新决策结果（用于学习）"""
        if self.decision_history:
            last_record = self.decision_history[-1]
            if last_record.query == query:
                last_record.success = success
                last_record.execution_time = execution_time

    def get_status(self) -> dict:
        """获取天机OS状态"""
        return {
            "enabled": True,
            "version": "SmartTianJi V3.2",
            "decisions_made": len(self.decision_history),
            "cache_size": len(self.intent_cache),
            "last_strategy": self.decision_history[-1].strategy if self.decision_history else None,
        }
