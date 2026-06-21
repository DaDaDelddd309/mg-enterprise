"""
MG 长链规划器 V3.1
动态任务分解 · 依赖感知执行 · 智能重规划
目标: 支撑 50+ 步的长任务执行，达到 Claude CLI 执行层水平
"""
import os
import re
import json
import time
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Any, Optional, Tuple, Generator
from dataclasses import dataclass, field
from enum import Enum

from executor import SubTask, SubtaskExecutor, SubtaskState

logger = logging.getLogger("mg.planner")


@dataclass
class ExecutionPlan:
    """执行计划"""
    goal: str
    subtasks: List[SubTask]
    dependencies: Dict[str, List[str]]  # subtask_id -> [依赖的subtask_id列表]
    estimated_steps: int = 0
    created_at: float = field(default_factory=time.time)

    def get_ready_subtasks(self, completed_ids: set) -> List[SubTask]:
        """获取所有依赖已满足的待执行任务"""
        ready = []
        for st in self.subtasks:
            if st.state != SubtaskState.PENDING:
                continue
            deps = self.dependencies.get(st.id, [])
            if all(d in completed_ids for d in deps):
                ready.append(st)
        return ready

    def get_execution_order(self) -> List[List[SubTask]]:
        """按拓扑层级返回执行顺序 (同层可并行)"""
        completed = set()
        layers = []
        remaining = set(st.id for st in self.subtasks)

        while remaining:
            layer = []
            for st in self.subtasks:
                if st.id not in remaining:
                    continue
                deps = self.dependencies.get(st.id, [])
                if all(d in completed for d in deps):
                    layer.append(st)

            if not layer:
                # 有环或依赖缺失，强制取剩余中入度最小的
                logger.warning("Dependency cycle detected, forcing execution")
                in_degrees = {st.id: sum(1 for s in self.subtasks if st.id in self.dependencies.get(s.id, []))
                              for st in self.subtasks if st.id in remaining}
                min_deg = min(in_degrees.values()) if in_degrees else 0
                layer = [st for st in self.subtasks if st.id in remaining and in_degrees.get(st.id, 0) == min_deg]

            layers.append(layer)
            for st in layer:
                remaining.discard(st.id)
                completed.add(st.id)

        return layers


class LongChainPlanner:
    """
    长链规划器 — 对标 Claude CLI 的长任务执行能力

    核心流程:
    1. 目标分析: 提取用户真实意图、约束、成功标准
    2. 任务分解: LLM 动态拆分子任务 (不限数量)
    3. 依赖分析: LLM 分析子任务间依赖关系
    4. 执行调度: 拓扑排序 + 并行执行无依赖任务
    5. 监控反馈: 每步验证 + 偏离检测
    6. 动态重规划: 失败/偏离时重新评估计划
    """

    def __init__(self, config, brain, core):
        self.config = config
        self.brain = brain
        self.core = core
        self.executor = SubtaskExecutor(brain, core.agent if core else None, config)
        self.max_subtasks = config.get("planner", "max_subtasks", default=50)
        self.max_replans = config.get("planner", "max_replans", default=3)
        self.enable_parallel = config.get("planner", "enable_parallel", default=True)
        self.parallel_workers = config.get("planner", "parallel_workers", default=3)
        self._parallel_executor = ThreadPoolExecutor(max_workers=self.parallel_workers)

    # ============================================================
    # 公共接口
    # ============================================================

    def execute(self, query: str) -> Dict[str, Any]:
        """同步执行长任务"""
        start_time = time.time()
        logger.info(f"[LongChainPlanner] Starting execution for: {query[:80]}...")

        # Phase 1: 目标分析
        analysis = self._analyze_goal(query)
        if analysis.get("need_clarification"):
            return {
                "answer": f"在开始执行前，我需要确认:\n{self._format_questions(analysis.get('questions', []))}",
                "success": True,
                "need_clarification": True,
                "time": time.time() - start_time,
            }

        # Phase 2-3: 生成计划
        plan = self._create_plan(query, analysis)
        if not plan or not plan.subtasks:
            logger.warning("Plan creation failed, falling back to ReAct")
            if self.core and self.core.agent:
                return self.core.agent.run(query)
            return {"answer": "计划生成失败", "success": False}

        logger.info(f"[LongChainPlanner] Plan created: {len(plan.subtasks)} subtasks")

        # Phase 4-5: 执行
        result = self._execute_plan(plan, query)
        result["time"] = time.time() - start_time
        result["plan_summary"] = {
            "total_subtasks": len(plan.subtasks),
            "completed": sum(1 for st in plan.subtasks if st.state == SubtaskState.COMPLETED),
            "failed": sum(1 for st in plan.subtasks if st.state == SubtaskState.FAILED),
        }
        return result

    def execute_streaming(self, query: str) -> Generator[Dict[str, Any], None, None]:
        """流式执行长任务"""
        start_time = time.time()
        yield {"type": "planner_start", "query": query[:100]}

        # Phase 1
        yield {"type": "analyzing_goal"}
        analysis = self._analyze_goal(query)
        if analysis.get("need_clarification"):
            yield {"type": "clarification_needed", "questions": analysis.get("questions", [])}
            return

        yield {"type": "analysis_complete", "intent": analysis.get("intent", "unknown")}

        # Phase 2-3
        yield {"type": "planning"}
        plan = self._create_plan(query, analysis)
        if not plan or not plan.subtasks:
            yield {"type": "plan_failed", "fallback": "react_loop"}
            return

        yield {"type": "plan_ready", "subtasks_count": len(plan.subtasks)}
        for st in plan.subtasks:
            yield {"type": "subtask_planned", "id": st.id, "description": st.description}

        # Phase 4-5
        yield from self._execute_plan_streaming(plan, query)

        completed = sum(1 for st in plan.subtasks if st.state == SubtaskState.COMPLETED)
        yield {"type": "planner_complete",
               "total": len(plan.subtasks), "completed": completed,
               "time": time.time() - start_time}

    # ============================================================
    # Phase 1: 目标分析
    # ============================================================

    def _analyze_goal(self, query: str) -> Dict[str, Any]:
        """分析用户目标 — 提取意图、约束、成功标准"""
        # 先用规则化快速分析
        result = {
            "intent": "general",
            "entities": [],
            "constraints": [],
            "success_criteria": [],
            "complexity": "medium",
            "need_clarification": False,
            "questions": [],
        }

        # 提取实体
        paths = re.findall(r'(?:[\w]:\\|\/[\w]+)[\w\/\\.-]+', query)
        result["entities"].extend([{"type": "path", "value": p} for p in paths])

        urls = re.findall(r'https?://[\w./-]+', query)
        result["entities"].extend([{"type": "url", "value": u} for u in urls])

        # 提取约束
        constraint_words = ["必须", "不能", "不要", "只能", "不超过", "至少", "确保"]
        for word in constraint_words:
            if word in query:
                sentences = re.split(r'[。.!?！？]', query)
                for sent in sentences:
                    if word in sent:
                        result["constraints"].append(sent.strip())

        # 意图分类
        intent_patterns = [
            (r"(修改|编辑|更新|改|重构|优化|修复|fix|refactor)", "modify"),
            (r"(创建|新建|写|生成|搭建|初始化|create|init|setup)", "create"),
            (r"(查询|搜索|找|查看|了解|explain|what|how|why)", "query"),
            (r"(分析|理解|解释|诊断|analyze|debug|investigate)", "analyze"),
            (r"(运行|执行|跑|测试|test|run|verify|check)", "execute"),
            (r"(下载|安装|配置|部署|install|deploy|configure)", "setup"),
        ]
        for pattern, intent in intent_patterns:
            if re.search(pattern, query, re.IGNORECASE):
                result["intent"] = intent
                break

        # 复杂度评估
        word_count = len(query.split())
        has_multiple_steps = any(w in query for w in ["然后", "接着", "之后", "再", "第一步", "最后", "and then", "after that"])
        if word_count > 50 or has_multiple_steps:
            result["complexity"] = "complex"
        elif word_count > 20:
            result["complexity"] = "medium"
        else:
            result["complexity"] = "simple"

        # 如果信息不足，尝试用 LLM 补充
        if not result["entities"] and result["complexity"] == "complex":
            result["need_clarification"] = True
            result["questions"].append("你提到的任务涉及哪些具体文件或路径?")

        return result

    # ============================================================
    # Phase 2-3: 计划生成
    # ============================================================

    def _create_plan(self, query: str, analysis: Dict[str, Any]) -> Optional[ExecutionPlan]:
        """创建执行计划 — 使用 LLM 动态分解任务"""
        # 先用 LLM 分解任务
        subtasks_data = self._decompose_with_llm(query, analysis)
        if not subtasks_data:
            return None

        # 构建 SubTask 对象
        subtasks = []
        for i, data in enumerate(subtasks_data):
            st = SubTask(
                id=f"st{i+1}",
                description=data.get("description", "未命名子任务"),
                tool_candidates=data.get("tools", []),
                success_criteria=data.get("success_criteria", []),
                max_attempts=data.get("max_attempts", 3),
                parallel=data.get("parallel", True),
                rollback_strategy=data.get("rollback_strategy", "retry_alternative"),
            )
            subtasks.append(st)

        # 分析依赖
        dependencies = self._analyze_dependencies_with_llm(query, subtasks_data)
        # 确保依赖引用的是有效的 subtask_id
        valid_ids = {st.id for st in subtasks}
        cleaned_deps = {}
        for st_id, deps in dependencies.items():
            if st_id in valid_ids:
                cleaned_deps[st_id] = [d for d in deps if d in valid_ids and d != st_id]

        plan = ExecutionPlan(
            goal=query,
            subtasks=subtasks,
            dependencies=cleaned_deps,
            estimated_steps=len(subtasks),
        )
        return plan

    def _decompose_with_llm(self, query: str, analysis: Dict[str, Any]) -> List[Dict]:
        """使用 LLM 将任务分解为子任务"""
        if not self.brain or self.brain.is_fallback_mode:
            # 无 LLM 时回退到规则分解
            return self._decompose_with_rules(query, analysis)

        prompt = self._build_decomposition_prompt(query, analysis)

        try:
            response = self.brain.generate(prompt, temperature=0.4, max_tokens=2048)
            if not response:
                return self._decompose_with_rules(query, analysis)

            # 尝试解析 JSON
            subtasks = self._extract_json_from_response(response)
            if subtasks and isinstance(subtasks, list) and len(subtasks) > 0:
                # 限制子任务数量
                if len(subtasks) > self.max_subtasks:
                    logger.warning(f"LLM generated {len(subtasks)} subtasks, truncating to {self.max_subtasks}")
                    subtasks = subtasks[:self.max_subtasks]
                return subtasks

            # JSON 解析失败，回退
            logger.warning("Failed to parse LLM decomposition response, falling back to rules")
            return self._decompose_with_rules(query, analysis)

        except Exception as e:
            logger.error(f"LLM decomposition failed: {e}")
            return self._decompose_with_rules(query, analysis)

    def _build_decomposition_prompt(self, query: str, analysis: Dict[str, Any]) -> str:
        import platform
        os_name = platform.system()
        cwd = os.getcwd()

        # 获取可用工具列表
        available_tools = []
        if self.core and self.core.agent:
            tools = self.core.agent.tools
            tool_names = list(tools._tools.keys()) if hasattr(tools, '_tools') else []
            available_tools = tool_names

        entities_str = "\n".join(f"- {e['type']}: {e['value']}" for e in analysis.get("entities", [])) or "(无)"
        constraints_str = "\n".join(f"- {c}" for c in analysis.get("constraints", [])) or "(无)"

        return f"""你是一个任务分解专家。请将以下用户请求分解为可执行的子任务列表。

【用户请求】
{query}

【已提取的信息】
- 意图: {analysis.get("intent", "general")}
- 复杂度: {analysis.get("complexity", "medium")}
- 实体:
{entities_str}
- 约束:
{constraints_str}
- 操作系统: {os_name}
- 当前目录: {cwd}

【可用工具】
{', '.join(available_tools) if available_tools else "read_file, write_file, edit_file, list_directory, search_files, grep, run_command, code_execute, web_search"}

【要求】
1. 每个子任务必须具体、可执行、有明确的完成标准
2. 子任务数量根据复杂度决定: simple(1-3), medium(3-8), complex(5-20)
3. 代码修改类任务必须包含: 查看→修改→验证 三个步骤
4. 文件操作必须指定具体路径
5. 子任务之间尽量解耦，方便并行执行

【输出格式】
请严格按以下 JSON 数组格式输出（不要包含任何其他文字）:

[
  {{
    "description": "子任务的具体描述",
    "tools": ["可能用到的工具名1", "工具名2"],
    "success_criteria": ["完成标准1", "完成标准2"],
    "max_attempts": 3,
    "parallel": true,
    "rollback_strategy": "retry_alternative"
  }}
]

rollback_strategy 可选值:
- "retry_same": 用相同工具重试
- "retry_alternative": 换备用工具/方法重试 (默认)
- "skip": 跳过此子任务
- "escalate": 升级到父任务处理
"""

    def _decompose_with_rules(self, query: str, analysis: Dict[str, Any]) -> List[Dict]:
        """规则化任务分解 — 无 LLM 时回退"""
        intent = analysis.get("intent", "general")
        entities = analysis.get("entities", [])
        paths = [e["value"] for e in entities if e["type"] == "path"]

        subtasks = []

        if intent == "modify":
            target = paths[0] if paths else "目标文件"
            subtasks = [
                {"description": f"查看文件 {target} 的当前内容，理解需要修改的部分",
                 "tools": ["view", "read_file"], "success_criteria": ["成功读取文件内容"], "parallel": False},
                {"description": f"根据需求修改文件 {target}",
                 "tools": ["edit_file", "write_file"], "success_criteria": ["修改成功写入文件"], "parallel": False},
                {"description": f"验证修改后的文件 {target} 是否正确",
                 "tools": ["view", "read_file", "run_command"], "success_criteria": ["文件内容符合预期"], "parallel": False},
            ]
        elif intent == "create":
            subtasks = [
                {"description": "检查目标位置是否已存在相关文件",
                 "tools": ["list_directory", "search_files"], "success_criteria": ["确认创建环境"], "parallel": True},
                {"description": "创建/编写目标文件",
                 "tools": ["write_file", "insert_lines"], "success_criteria": ["文件创建成功"], "parallel": False},
                {"description": "验证创建的文件内容",
                 "tools": ["view", "read_file"], "success_criteria": ["文件内容正确"], "parallel": False},
            ]
        elif intent == "query":
            subtasks = [
                {"description": "在本地搜索相关信息",
                 "tools": ["search_files", "read_file", "grep"], "success_criteria": ["找到相关信息"], "parallel": True},
                {"description": "如本地信息不足，进行网络搜索",
                 "tools": ["web_search"], "success_criteria": ["获取补充信息"], "parallel": True},
                {"description": "汇总信息并回答用户",
                 "tools": ["think"], "success_criteria": ["给出完整回答"], "parallel": False},
            ]
        elif intent == "analyze":
            subtasks = [
                {"description": "收集分析所需的信息和文件",
                 "tools": ["search_files", "read_file", "list_directory"], "success_criteria": ["获取足够材料"], "parallel": True},
                {"description": "对收集的信息进行深度分析",
                 "tools": ["think", "read_file"], "success_criteria": ["分析结论清晰"], "parallel": False},
                {"description": "总结分析结果并给出建议",
                 "tools": ["think"], "success_criteria": ["回答完整准确"], "parallel": False},
            ]
        else:
            subtasks = [
                {"description": f"理解并执行: {query}",
                 "tools": ["think", "read_file", "write_file", "run_command"],
                 "success_criteria": ["任务完成"], "parallel": False},
            ]

        return subtasks

    def _analyze_dependencies_with_llm(self, query: str, subtasks_data: List[Dict]) -> Dict[str, List[str]]:
        """使用 LLM 分析子任务依赖关系"""
        if not self.brain or self.brain.is_fallback_mode or len(subtasks_data) <= 1:
            return self._analyze_dependencies_with_rules(subtasks_data)

        prompt = f"""请分析以下子任务之间的依赖关系，确定执行顺序。

【原始请求】
{query}

【子任务列表】
"""
        for i, st in enumerate(subtasks_data):
            prompt += f"\n{i+1}. {st.get('description', '')}"

        prompt += """

【要求】
1. 返回 JSON 对象，键是子任务序号(从1开始)，值是它依赖的前置子任务序号列表
2. 如果子任务之间没有依赖，返回空列表
3. 尽量让无依赖的子任务并行执行
4. 文件操作类任务通常有顺序依赖 (查看→修改→验证)

【输出格式】
{"1": [], "2": [1], "3": [2], ...}
"""

        try:
            response = self.brain.generate(prompt, temperature=0.2, max_tokens=512)
            deps = self._extract_json_from_response(response)
            if deps and isinstance(deps, dict):
                # 将序号映射为 stX 格式
                result = {}
                for idx_str, dep_list in deps.items():
                    try:
                        idx = int(idx_str)
                        if 1 <= idx <= len(subtasks_data):
                            st_id = f"st{idx}"
                            dep_ids = [f"st{int(d)}" for d in dep_list if isinstance(d, int) or (isinstance(d, str) and d.isdigit())]
                            result[st_id] = dep_ids
                    except (ValueError, IndexError):
                        continue
                return result
        except Exception as e:
            logger.warning(f"LLM dependency analysis failed: {e}")

        return self._analyze_dependencies_with_rules(subtasks_data)

    def _analyze_dependencies_with_rules(self, subtasks_data: List[Dict]) -> Dict[str, List[str]]:
        """规则化依赖分析"""
        dependencies = {}
        descs = [st.get("description", "").lower() for st in subtasks_data]

        for i, desc in enumerate(descs):
            st_id = f"st{i+1}"
            deps = []

            # 修改/验证类任务通常依赖查看/读取
            if any(w in desc for w in ["修改", "编辑", "edit", "写", "write"]):
                for j in range(i):
                    if any(w in descs[j] for w in ["查看", "读取", "read", "view", "检查"]):
                        deps.append(f"st{j+1}")

            # 验证类任务依赖修改
            if any(w in desc for w in ["验证", "检查", "verify", "check", "测试", "test"]):
                for j in range(i):
                    if any(w in descs[j] for w in ["修改", "编辑", "创建", "写", "edit", "write", "create"]):
                        deps.append(f"st{j+1}")

            dependencies[st_id] = deps

        return dependencies

    # ============================================================
    # Phase 4-5: 执行计划
    # ============================================================

    def _execute_plan(self, plan: ExecutionPlan, query: str) -> Dict[str, Any]:
        """同步执行计划"""
        layers = plan.get_execution_order()
        completed_ids = set()
        replan_count = 0
        execution_log = []

        for layer_idx, layer in enumerate(layers):
            logger.info(f"[Layer {layer_idx}] Executing {len(layer)} subtask(s)")

            if len(layer) > 1 and self.enable_parallel:
                # 并行执行
                results = self._execute_layer_parallel(plan, layer, completed_ids)
            else:
                # 顺序执行
                results = []
                for st in layer:
                    context = self._build_subtask_context(st, plan, completed_ids)
                    result = self.executor.execute(st, context)
                    results.append((st, result))
                    if result.get("success"):
                        completed_ids.add(st.id)

            # 处理结果
            for st, result in results:
                execution_log.append({
                    "subtask": st.id,
                    "description": st.description,
                    "success": result.get("success"),
                    "tool_used": result.get("tool_used"),
                    "attempts": st.attempt,
                })

            # 检查是否需要重规划
            failed_in_layer = [st for st, r in results if not r.get("success")]
            if failed_in_layer and replan_count < self.max_replans:
                logger.info(f"Replanning triggered: {len(failed_in_layer)} failures in layer {layer_idx}")
                replan_success = self._replan(plan, failed_in_layer, query, completed_ids)
                if replan_success:
                    replan_count += 1
                    # 重新计算执行顺序
                    layers = plan.get_execution_order()

        # 汇总结果
        all_completed = all(st.state == SubtaskState.COMPLETED for st in plan.subtasks)
        final_output = self._summarize_results(plan, query)

        return {
            "answer": final_output,
            "success": all_completed or sum(1 for st in plan.subtasks if st.state == SubtaskState.COMPLETED) > len(plan.subtasks) * 0.5,
            "execution_log": execution_log,
            "replan_count": replan_count,
        }

    def _execute_plan_streaming(self, plan: ExecutionPlan, query: str) -> Generator[Dict[str, Any], None, None]:
        """流式执行计划"""
        layers = plan.get_execution_order()
        completed_ids = set()
        replan_count = 0

        for layer_idx, layer in enumerate(layers):
            yield {"type": "layer_start", "layer": layer_idx, "subtasks": [st.id for st in layer]}

            if len(layer) > 1 and self.enable_parallel:
                for event in self._execute_layer_parallel_streaming(plan, layer, completed_ids):
                    yield event
                    if event.get("type") == "subtask_complete":
                        completed_ids.add(event.get("subtask_id"))
            else:
                for st in layer:
                    context = self._build_subtask_context(st, plan, completed_ids)
                    for event in self.executor.execute_streaming(st, context):
                        yield event
                        if event.get("type") == "subtask_complete":
                            completed_ids.add(st.id)

            # 检查重规划
            failed_in_layer = [st for st in layer if st.state == SubtaskState.FAILED]
            if failed_in_layer and replan_count < self.max_replans:
                yield {"type": "replanning", "reason": f"{len(failed_in_layer)} subtasks failed"}
                replan_success = self._replan(plan, failed_in_layer, query, completed_ids)
                if replan_success:
                    replan_count += 1
                    layers = plan.get_execution_order()
                    yield {"type": "replan_complete", "new_layers": len(layers)}

        final_output = self._summarize_results(plan, query)
        yield {"type": "answer", "content": final_output}

    def _execute_layer_parallel(self, plan: ExecutionPlan, layer: List[SubTask], completed_ids: set) -> List[Tuple[SubTask, Dict]]:
        """并行执行一层子任务"""
        futures = {}
        for st in layer:
            context = self._build_subtask_context(st, plan, completed_ids)
            future = self._parallel_executor.submit(self.executor.execute, st, context)
            futures[future] = st

        results = []
        for future in as_completed(futures):
            st = futures[future]
            try:
                result = future.result()
                results.append((st, result))
            except Exception as e:
                logger.error(f"Parallel execution error for {st.id}: {e}")
                st.state = SubtaskState.FAILED
                st.error_message = str(e)
                results.append((st, {"success": False, "output": str(e)}))

        return results

    def _execute_layer_parallel_streaming(self, plan: ExecutionPlan, layer: List[SubTask], completed_ids: set) -> Generator[Dict[str, Any], None, None]:
        """并行执行一层 (流式聚合)"""
        # 流式模式下并行较复杂，简化为顺序执行但带有进度通知
        for st in layer:
            context = self._build_subtask_context(st, plan, completed_ids)
            yield {"type": "subtask_queued", "subtask_id": st.id}

        for st in layer:
            context = self._build_subtask_context(st, plan, completed_ids)
            for event in self.executor.execute_streaming(st, context):
                yield event
            if st.state == SubtaskState.COMPLETED:
                completed_ids.add(st.id)

    def _build_subtask_context(self, st: SubTask, plan: ExecutionPlan, completed_ids: set) -> Dict[str, Any]:
        """构建子任务执行上下文 (传递上游输出)"""
        context = {"goal": plan.goal, "current_subtask": st.description}

        # 收集已完成依赖项的输出
        deps = plan.dependencies.get(st.id, [])
        for dep_id in deps:
            dep_st = next((s for s in plan.subtasks if s.id == dep_id), None)
            if dep_st and dep_st.state == SubtaskState.COMPLETED:
                context[f"output_of_{dep_id}"] = dep_st.output[:1000]

        return context

    # ============================================================
    # 动态重规划
    # ============================================================

    def _replan(self, plan: ExecutionPlan, failed_subtasks: List[SubTask], query: str, completed_ids: set) -> bool:
        """动态重规划 — 失败时调整计划"""
        logger.info(f"Replanning: {len(failed_subtasks)} failed subtasks")

        # 策略1: 如果失败子任务可以回滚，尝试用替代方案
        for st in failed_subtasks:
            if st.rollback_strategy == "retry_alternative":
                # 尝试扩展 tool_candidates
                if not st.tool_candidates:
                    st.tool_candidates = ["think", "read_file", "run_command"]
                elif "think" not in st.tool_candidates:
                    st.tool_candidates.append("think")
                st.state = SubtaskState.PENDING
                st.attempt = 0
                logger.info(f"Subtask {st.id} reset for alternative retry")

            elif st.rollback_strategy == "skip":
                st.state = SubtaskState.SKIPPED
                completed_ids.add(st.id)  # 标记为完成(跳过)
                logger.info(f"Subtask {st.id} skipped")

            elif st.rollback_strategy == "escalate":
                # 合并到下一个相关子任务或创建新的大子任务
                pass

        # 策略2: 如果有 LLM，让 LLM 重新评估整个计划
        if self.brain and not self.brain.is_fallback_mode:
            remaining = [st for st in plan.subtasks if st.state == SubtaskState.PENDING]
            if remaining:
                try:
                    new_subtasks = self._decompose_with_llm(
                        f"原任务: {query}\n已完成: {[s.description for s in plan.subtasks if s.id in completed_ids]}\n\n请重新规划剩余部分，重点关注之前失败的部分:",
                        {"intent": "general", "complexity": "medium"}
                    )
                    if new_subtasks:
                        # 将新子任务追加到计划
                        offset = len(plan.subtasks)
                        for i, data in enumerate(new_subtasks):
                            new_st = SubTask(
                                id=f"st{offset+i+1}",
                                description=data.get("description", "重规划子任务"),
                                tool_candidates=data.get("tools", []),
                                success_criteria=data.get("success_criteria", []),
                            )
                            plan.subtasks.append(new_st)
                            # 新子任务依赖所有已完成的
                            plan.dependencies[new_st.id] = list(completed_ids)
                        return True
                except Exception as e:
                    logger.error(f"LLM replan failed: {e}")

        return True

    # ============================================================
    # 结果汇总
    # ============================================================

    def _summarize_results(self, plan: ExecutionPlan, query: str) -> str:
        """汇总所有子任务结果，生成最终回答"""
        completed = [st for st in plan.subtasks if st.state == SubtaskState.COMPLETED]
        failed = [st for st in plan.subtasks if st.state == SubtaskState.FAILED]

        if not completed and not failed:
            return "未执行任何子任务"

        # 收集关键输出
        outputs = []
        for st in completed:
            if st.output and len(st.output) > 5:
                outputs.append(f"【{st.description}】\n{st.output[:500]}")

        if not outputs:
            return "执行完成，但未产生有效输出"

        summary = "\n\n".join(outputs)

        if failed:
            failed_desc = "\n".join(f"- {st.description}: {st.error_message[:100]}" for st in failed)
            summary += f"\n\n[注意] 以下子任务未成功完成:\n{failed_desc}"

        return summary

    # ============================================================
    # 工具方法
    # ============================================================

    @staticmethod
    def _extract_json_from_response(response: str) -> Any:
        """从 LLM 响应中提取 JSON"""
        response = response.strip()

        # 尝试直接解析
        try:
            return json.loads(response)
        except (json.JSONDecodeError, ValueError):
            pass

        # 尝试提取 JSON 块
        json_match = re.search(r'```(?:json)?\s*\n(.*?)```', response, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1).strip())
            except (json.JSONDecodeError, ValueError):
                pass

        # 尝试提取方括号或花括号包裹的内容
        bracket_match = re.search(r'(\[.*\])', response, re.DOTALL)
        if bracket_match:
            try:
                return json.loads(bracket_match.group(1).strip())
            except (json.JSONDecodeError, ValueError):
                pass

        brace_match = re.search(r'(\{.*\})', response, re.DOTALL)
        if brace_match:
            try:
                return json.loads(brace_match.group(1).strip())
            except (json.JSONDecodeError, ValueError):
                pass

        return None

    @staticmethod
    def _format_questions(questions: List[str]) -> str:
        return "\n".join(f"{i+1}. {q}" for i, q in enumerate(questions))

    def get_status(self) -> dict:
        return {
            "enabled": True,
            "max_subtasks": self.max_subtasks,
            "max_replans": self.max_replans,
            "enable_parallel": self.enable_parallel,
        }
