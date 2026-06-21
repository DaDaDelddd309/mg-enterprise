"""
MG 因果DAG执行引擎 V3.0
以结果为驱动的因果循环: 每步的输出是下一步的输入
失败回滚换路径, 像人一样绕路解决问题, 不轻易说做不到

核心概念:
- CausalNode: 因果节点, 每个节点有输入/输出/工具候选
- CausalEdge: 因果边, source.output_key → target.input_key
- Checkpoint: 执行快照, 用于回滚
- VerifyGate: 每步质检, 不通过则回滚
- DeviationDetector: 偏离检测, 确保每步都朝目标前进
- ParallelExecutor: 并行执行无依赖的节点分支
"""
import os
import re
import ast
import json
import time
import logging
import copy
import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional, Dict, List, Any, Generator, Tuple, Callable, Set
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger("mg.causal_dag")


class NodeState(Enum):
    """节点状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    SKIPPED = "skipped"


class NodeType(Enum):
    """节点类型"""
    CLARIFY = "clarify"       # 需求澄清
    PLAN = "plan"             # 规划
    KNOWLEDGE = "knowledge"   # 知识检索 (文件/网络)
    REASONING = "reasoning"   # 推理
    ACTION = "action"         # 动作执行 (代码/命令)
    VERIFY = "verify"         # 验证
    MERGE = "merge"           # 合并


@dataclass
class CausalNode:
    """因果节点"""
    id: str
    name: str
    node_type: NodeType
    description: str
    # 输入输出 (结构化)
    input_data: Dict[str, Any] = field(default_factory=dict)
    output_data: Dict[str, Any] = field(default_factory=dict)
    # 工具候选 (有序, 失败后换下一个) — 不是建议, 是约束
    tool_candidates: List[str] = field(default_factory=list)
    # 状态
    state: NodeState = NodeState.PENDING
    attempt: int = 0
    max_attempts: int = 3
    # 元信息
    duration_ms: float = 0.0
    error_message: str = ""
    # 输出key模板 — 定义此节点产出的结构化输出
    output_schema: Dict[str, str] = field(default_factory=dict)
    # 是否可以并行执行 (与同层其他无依赖节点)
    parallel: bool = True


@dataclass
class CausalEdge:
    """因果边: source.output_key → target.input_key"""
    source_id: str
    target_id: str
    output_key: str  # source 的哪个输出
    input_key: str   # target 的哪个输入


@dataclass
class Checkpoint:
    """执行快照"""
    step: int
    node_states: Dict[str, NodeState]
    node_outputs: Dict[str, Dict]
    timestamp: float = field(default_factory=time.time)


class VerifyGate:
    """
    验证门 — 每步质检, 不通过则回滚

    多维度验证:
    1. 输出非空
    2. 输出长度合理性
    3. 与上游输入的相关性
    4. 失败恢复词检测
    5. 格式验证 (如代码是否有语法错误)
    """

    def __init__(self, config):
        self.config = config
        self.min_output_length = 5
        self.max_output_length = 50000
        self.max_code_error_ratio = 0.5  # 代码错误比例超限则不通过

    def verify(self, node: 'CausalNode', output: Dict[str, Any]) -> Tuple[bool, str]:
        """
        验证节点输出

        Returns:
            (passed, reason)
        """
        content = output.get("content", "")

        # 1. 输出非空检查
        if not content or not content.strip():
            return False, "输出为空"

        # 2. 输出长度合理性 — think/clarify节点放宽限制
        min_length = 2 if node.node_type in (NodeType.REASONING, NodeType.CLARIFY) else self.min_output_length
        if len(content) < min_length:
            return False, f"输出过短 ({len(content)}字, 最低{min_length}字)"

        # 3. 失败词检测 (带恢复词豁免)
        failure_indicators = [
            "无法", "做不到", "不可能", "失败", "错误",
            "can't", "failed", "error", "impossible", "unable"
        ]
        recovery_words = [
            "但是", "不过", "已经", "现在可以", "已修复", "已解决",
            "however", "but", "now", "fixed", "resolved"
        ]
        has_recovery = any(w in content for w in recovery_words)

        if not has_recovery and len(content) < 200:
            for word in failure_indicators:
                if word in content:
                    return False, f"输出包含失败词且无恢复信号: '{word}'"

        # 4. 相关性检查 — 输出是否与节点描述/输入相关
        relevance_score = self._check_relevance(node, content)
        if relevance_score < 0.2:
            return False, f"输出与任务不相关 (相关性={relevance_score:.2f})"

        # 5. 代码格式验证 (如果是 ACTION 类型节点)
        if node.node_type == NodeType.ACTION and any(w in node.description.lower() for w in ["code", "代码", "python", "脚本"]):
            code_error = self._check_code_output(content)
            if code_error:
                return False, f"代码输出有误: {code_error}"

        return True, "验证通过"

    def _check_relevance(self, node: 'CausalNode', content: str) -> float:
        """检查输出与节点任务的相关性 (规则化)"""
        score = 0.5  # 基准分

        # 描述中的关键词出现在输出中 → 相关
        desc_words = set(re.findall(r'\w+', node.description.lower()))
        content_words = set(re.findall(r'\w+', content.lower()[:500]))
        overlap = desc_words & content_words
        if desc_words and overlap:
            score += min(len(overlap) / len(desc_words), 0.3)

        # 输入数据的关键信息出现在输出中 → 相关
        for key, value in node.input_data.items():
            if isinstance(value, str) and len(value) > 5:
                # 输入值的关键部分出现在输出中
                value_words = set(re.findall(r'\w+', value.lower()[:200]))
                if value_words & content_words:
                    score += 0.1
                    break

        return min(score, 1.0)

    @staticmethod
    def _check_code_output(content: str) -> Optional[str]:
        """检查代码输出是否有语法错误"""
        # 提取代码块
        code_blocks = re.findall(r'```(?:python)?\s*\n(.*?)```', content, re.DOTALL)
        for code in code_blocks:
            try:
                ast.parse(code)
            except SyntaxError as e:
                return f"语法错误: {e.msg} (line {e.lineno})"
        return None


class DeviationDetector:
    """
    偏离检测器
    每轮检查: 当前轨迹 vs 原始目标的距离
    """

    def __init__(self, config):
        self.config = config
        self.threshold = config.get("causal_dag", "deviation_threshold", default=0.6)
        self._original_goal = ""
        self._trajectory: List[str] = []

    def set_goal(self, goal: str):
        """设置原始目标"""
        self._original_goal = goal
        self._trajectory = []

    def check_deviation(self, current_output: str, node_description: str) -> Tuple[bool, float]:
        """
        检查当前步骤是否偏离目标

        Returns:
            (is_deviated, deviation_score)  score越低越偏离
        """
        self._trajectory.append(node_description)

        # 规则化检查 (不依赖LLM)
        score = 1.0

        # 检查1: 输出是否为空或错误
        if not current_output or current_output.startswith("错误") or current_output.startswith("失败"):
            score -= 0.3

        # 检查2: 是否包含"无法"/"做不到"/"不可能"等消极词
        negative_words = ["无法", "做不到", "不可能", "不行", "无法完成", "can't", "impossible", "unable"]
        for word in negative_words:
            if word in current_output:
                score -= 0.4  # 更强的惩罚
                break

        # 检查3: 输出长度是否异常短 (可能是敷衍回答)
        if len(current_output) < 20:
            score -= 0.2

        # 检查4: 是否重复了之前的步骤 (循环检测)
        if len(self._trajectory) > 2:
            recent = self._trajectory[-3:]
            if len(set(recent)) < len(recent):
                score -= 0.3  # 重复步骤 = 偏离

        is_deviated = score < self.threshold
        if is_deviated:
            logger.warning(f"Deviation detected! score={score:.2f}, threshold={self.threshold}")

        return is_deviated, score


class ClarifyLoop:
    """
    需求澄清循环
    在开始执行前, 先问清楚需求
    """

    def __init__(self, config, brain=None):
        self.config = config
        self.brain = brain
        self.max_rounds = config.get("causal_dag", "clarify_max_rounds", default=3)
        self.confidence_threshold = config.get("causal_dag", "clarify_confidence_threshold", default=0.8)

    def analyze(self, query: str) -> Dict[str, Any]:
        """
        分析用户意图, 提取关键信息

        Returns:
            {"intent": str, "entities": list, "constraints": list,
             "success_criteria": list, "confidence": float, "need_clarification": bool}
        """
        result = {
            "intent": "",
            "entities": [],
            "constraints": [],
            "success_criteria": [],
            "confidence": 0.5,
            "need_clarification": False,
            "clarification_questions": [],
        }

        # 规则化意图提取 (不依赖LLM)
        # 1. 提取实体 (文件路径、URL、数字等)
        # 文件路径 (Windows + Unix)
        paths = re.findall(r'(?:[\w]:\\|\/[\w]+)[\w\/\\.-]+', query)
        result["entities"].extend([{"type": "path", "value": p} for p in paths])

        # URL
        urls = re.findall(r'https?://[\w./-]+', query)
        result["entities"].extend([{"type": "url", "value": u} for u in urls])

        # 数字
        numbers = re.findall(r'\b\d+(?:\.\d+)?\b', query)
        result["entities"].extend([{"type": "number", "value": n} for n in numbers])

        # 2. 提取约束
        constraint_words = ["必须", "不能", "不要", "只能", "不超过", "至少", "确保", "must", "should", "don't"]
        for word in constraint_words:
            if word in query:
                # 提取约束所在句子
                sentences = re.split(r'[。.!?！？]', query)
                for sent in sentences:
                    if word in sent:
                        result["constraints"].append(sent.strip())
                break

        # 3. 提取成功标准
        criteria_words = ["成功标准", "完成条件", "验收", "目标", "success criteria"]
        for word in criteria_words:
            if word in query:
                result["success_criteria"].append(f"用户明确提到了: {word}")

        # 4. 意图分类 (注意: "修改" 要在 "配置" 前面, 避免误匹配)
        intent_patterns = [
            (r"(修改|编辑|更新|改)", "modify"),
            (r"(创建|新建|写|生成)", "create"),
            (r"(查询|搜索|找|查看)", "query"),
            (r"(分析|理解|解释|为什么)", "analyze"),
            (r"(运行|执行|跑)", "execute"),
            (r"(下载|安装)", "download_install"),
            (r"(配置|设置)", "configure"),
        ]
        for pattern, intent in intent_patterns:
            if re.search(pattern, query):
                result["intent"] = intent
                break

        if not result["intent"]:
            result["intent"] = "general"

        # 5. 信心度评估
        confidence = 0.5
        if result["entities"]:
            confidence += 0.1
        if result["constraints"]:
            confidence += 0.15
        if result["success_criteria"]:
            confidence += 0.15
        if len(query) > 20:
            confidence += 0.1

        result["confidence"] = min(confidence, 1.0)
        result["need_clarification"] = result["confidence"] < self.confidence_threshold

        # 6. 如果需要澄清, 生成问题
        if result["need_clarification"] and self.brain:
            result["clarification_questions"] = self._generate_clarification_questions(query, result)

        return result

    def _generate_clarification_questions(self, query: str, analysis: Dict) -> List[str]:
        """生成澄清问题"""
        questions = []

        if not analysis["entities"]:
            questions.append("请问具体涉及哪些文件或路径?")

        if analysis["intent"] == "general":
            questions.append("你希望我具体做什么? (搜索/创建/修改/运行?)")

        if not analysis["constraints"]:
            questions.append("有什么特殊要求或限制吗?")

        return questions[:2]  # 最多2个问题


class CausalDAGEngine:
    """
    因果DAG执行引擎 V3.0

    核心流程:
    1. ClarifyLoop 澄清需求
    2. 构建因果DAG (从目标反推)
    3. 拓扑排序 → 并行执行无依赖节点
    4. 每步: Checkpoint → Execute(直接工具调用) → VerifyGate → Advance/Rollback
    5. DeviationDetector 检测偏离
    6. 失败: 换工具重试 / 回滚到checkpoint / 换路径
    """

    def __init__(self, config, brain, core):
        self.config = config
        self.brain = brain
        self.core = core

        self.max_attempts = config.get("causal_dag", "max_attempts", default=3)

        # 子系统
        self.deviation_detector = DeviationDetector(config)
        self.clarify_loop = ClarifyLoop(config, brain)
        self.verify_gate = VerifyGate(config)

        # DAG 结构
        self._nodes: Dict[str, CausalNode] = {}
        self._edges: List[CausalEdge] = []

        # 执行状态
        self._checkpoints: List[Checkpoint] = []
        self._execution_log: List[Dict] = []

        # 并行执行器
        self._parallel_executor = ThreadPoolExecutor(max_workers=3)

    def execute(self, query: str) -> Dict[str, Any]:
        """
        执行因果DAG

        Args:
            query: 用户查询

        Returns:
            {"answer": str, "success": bool, "steps": list, ...}
        """
        start_time = time.time()

        # 1. 需求澄清
        analysis = self.clarify_loop.analyze(query)
        logger.info(f"Clarify result: intent={analysis['intent']}, confidence={analysis['confidence']:.2f}")

        if analysis["need_clarification"] and analysis["clarification_questions"]:
            questions_str = "\n".join(f"  - {q}" for q in analysis["clarification_questions"])
            return {
                "answer": f"在开始之前, 我需要确认几个问题:\n{questions_str}\n\n请补充以上信息, 我将立即开始执行。",
                "success": True,
                "need_clarification": True,
                "clarification_questions": analysis["clarification_questions"],
                "analysis": analysis,
                "time": time.time() - start_time,
            }

        # 2. 构建DAG
        dag = self._build_dag(query, analysis)
        if not dag:
            # DAG构建失败, 退化为ReAct
            logger.warning("DAG build failed, falling back to ReAct")
            if self.core.agent:
                return self.core.agent.run(query)
            return {"answer": "无法处理此请求", "success": False}

        # 3. 设置偏离检测目标
        self.deviation_detector.set_goal(query)

        # 4. 按拓扑序+并行执行
        result = self._execute_dag(dag, query)

        result["time"] = time.time() - start_time
        return result

    def execute_streaming(self, query: str) -> Generator[Dict[str, Any], None, None]:
        """流式执行因果DAG"""
        start_time = time.time()

        # 1. 需求澄清
        analysis = self.clarify_loop.analyze(query)
        yield {"type": "clarify", "intent": analysis["intent"], "confidence": analysis["confidence"]}

        if analysis["need_clarification"] and analysis["clarification_questions"]:
            yield {
                "type": "clarification_needed",
                "questions": analysis["clarification_questions"],
            }
            return

        # 2. 构建DAG
        dag = self._build_dag(query, analysis)
        if not dag:
            yield {"type": "fallback", "strategy": "react_loop"}
            return

        yield {"type": "dag_built", "nodes": len(dag["nodes"])}

        # 3. 执行
        self.deviation_detector.set_goal(query)

        # 按拓扑层级执行
        layers = self._topological_layers(dag)
        for layer_idx, layer in enumerate(layers):
            yield {"type": "layer_start", "layer": layer_idx, "nodes": [n.name for n in layer]}

            if len(layer) > 1:
                # 并行执行此层
                for event in self._execute_layer_parallel(dag, layer):
                    yield event
            else:
                # 单节点顺序执行
                node = layer[0]
                for event in self._execute_node_streaming(dag, node):
                    yield event

        # 4. 汇总结果
        final_output = self._collect_final_output(dag)
        yield {"type": "answer", "content": final_output}

    def _build_dag(self, query: str, analysis: Dict) -> Optional[Dict]:
        """
        构建因果DAG

        策略: 根据意图分析, 模板化构建DAG
        不依赖LLM做规划, 用规则引擎 + 模板
        """
        intent = analysis["intent"]
        nodes: List[CausalNode] = []
        edges: List[CausalEdge] = []

        # 基于意图选择DAG模板
        if intent in ("create", "modify"):
            nodes, edges = self._template_create_modify(query, analysis)
        elif intent in ("query", "search"):
            nodes, edges = self._template_query_search(query, analysis)
        elif intent in ("execute", "download_install"):
            nodes, edges = self._template_execute(query, analysis)
        elif intent == "analyze":
            nodes, edges = self._template_analyze(query, analysis)
        elif intent == "configure":
            nodes, edges = self._template_configure(query, analysis)
        else:
            nodes, edges = self._template_general(query, analysis)

        if not nodes:
            return None

        # 构建DAG结构
        node_map = {n.id: n for n in nodes}

        return {
            "nodes": nodes,
            "edges": edges,
            "node_map": node_map,
        }

    def _template_create_modify(self, query: str, analysis: Dict) -> Tuple[List[CausalNode], List[CausalEdge]]:
        """创建/修改模板: 澄清 → 读取(如果修改) → 规划 → 编写 → 验证"""
        nodes = [
            CausalNode(id="n1", name="需求分析", node_type=NodeType.CLARIFY,
                       description="分析创建/修改需求",
                       tool_candidates=["think"],
                       output_schema={"requirements": "str", "target_path": "str"},
                       parallel=False),
            CausalNode(id="n2", name="知识检索", node_type=NodeType.KNOWLEDGE,
                       description="搜索相关文件和资源",
                       tool_candidates=["search_files", "list_directory", "read_file"],
                       output_schema={"found_resources": "str", "context": "str"},
                       parallel=True),
            CausalNode(id="n3", name="方案规划", node_type=NodeType.REASONING,
                       description="规划创建/修改方案",
                       tool_candidates=["think"],
                       output_schema={"plan": "str", "implementation_guide": "str"},
                       parallel=False),
            CausalNode(id="n4", name="内容编写", node_type=NodeType.ACTION,
                       description="编写/修改代码或文件",
                       tool_candidates=["write_file", "code_execute"],
                       output_schema={"output_path": "str", "content_written": "str"},
                       parallel=False),
            CausalNode(id="n5", name="结果验证", node_type=NodeType.VERIFY,
                       description="验证编写结果",
                       tool_candidates=["read_file", "run_command"],
                       output_schema={"verify_result": "str", "is_valid": "bool"},
                       parallel=False),
        ]
        edges = [
            CausalEdge("n1", "n2", "requirements", "search_query"),
            CausalEdge("n2", "n3", "found_resources", "context"),
            CausalEdge("n3", "n4", "plan", "implementation_guide"),
            CausalEdge("n4", "n5", "output_path", "verify_target"),
        ]
        return nodes, edges

    def _template_query_search(self, query: str, analysis: Dict) -> Tuple[List[CausalNode], List[CausalEdge]]:
        """查询/搜索模板: 理解 → 多源并行检索 → 合并 → 回答"""
        nodes = [
            CausalNode(id="n1", name="查询理解", node_type=NodeType.CLARIFY,
                       description="理解查询意图",
                       tool_candidates=["think"],
                       output_schema={"search_keywords": "str"},
                       parallel=False),
            CausalNode(id="n2", name="本地检索", node_type=NodeType.KNOWLEDGE,
                       description="搜索本地文件系统",
                       tool_candidates=["search_files", "read_file", "list_directory"],
                       output_schema={"local_results": "str"},
                       parallel=True),
            CausalNode(id="n3", name="网络检索", node_type=NodeType.KNOWLEDGE,
                       description="搜索互联网",
                       tool_candidates=["web_search", "web_fetch"],
                       output_schema={"web_results": "str"},
                       parallel=True),
            CausalNode(id="n4", name="结果合并", node_type=NodeType.MERGE,
                       description="合并多源结果",
                       tool_candidates=["think"],
                       output_schema={"merged_results": "str", "answer": "str"},
                       parallel=False),
        ]
        edges = [
            CausalEdge("n1", "n2", "search_keywords", "query"),
            CausalEdge("n1", "n3", "search_keywords", "query"),
            CausalEdge("n2", "n4", "local_results", "source_a"),
            CausalEdge("n3", "n4", "web_results", "source_b"),
        ]
        return nodes, edges

    def _template_execute(self, query: str, analysis: Dict) -> Tuple[List[CausalNode], List[CausalEdge]]:
        """执行/安装模板: 确认环境 → 准备 → 执行 → 验证"""
        nodes = [
            CausalNode(id="n1", name="环境确认", node_type=NodeType.KNOWLEDGE,
                       description="检查当前环境和依赖",
                       tool_candidates=["run_command", "list_directory"],
                       output_schema={"environment_info": "str"},
                       parallel=False),
            CausalNode(id="n2", name="执行准备", node_type=NodeType.ACTION,
                       description="准备执行环境",
                       tool_candidates=["run_command", "write_file", "code_execute"],
                       output_schema={"prepared": "str"},
                       parallel=False),
            CausalNode(id="n3", name="执行操作", node_type=NodeType.ACTION,
                       description="执行目标操作",
                       tool_candidates=["run_command", "code_execute"],
                       output_schema={"execution_result": "str"},
                       parallel=False),
            CausalNode(id="n4", name="结果验证", node_type=NodeType.VERIFY,
                       description="验证执行结果",
                       tool_candidates=["run_command", "read_file"],
                       output_schema={"verify_result": "str"},
                       parallel=False),
        ]
        edges = [
            CausalEdge("n1", "n2", "environment_info", "context"),
            CausalEdge("n2", "n3", "prepared", "execution_context"),
            CausalEdge("n3", "n4", "execution_result", "verify_input"),
        ]
        return nodes, edges

    def _template_analyze(self, query: str, analysis: Dict) -> Tuple[List[CausalNode], List[CausalEdge]]:
        """分析模板: 收集信息(本地+网络并行) → 深度推理 → 总结"""
        nodes = [
            CausalNode(id="n1", name="信息收集", node_type=NodeType.KNOWLEDGE,
                       description="收集分析所需信息",
                       tool_candidates=["read_file", "search_files", "web_search", "list_directory"],
                       output_schema={"collected_info": "str"},
                       parallel=True),
            CausalNode(id="n2", name="深度推理", node_type=NodeType.REASONING,
                       description="对收集的信息进行深度分析",
                       tool_candidates=["think"],
                       output_schema={"analysis_result": "str"},
                       parallel=False),
            CausalNode(id="n3", name="总结输出", node_type=NodeType.REASONING,
                       description="总结分析结论",
                       tool_candidates=["think"],
                       output_schema={"summary": "str"},
                       parallel=False),
        ]
        edges = [
            CausalEdge("n1", "n2", "collected_info", "analysis_input"),
            CausalEdge("n2", "n3", "analysis_result", "summary_input"),
        ]
        return nodes, edges

    def _template_configure(self, query: str, analysis: Dict) -> Tuple[List[CausalNode], List[CausalEdge]]:
        """配置模板: 检查现状 → 修改配置 → 验证"""
        nodes = [
            CausalNode(id="n1", name="现状检查", node_type=NodeType.KNOWLEDGE,
                       description="检查当前配置状态",
                       tool_candidates=["read_file", "run_command", "list_directory"],
                       output_schema={"current_config": "str"},
                       parallel=False),
            CausalNode(id="n2", name="修改配置", node_type=NodeType.ACTION,
                       description="执行配置修改",
                       tool_candidates=["write_file", "run_command"],
                       output_schema={"config_applied": "str"},
                       parallel=False),
            CausalNode(id="n3", name="配置验证", node_type=NodeType.VERIFY,
                       description="验证配置是否生效",
                       tool_candidates=["read_file", "run_command"],
                       output_schema={"verify_result": "str"},
                       parallel=False),
        ]
        edges = [
            CausalEdge("n1", "n2", "current_config", "context"),
            CausalEdge("n2", "n3", "config_applied", "verify_input"),
        ]
        return nodes, edges

    def _template_general(self, query: str, analysis: Dict) -> Tuple[List[CausalNode], List[CausalEdge]]:
        """通用模板: 理解 → 执行 → 验证"""
        nodes = [
            CausalNode(id="n1", name="任务理解", node_type=NodeType.CLARIFY,
                       description="理解任务需求",
                       tool_candidates=["think"],
                       output_schema={"understanding": "str"},
                       parallel=False),
            CausalNode(id="n2", name="任务执行", node_type=NodeType.ACTION,
                       description="执行任务",
                       tool_candidates=["run_command", "read_file", "write_file",
                                        "search_files", "web_search", "list_directory",
                                        "code_execute"],
                       output_schema={"execution_result": "str"},
                       parallel=True),
            CausalNode(id="n3", name="结果验证", node_type=NodeType.VERIFY,
                       description="验证执行结果",
                       tool_candidates=["read_file", "run_command", "think"],
                       output_schema={"verify_result": "str"},
                       parallel=False),
        ]
        edges = [
            CausalEdge("n1", "n2", "understanding", "task_context"),
            CausalEdge("n2", "n3", "execution_result", "verify_input"),
        ]
        return nodes, edges

    # ============================================================
    # 拓扑排序 + 并行执行
    # ============================================================

    def _topological_layers(self, dag: Dict) -> List[List[CausalNode]]:
        """
        拓扑排序为层级结构, 同一层的节点可以并行执行

        算法: Kahn's algorithm 变体, 按层级分组
        """
        nodes = dag["nodes"]
        node_map = dag["node_map"]
        edges = dag["edges"]

        # 计算入度
        in_degree: Dict[str, int] = {n.id: 0 for n in nodes}
        # 记录每个节点的依赖
        dependents: Dict[str, List[str]] = {n.id: [] for n in nodes}  # source → [targets]

        for edge in edges:
            in_degree[edge.target_id] = in_degree.get(edge.target_id, 0) + 1
            dependents[edge.source_id].append(edge.target_id)

        layers = []
        remaining = set(n.id for n in nodes)

        while remaining:
            # 当前层: 所有入度为0的节点
            current_layer = [nid for nid in remaining if in_degree[nid] == 0]
            if not current_layer:
                # 有环! 强制选择入度最小的
                min_deg = min(in_degree[nid] for nid in remaining)
                current_layer = [nid for nid in remaining if in_degree[nid] == min_deg]
                logger.warning(f"Cycle detected in DAG, forcing nodes: {current_layer}")

            layer_nodes = [node_map[nid] for nid in current_layer]
            layers.append(layer_nodes)

            # 移除当前层, 更新入度
            for nid in current_layer:
                remaining.discard(nid)
                for dep in dependents[nid]:
                    if dep in in_degree:
                        in_degree[dep] -= 1

        return layers

    def _execute_layer_parallel(self, dag: Dict, layer: List[CausalNode]) -> Generator[Dict[str, Any], None, None]:
        """并行执行一层节点"""
        if len(layer) <= 1:
            for node in layer:
                for event in self._execute_node_streaming(dag, node):
                    yield event
            return

        # 使用线程池并行执行
        futures = {}
        for node in layer:
            # 传播输入
            self._propagate_inputs(node, dag)
            # 保存检查点
            self._save_checkpoint(dag)
            # 提交到线程池
            future = self._parallel_executor.submit(self._execute_node_sync, node)
            futures[future] = node

        yield {"type": "parallel_start", "nodes": [n.name for n in layer]}

        # 收集结果
        for future in as_completed(futures):
            node = futures[future]
            try:
                result = future.result()
                node.output_data = result
                if result.get("success", True):
                    node.state = NodeState.COMPLETED
                    yield {"type": "node_output", "node": node.name,
                           "output": result.get("content", "")[:200]}
                else:
                    node.state = NodeState.FAILED
                    node.error_message = result.get("content", "")
                    yield {"type": "node_failed", "node": node.name,
                           "error": node.error_message[:100]}
            except Exception as e:
                node.state = NodeState.FAILED
                node.error_message = str(e)
                yield {"type": "node_failed", "node": node.name, "error": str(e)[:100]}

    def _execute_node_sync(self, node: CausalNode) -> Dict[str, Any]:
        """同步执行节点 (用于并行线程)"""
        for attempt in range(node.max_attempts):
            node.attempt = attempt + 1
            output = self._execute_node(node)

            # VerifyGate
            passed, reason = self.verify_gate.verify(node, output)
            if passed:
                node.state = NodeState.COMPLETED
                return output
            else:
                logger.warning(f"VerifyGate failed for [{node.name}]: {reason} (attempt {attempt+1})")
                node.state = NodeState.FAILED
                node.error_message = reason

        # 所有重试失败, 退化为LLM推理兜底
        fallback_output = self._fallback_reasoning(node)
        return fallback_output

    def _execute_node_streaming(self, dag: Dict, node: CausalNode) -> Generator[Dict[str, Any], None, None]:
        """流式执行单个节点 (带重试+验证)"""
        # 传播输入
        self._propagate_inputs(node, dag)
        # 保存检查点
        self._save_checkpoint(dag)

        yield {"type": "node_start", "node": node.name, "node_type": node.node_type.value}

        for attempt in range(node.max_attempts):
            node.attempt = attempt + 1
            yield {"type": "node_execute", "node": node.name, "attempt": attempt + 1}

            output = self._execute_node(node)

            # VerifyGate
            passed, reason = self.verify_gate.verify(node, output)
            if passed:
                node.output_data = output
                node.state = NodeState.COMPLETED
                yield {"type": "node_output", "node": node.name,
                       "output": output.get("content", "")[:200]}
                break
            else:
                node.state = NodeState.FAILED
                node.error_message = reason
                yield {"type": "node_verify_failed", "node": node.name,
                       "reason": reason, "attempt": attempt + 1}

                if attempt < node.max_attempts - 1:
                    yield {"type": "node_retry", "node": node.name, "attempt": attempt + 1}

        if node.state != NodeState.COMPLETED:
            # 兜底: LLM推理
            fallback = self._fallback_reasoning(node)
            node.output_data = fallback
            if not self._is_failure_response(fallback.get("content", "")):
                node.state = NodeState.COMPLETED
                yield {"type": "node_output", "node": node.name,
                       "output": fallback.get("content", "")[:200]}
            else:
                yield {"type": "node_failed", "node": node.name, "error": node.error_message}

    # ============================================================
    # 节点执行核心 — 直接工具调用, 不是完整ReAct循环
    # ============================================================

    def _execute_node(self, node: CausalNode) -> Dict[str, Any]:
        """
        执行单个节点 — 真正使用 tool_candidates

        策略: 按优先级依次尝试每个候选工具, 直接调用 tool.function()
        不启动完整ReAct循环, 而是精确调用指定工具
        """
        node_start = time.time()
        node.state = NodeState.RUNNING

        if not self.core.agent:
            node.state = NodeState.FAILED
            node.error_message = "Agent not initialized"
            return {"success": False, "error": node.error_message}

        # 为当前节点构建输入提示
        context = self._build_node_context(node)

        # 按优先级尝试每个候选工具
        for tool_name in node.tool_candidates:
            tool = self.core.agent.tools.get(tool_name)
            if not tool:
                logger.debug(f"Tool [{tool_name}] not available, skipping")
                continue

            # 构建工具参数
            tool_args = self._infer_tool_args(tool_name, tool, node, context)

            try:
                logger.info(f"Node [{node.name}] calling tool [{tool_name}]")
                observation = tool.function(**tool_args)
                observation_str = str(observation)

                # 如果工具返回了有效结果, 构建结构化输出
                if observation_str and not self._is_tool_error(observation_str):
                    node.duration_ms = (time.time() - node_start) * 1000

                    # 映射到 output_schema
                    output = self._map_output_to_schema(node, tool_name, observation_str, context)
                    output["success"] = True
                    output["tool_used"] = tool_name
                    output["content"] = observation_str
                    return output
                else:
                    logger.info(f"Tool [{tool_name}] returned error for [{node.name}], trying next...")
            except TypeError as e:
                logger.warning(f"Tool [{tool_name}] argument error: {e}")
            except Exception as e:
                logger.warning(f"Tool [{tool_name}] execution error: {e}")

        # 所有工具都失败, 尝试LLM推理 (最后一个候选是 think)
        if "think" not in node.tool_candidates:
            think_result = self._think_fallback(node, context)
            if think_result:
                node.duration_ms = (time.time() - node_start) * 1000
                output = self._map_output_to_schema(node, "think", think_result, context)
                output["success"] = True
                output["tool_used"] = "think"
                output["content"] = think_result
                return output

        # 彻底失败
        node.duration_ms = (time.time() - node_start) * 1000
        node.state = NodeState.FAILED
        node.error_message = "所有工具候选执行失败"
        return {"success": False, "content": node.error_message}

    def _infer_tool_args(self, tool_name: str, tool, node: CausalNode, context: str) -> Dict[str, Any]:
        """
        根据节点上下文推断工具参数

        策略: 从 node.input_data 和 context 中提取匹配工具参数的值
        """
        # 工具参数定义
        param_defs = tool.parameters if isinstance(tool.parameters, dict) else {}
        args = {}

        # 预定义的参数映射规则
        param_mapping = {
            "read_file": {"path": ["target_path", "path", "verify_target"]},
            "write_file": {"path": ["target_path", "output_path", "path"],
                          "content": ["implementation_guide", "plan", "content"]},
            "search_files": {"pattern": ["search_query", "query", "search_keywords"],
                            "directory": ["directory", "path"]},
            "list_directory": {"path": ["path", "directory"]},
            "run_command": {"command": ["command", "cmd"]},
            "web_search": {"query": ["search_query", "query", "search_keywords"]},
            "web_fetch": {"url": ["url"]},
            "browser_navigate": {"url": ["url"],
                                "extract_links": ["extract_links"]},
            "browser_click": {"link_text": ["link_text", "url"]},
            "browser_search": {"query": ["search_query", "query", "search_keywords"]},
            "browser_download": {"url": ["url"], "save_path": ["save_path", "output_path", "path"]},
            "code_execute": {"code": ["code", "implementation_guide"]},
            "think": {"thought": ["context", "task_context"]},
        }

        mapping = param_mapping.get(tool_name, {})

        for param_name, input_keys in mapping.items():
            # 从节点输入数据中查找
            for key in input_keys:
                if key in node.input_data:
                    value = node.input_data[key]
                    if isinstance(value, str) and value.strip():
                        args[param_name] = value
                        break

            # 如果没找到, 从上下文推断
            if param_name not in args:
                args[param_name] = self._infer_from_context(param_name, node, context)

        # 填充默认值
        for param_name, param_def in param_defs.items():
            if param_name not in args:
                default = param_def.get("default") if isinstance(param_def, dict) else None
                if default is not None:
                    args[param_name] = default

        return args

    def _infer_from_context(self, param_name: str, node: CausalNode, context: str) -> str:
        """从上下文推断参数值"""
        if param_name == "path":
            # 从输入数据或描述中提取路径
            for key, value in node.input_data.items():
                if isinstance(value, str) and (":" in value or "/" in value or "\\" in value):
                    return value
            # 从描述中提取
            paths = re.findall(r'(?:[\w]:\\|\/[\w]+)[\w\/\\.-]+', node.description)
            if paths:
                return paths[0]

        elif param_name in ("query", "search_query", "search_keywords"):
            return context[:200] if context else node.description

        elif param_name == "command":
            return context[:200] if context else ""

        elif param_name == "thought":
            return f"分析步骤: {node.description}\n上下文: {context[:300]}"

        elif param_name == "content":
            return context[:1000] if context else ""

        return context[:200] if context else node.description

    def _is_tool_error(self, result: str) -> bool:
        """检查工具返回是否为错误"""
        error_prefixes = ["安全限制:", "权限不足", "文件不存在", "目录不存在",
                         "搜索失败", "读取失败", "写入失败", "执行失败",
                         "沙箱执行失败", "代码执行超时", "命令执行超时",
                         "无法连接", "访问超时", "HTTP错误", "下载失败",
                         "获取网页失败", "浏览失败", "需要 requests"]
        for prefix in error_prefixes:
            if result.startswith(prefix):
                return True
        return False

    def _map_output_to_schema(self, node: CausalNode, tool_name: str, observation: str, context: str) -> Dict[str, Any]:
        """
        将工具输出映射到节点的 output_schema

        这样 CausalEdge 的 output_key→input_key 才能真正工作
        """
        output = {}

        if node.output_schema:
            # 有预定义schema: 根据schema映射
            for key in node.output_schema:
                if key in node.input_data:
                    # 从输入传播
                    output[key] = node.input_data[key]
                else:
                    # 默认: 工具输出就是该key的值
                    output[key] = observation[:500] if observation else ""
        else:
            # 无schema: 通用映射
            # 把工具输出存为 "content", 把第一个输入key作为传播值
            output["content"] = observation[:500] if observation else ""
            if node.input_data:
                first_key = list(node.input_data.keys())[0]
                output[first_key] = observation[:500] if observation else ""

        return output

    def _think_fallback(self, node: CausalNode, context: str) -> Optional[str]:
        """LLM推理兜底"""
        if not self.brain:
            return None

        try:
            prompt = (
                f"任务: {node.description}\n"
                f"上下文: {context[:500]}\n"
                f"输入数据: {json.dumps(node.input_data, ensure_ascii=False)[:300]}\n"
                f"请基于以上信息完成此任务。"
            )
            result = self.brain.generate(prompt, temperature=0.5, max_tokens=512)
            if result and len(result) > 20:
                return result
        except Exception as e:
            logger.error(f"Think fallback failed: {e}")

        return None

    def _fallback_reasoning(self, node: CausalNode) -> Dict[str, Any]:
        """所有工具失败后的最终兜底"""
        context = self._build_node_context(node)
        think_result = self._think_fallback(node, context)

        if think_result:
            return {"success": True, "content": think_result, "tool_used": "think_fallback"}

        return {"success": False, "content": f"步骤 [{node.name}] 执行失败, 所有工具和推理均不可用"}

    def _build_node_context(self, node: CausalNode) -> str:
        """构建节点上下文"""
        parts = [
            f"当前步骤: {node.name}",
            f"步骤类型: {node.node_type.value}",
            f"步骤描述: {node.description}",
        ]

        if node.input_data:
            parts.append(f"上游输入: {json.dumps(node.input_data, ensure_ascii=False)[:500]}")

        if node.tool_candidates:
            parts.append(f"推荐工具: {', '.join(node.tool_candidates)}")

        return "\n".join(parts)

    def _propagate_inputs(self, node: CausalNode, dag: Dict):
        """传播因果边的输入 — 现在真正使用 output_key/input_key"""
        node_map = dag["node_map"]
        for edge in dag["edges"]:
            if edge.target_id == node.id:
                source = node_map.get(edge.source_id)
                if source and source.output_data:
                    # 从 source 的 output_data 中取 output_key 对应的值
                    value = source.output_data.get(edge.output_key, "")
                    if not value and "content" in source.output_data:
                        # 兜底: 如果output_key不存在, 用content
                        value = source.output_data["content"][:500]
                    node.input_data[edge.input_key] = value

    @staticmethod
    def _is_failure_response(text: str) -> bool:
        """检查响应是否为失败"""
        failure_indicators = [
            "无法", "做不到", "不可能", "失败", "错误",
            "can't", "failed", "error", "impossible", "unable"
        ]
        # 短文本 (<100字) 且以失败词开头 → 失败
        # 长文本包含失败词但后面有转折 → 不算失败
        recovery_words = ["但是", "不过", "已经", "现在可以", "已修复", "however", "but", "now", "fixed"]
        has_recovery = any(w in text for w in recovery_words)

        if has_recovery:
            return False

        # 只有当文本很短且包含失败词时才判定为失败
        if len(text) < 100:
            for word in failure_indicators:
                if word in text:
                    return True
        return False

    def _save_checkpoint(self, dag: Dict):
        """保存执行快照"""
        node_states = {n.id: n.state for n in dag["nodes"]}
        node_outputs = {n.id: dict(n.output_data) for n in dag["nodes"]}
        checkpoint = Checkpoint(
            step=len(self._checkpoints),
            node_states=node_states,
            node_outputs=node_outputs,
        )
        self._checkpoints.append(checkpoint)

    def _rollback_to_checkpoint(self, dag: Dict, checkpoint: Checkpoint):
        """回滚到某个检查点"""
        node_map = dag["node_map"]
        for node_id, state in checkpoint.node_states.items():
            if node_id in node_map:
                node_map[node_id].state = state
                node_map[node_id].output_data = checkpoint.node_outputs.get(node_id, {})

    def _execute_dag(self, dag: Dict, query: str) -> Dict[str, Any]:
        """按拓扑层级执行DAG (支持并行)"""
        layers = self._topological_layers(dag)
        execution_log = []

        for layer_idx, layer in enumerate(layers):
            if len(layer) > 1:
                # 并行执行
                self._execute_layer_parallel_sync(dag, layer, execution_log)
            else:
                # 顺序执行
                node = layer[0]
                self._propagate_inputs(node, dag)
                self._save_checkpoint(dag)

                for attempt in range(node.max_attempts):
                    node.attempt = attempt + 1
                    logger.info(f"Executing node [{node.name}] attempt {attempt+1}/{node.max_attempts}")

                    output = self._execute_node(node)
                    node.output_data = output

                    # VerifyGate
                    passed, reason = self.verify_gate.verify(node, output)
                    if passed:
                        node.state = NodeState.COMPLETED

                        # 偏离检测
                        is_deviated, score = self.deviation_detector.check_deviation(
                            output.get("content", ""), node.description
                        )

                        if is_deviated and len(self._checkpoints) > 1:
                            logger.warning(f"Node [{node.name}] caused deviation (score={score:.2f}), rolling back...")
                            self._rollback_to_checkpoint(dag, self._checkpoints[-2])
                            continue  # 重试
                        break
                    else:
                        node.state = NodeState.FAILED
                        node.error_message = reason

                        if attempt < node.max_attempts - 1:
                            logger.info(f"Node [{node.name}] verify failed: {reason}, retrying...")
                            node.state = NodeState.ROLLED_BACK
                        else:
                            logger.error(f"Node [{node.name}] failed after {node.max_attempts} attempts: {reason}")

                execution_log.append({
                    "node": node.name,
                    "state": node.state.value,
                    "attempts": node.attempt,
                    "duration_ms": node.duration_ms,
                })

        # 收集最终输出
        final_output = self._collect_final_output(dag)

        return {
            "answer": final_output,
            "success": all(n.state == NodeState.COMPLETED for n in dag["nodes"]),
            "execution_log": execution_log,
            "nodes_total": len(dag["nodes"]),
            "nodes_completed": sum(1 for n in dag["nodes"] if n.state == NodeState.COMPLETED),
        }

    def _execute_layer_parallel_sync(self, dag: Dict, layer: List[CausalNode], execution_log: List[Dict]):
        """同步并行执行一层节点"""
        for node in layer:
            self._propagate_inputs(node, dag)
        self._save_checkpoint(dag)

        futures = {}
        for node in layer:
            future = self._parallel_executor.submit(self._execute_node_sync, node)
            futures[future] = node

        for future in as_completed(futures):
            node = futures[future]
            try:
                result = future.result()
                node.output_data = result
                if result.get("success", True):
                    node.state = NodeState.COMPLETED
                else:
                    node.state = NodeState.FAILED
                    node.error_message = result.get("content", "")
            except Exception as e:
                node.state = NodeState.FAILED
                node.error_message = str(e)

            execution_log.append({
                "node": node.name,
                "state": node.state.value,
                "attempts": node.attempt,
                "duration_ms": node.duration_ms,
            })

    def _collect_final_output(self, dag: Dict) -> str:
        """收集DAG最终输出 - 从叶子节点(无下游依赖的节点)汇总"""
        nodes = dag["nodes"]
        edges = dag["edges"]
        if not nodes:
            return "无输出"

        # 找出所有叶子节点 (没有出边的节点)
        source_ids = {e.source_id for e in edges}
        leaf_nodes = [n for n in nodes if n.id not in source_ids]

        # 如果没有叶子节点(可能所有节点都有出边), 退化为最后一个节点
        if not leaf_nodes:
            leaf_nodes = [nodes[-1]]

        # 收集叶子节点的输出
        outputs = []
        for node in leaf_nodes:
            if node.state == NodeState.COMPLETED and node.output_data:
                content = node.output_data.get("content", "")
                if content:
                    if len(leaf_nodes) > 1:
                        outputs.append(f"[{node.name}]: {content[:300]}")
                    else:
                        return content

        if outputs:
            return "\n\n".join(outputs)

        # 兜底: 收集所有完成节点的输出
        fallback_outputs = []
        for node in nodes:
            if node.state == NodeState.COMPLETED and node.output_data.get("content"):
                fallback_outputs.append(f"[{node.name}]: {node.output_data['content'][:200]}")

        return "\n\n".join(fallback_outputs) if fallback_outputs else "执行完成, 但未产生有效输出"

    def get_status(self) -> dict:
        """获取DAG引擎状态"""
        return {
            "enabled": True,
            "checkpoints": len(self._checkpoints),
            "deviation_threshold": self.deviation_detector.threshold,
        }
