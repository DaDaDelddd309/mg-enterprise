"""
MG核心引擎 V3.0
生命周期管理, 模块编排, 全局状态控制
因果DAG执行 · 天机OS调度 · 流式输出 · 混合推理
"""
import os
import sys
import time
import signal
import logging
import threading
from logging.handlers import RotatingFileHandler
from typing import Optional, Dict, Any, Generator

from config import MGConfig, get_config, PROJECT_ROOT
from dual_track import DualTrackEngine
from brain import LLMBrain
from agent import MGAgent
from memory import ShortTermMemory, LongTermMemory
from intent_tracker import IntentTracker
from task_state import TaskStateManager
from planner import LongChainPlanner

logger = logging.getLogger("mg.core")


class MGCore:
    """
    MG核心引擎 V3.0

    统一管理所有子系统:
    - DualTrackEngine: CPU/GPU双轨
    - LLMBrain: LLM推理引擎
    - MGAgent: 智能Agent (ReAct + 工具)
    - TianJi OS: 任务调度决策 (延迟导入)
    - CausalDAG: 因果DAG执行引擎 (延迟导入)
    - Memory: 记忆系统
    """

    def __init__(self, config_path: Optional[str] = None):
        # 加载配置
        self.config = get_config(config_path)

        # 设置日志 (含持久化)
        self._setup_logging()

        # 确保工作目录
        workspace = self.config.get("system", "workspace", default="./workspace")
        os.makedirs(workspace, exist_ok=True)

        version = self.config.get("system", "version", default="3.0.0")
        logger.info(f"MG v{version} initializing...")

        # 初始化子系统
        self.dual_track = DualTrackEngine(self.config)
        self.brain = LLMBrain(self.config, self.dual_track)
        self.agent: Optional[MGAgent] = None

        # 记忆系统
        self.short_memory = ShortTermMemory(
            max_turns=self.config.get("memory", "short_term", "max_turns", default=50)
        )
        long_term_path = self.config.get("memory", "long_term", "storage", default="./workspace/long_term_memory.json")
        if not os.path.isabs(long_term_path):
            long_term_path = str(PROJECT_ROOT / long_term_path)
        self.long_memory = LongTermMemory(storage_path=long_term_path)

        # 天机OS (延迟导入, 可能未安装)
        self.tianji = None
        self._init_tianji()

        # 因果DAG引擎 (V3.0 遗留，保留兼容)
        self.causal_dag = None
        self._init_causal_dag()

        # 长链规划器 (V3.1 新增)
        self.long_chain_planner = None
        self._init_long_chain_planner()

        # Cloud API 路由
        self.cloud_router = None
        self._init_cloud_router()

        # 意图追踪器 (从 MG-Host 移植)
        intent_storage = str(PROJECT_ROOT / "data" / "intent_memory.json")
        self.intent_tracker = IntentTracker(
            drift_threshold=self.config.get("intent", "drift_threshold", default=0.6),
            warmup_turns=self.config.get("intent", "warmup_turns", default=2),
            storage_path=intent_storage
        )

        # 任务状态管理器 (从 MMG 移植)
        self.task_state = TaskStateManager()

        # 注入brain到memory (LLM摘要需要)
        self.short_memory.set_brain(self.brain)

        # 运行状态
        self._running = False
        self._start_time: float = 0.0
        self._lock = threading.Lock()

        # 注册信号处理
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        # 输出启动诊断
        logger.info(f"MG Core ready. GPU: {'Yes' if self.dual_track.has_gpu else 'No'}")
        logger.info(f"  Models: {len(self.brain.models)} registered")
        logger.info(f"  Dual Track: {', '.join(b.value for b in self.dual_track.available_backends)}")
        logger.info(f"  TianJi OS: {'Enabled' if self.tianji else 'Disabled'}")
        logger.info(f"  Causal DAG: {'Enabled' if self.causal_dag else 'Disabled'}")
        logger.info(f"  LongChain Planner: {'Enabled' if self.long_chain_planner else 'Disabled'}")
        logger.info(f"  Cloud Bridge: {'Enabled' if self.cloud_router else 'Disabled'}")
        if self.brain.is_fallback_mode:
            logger.warning("  ⚠️ Fallback mode: No LLM model loaded — tools available, AI reasoning unavailable")

    def _setup_logging(self):
        """配置日志 - 含文件持久化"""
        log_level = self.config.get("system", "log_level", default="INFO")

        # 控制台handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        console_handler.setFormatter(
            logging.Formatter("%(asctime)s [%(name)s] %(levelname)s: %(message)s", datefmt="%H:%M:%S")
        )

        # 文件handler (Rotating)
        log_file = self.config.get("system", "log_file", default="")
        handlers = [console_handler]

        if log_file:
            log_dir = os.path.dirname(log_file)
            if log_dir:
                os.makedirs(log_dir, exist_ok=True)
            max_bytes = self.config.get("system", "log_max_bytes", default=10485760)
            backup_count = self.config.get("system", "log_backup_count", default=5)
            file_handler = RotatingFileHandler(
                log_file, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
            )
            file_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
            file_handler.setFormatter(
                logging.Formatter("%(asctime)s [%(name)s] %(levelname)s: %(message)s")
            )
            handlers.append(file_handler)

        # 配置root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        # 清除旧handlers
        root_logger.handlers.clear()
        for h in handlers:
            root_logger.addHandler(h)

    def _init_tianji(self):
        """初始化天机OS (延迟导入)"""
        if not self.config.get("tianji", "enabled", default=False):
            return
        try:
            from .tianji import TianJiOS
            self.tianji = TianJiOS(self.config, self.brain)
            logger.info("TianJi OS initialized")
        except ImportError:
            logger.info("TianJi OS module not available, using default strategy")
        except Exception as e:
            logger.warning(f"TianJi OS init failed: {e}")

    def _init_causal_dag(self):
        """初始化因果DAG引擎 (延迟导入)"""
        if not self.config.get("causal_dag", "enabled", default=False):
            return
        try:
            from .causal_dag import CausalDAGEngine
            self.causal_dag = CausalDAGEngine(self.config, self.brain, self)
            logger.info("Causal DAG engine initialized")
        except ImportError:
            logger.info("Causal DAG module not available, using ReAct loop")
        except Exception as e:
            logger.warning(f"Causal DAG init failed: {e}")

    def _init_long_chain_planner(self):
        """初始化长链规划器 (V3.1 新增)"""
        if not self.config.get("planner", "enabled", default=True):
            return
        try:
            self.long_chain_planner = LongChainPlanner(self.config, self.brain, self)
            logger.info("LongChain Planner initialized")
        except Exception as e:
            logger.warning(f"LongChain Planner init failed: {e}")

    def _init_cloud_router(self):
        """初始化Cloud API路由 (延迟导入)"""
        if not self.config.get("cloud", "enabled", default=False):
            return
        try:
            from .cloud_provider import CloudRouter
            self.cloud_router = CloudRouter(self.config)
            logger.info("Cloud API bridge initialized")
        except ImportError:
            logger.info("Cloud provider module not available, local-only mode")
        except Exception as e:
            logger.warning(f"Cloud bridge init failed: {e}")

    def _signal_handler(self, signum, frame):
        """信号处理"""
        logger.info(f"Received signal {signum}, shutting down...")
        self.shutdown()
        sys.exit(0)

    def start(self, auto_load_worker: bool = True) -> bool:
        """启动MG核心 — 无模型时进入降级模式"""
        with self._lock:
            if self._running:
                logger.warning("MG is already running")
                return True

            self._running = True
            self._start_time = time.time()

            # 自动加载Worker模型
            if auto_load_worker:
                logger.info("Auto-loading worker model...")
                if not self.brain.start_worker():
                    logger.warning("Failed to auto-load worker model")
                    # 输出诊断报告
                    print(self.brain.get_diagnostic_report())

            # 降级模式提示
            if self.brain.is_fallback_mode:
                logger.info("MG started in fallback mode (no LLM model, tools only)")
            else:
                logger.info("MG started successfully")
            return True

    def chat(self, message: str, use_agent: bool = False, use_task_model: bool = False) -> str:
        """
        对话接口 - V3.0 支持天机OS自动调度 + 意图追踪

        Args:
            message: 用户消息
            use_agent: 是否使用Agent模式
            use_task_model: 是否使用Task模型

        Returns:
            助手回复
        """
        if not self._running:
            return "MG未启动, 请先调用 start()"

        # 降级模式: 如果没有模型, 仍然可以启动Agent(工具调用)
        if not self.brain.is_fallback_mode and not self.brain.is_ready and not self.brain._worker_model:
            if not self.brain.start_worker():
                return self.brain.get_diagnostic_report()

        # 确保Agent已创建
        if self.agent is None:
            self.agent = MGAgent(self.brain, self.config, self.short_memory)

        # 意图追踪: 捕获原始意图 + 检测漂移
        self.intent_tracker.capture_original_intent(message)
        drift_result = self.intent_tracker.check_drift(message)

        # 天机OS决策
        strategy = "react_loop"
        if self.tianji and use_agent:
            strategy = self.tianji.decide_strategy(message)
            logger.info(f"TianJi OS selected strategy: {strategy}")

        # 意图漂移: 如果检测到漂移, 注入修正提示到消息
        effective_message = message
        if drift_result.is_drift:
            drift_warning = (
                f"\n\n[系统提示] 检测到意图漂移(分数:{drift_result.drift_score:.2f}): "
                f"原始意图='{drift_result.original_intent[:50]}'"
            )
            if drift_result.divergence_reasons:
                drift_warning += f" | 偏差: {'; '.join(drift_result.divergence_reasons[:2])}"
            drift_warning += " 请回答当前问题, 但记住原始目标。"
            effective_message = message + drift_warning
            logger.info(f"Intent drift injected: score={drift_result.drift_score:.2f}")

        if strategy == "long_chain" and self.long_chain_planner:
            # 长链规划器执行 (V3.1 新增，对标 Claude CLI 长任务)
            result = self.long_chain_planner.execute(effective_message)
            answer = result.get("answer", "长链执行未返回结果")
        elif strategy == "causal_dag" and self.causal_dag:
            # 因果DAG执行 (V3.0 遗留)
            result = self.causal_dag.execute(effective_message)
            answer = result.get("answer", "DAG执行未返回结果")
        elif strategy == "plan_then_execute" and self.tianji:
            # Plan-then-Execute (通过天机OS)
            result = self.tianji.plan_and_execute(effective_message, self.agent)
            answer = result.get("answer", "Plan-Execute未返回结果")
        elif use_agent or strategy == "react_loop":
            # Agent模式
            result = self.agent.run(effective_message, use_task_model=use_task_model)
            answer = result.get("answer", "Agent未返回结果")
        else:
            # 简单对话模式
            answer = self.agent.chat(effective_message)

        # 保存到记忆
        self.short_memory.add(message, "user")
        self.short_memory.add(answer, "assistant")

        return answer

    def chat_streaming(self, message: str, use_agent: bool = False,
                       use_task_model: bool = False) -> Generator[Dict[str, Any], None, None]:
        """
        流式对话接口 - V3.0

        Yields:
            {"type": "token"/"thought"/"action"/"observation"/"answer",
             "content": str, "step": int, ...}
        """
        if not self._running:
            yield {"type": "error", "content": "MG未启动"}
            return

        # 降级模式: 没有模型仍可启动Agent
        if not self.brain.is_fallback_mode and not self.brain.is_ready and not self.brain._worker_model:
            if not self.brain.start_worker():
                yield {"type": "error", "content": self.brain.get_diagnostic_report()}
                return

        if self.agent is None:
            self.agent = MGAgent(self.brain, self.config, self.short_memory)

        # 天机OS决策
        strategy = "react_loop"
        if self.tianji and use_agent:
            strategy = self.tianji.decide_strategy(message)
            yield {"type": "strategy", "strategy": strategy}

        if strategy == "long_chain" and self.long_chain_planner:
            # 长链规划器流式执行 (V3.1)
            yield from self.long_chain_planner.execute_streaming(message)
        elif strategy == "causal_dag" and self.causal_dag:
            # 因果DAG流式 (V3.0 遗留)
            yield from self.causal_dag.execute_streaming(message)
        elif strategy == "plan_then_execute" and self.tianji:
            # Plan-then-Execute: 先展示计划再执行
            yield {"type": "strategy", "strategy": "plan_then_execute"}
            plan_result = self.tianji.plan_and_execute(message, self.agent)
            plan = plan_result.get("plan", {})
            if plan and plan.get("steps"):
                yield {"type": "plan", "steps": plan["steps"]}
            yield {"type": "answer", "content": plan_result.get("answer", "")}
        elif use_agent or strategy == "react_loop":
            # Agent流式
            yield from self.agent.run_streaming(message, use_task_model=use_task_model)
        else:
            # 简单对话流式
            yield {"type": "thinking"}
            for token in self.agent.chat_streaming(message):
                yield {"type": "token", "content": token}
            yield {"type": "done"}

    def run_agent(self, query: str, use_task_model: bool = False) -> Dict[str, Any]:
        """运行Agent处理查询(完整返回)"""
        if self.agent is None:
            self.agent = MGAgent(self.brain, self.config, self.short_memory)
        return self.agent.run(query, use_task_model=use_task_model)

    def remember(self, content: str, tags: list = None):
        """存储长期记忆"""
        self.long_memory.add(content, tags)

    def recall(self, query: str) -> list:
        """搜索长期记忆"""
        return self.long_memory.search(query)

    def shutdown(self):
        """关闭MG"""
        with self._lock:
            if not self._running:
                return

            logger.info("Shutting down MG...")
            self.brain.shutdown()
            self._running = False

            uptime = time.time() - self._start_time if self._start_time else 0
            logger.info(f"MG shut down. Uptime: {uptime:.1f}s")

    @property
    def is_running(self) -> bool:
        return self._running

    def get_status(self) -> Dict[str, Any]:
        """获取完整状态报告"""
        status = {
            "system": {
                "name": self.config.get("system", "name"),
                "version": self.config.get("system", "version"),
                "running": self._running,
                "uptime": time.time() - self._start_time if self._start_time else 0,
            },
            "dual_track": self.dual_track.get_status(),
            "brain": self.brain.get_status() if self.brain else {},
            "agent": self.agent.get_status() if self.agent else {"tools_count": 0},
            "tianji": {"enabled": self.tianji is not None},
            "causal_dag": {"enabled": self.causal_dag is not None},
            "cloud": {"enabled": self.cloud_router is not None},
            "fallback_mode": self.brain.is_fallback_mode if self.brain else True,
            "memory": {
                "short_term_entries": len(self.short_memory._entries),
                "long_term_entries": len(self.long_memory._entries),
            },
        }
        return status

    def print_status(self):
        """打印状态信息"""
        status = self.get_status()
        version = status["system"]["version"]
        print("\n" + "=" * 60)
        print(f"  MG v{version} - 状态报告")
        print("=" * 60)

        s = status["system"]
        print(f"  运行状态: {'运行中' if s['running'] else '已停止'}")
        if s['running']:
            print(f"  运行时间: {s['uptime']:.0f}s")

        dt = status["dual_track"]
        print(f"  GPU: {dt['gpu_name']} ({dt['vram_total_mb']}MB)")
        print(f"  后端: {dt['active_backend']}")
        print(f"  可用轨道: {', '.join(dt['available_backends'])}")

        b = status["brain"]
        print(f"  Worker: {b.get('worker_model') or '未加载'}")
        print(f"  Task: {b.get('task_model') or '未加载'}")
        print(f"  llama-server: {'✅' if b.get('llama_server_found') else '❌'}")
        print(f"  模型注册: {b.get('models_registered', 0)}")
        stats = b.get("stats", {})
        print(f"  Tokens: {stats.get('total_tokens', 0)}")

        a = status["agent"]
        print(f"  工具数: {a.get('tools_count', 0)}")

        print(f"  天机OS: {'✅' if status['tianji']['enabled'] else '❌'}")
        print(f"  因果DAG: {'✅' if status['causal_dag']['enabled'] else '❌'}")
        print(f"  Cloud桥接: {'✅' if status['cloud']['enabled'] else '❌'}")

        m = status["memory"]
        print(f"  短期记忆: {m['short_term_entries']}条")
        print(f"  长期记忆: {m['long_term_entries']}条")

        print("=" * 60)
