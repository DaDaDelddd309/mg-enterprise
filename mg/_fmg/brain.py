"""
MG LLM大脑模块 V3.0
基于llama.cpp的本地推理引擎 - 封装llama-server进程管理
支持CPU/GPU双轨, 分层模型加载, OpenAI兼容API, 真正的流式输出
"""
import os
import sys
import time
import json
import logging
import subprocess
import threading
import requests
from pathlib import Path
from typing import Optional, Dict, List, Generator, Any
from dataclasses import dataclass, field

from dual_track import DualTrackEngine, ComputeBackend, TrackState
from config import MGConfig, PROJECT_ROOT

logger = logging.getLogger("mg.brain")


@dataclass
class ModelInfo:
    """模型元信息"""
    name: str
    path: str
    size_gb: float
    context_size: int
    description: str
    role: str  # "worker" | "task"


@dataclass
class InferenceStats:
    """推理统计"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_time_ms: float = 0.0
    tokens_per_second: float = 0.0
    model_name: str = ""
    backend: str = "cpu"


class LLMBrain:
    """
    MG LLM大脑 V3.0

    管理llama-server子进程, 提供:
    - 模型加载/卸载 (支持自动发现)
    - 文本生成 (同步/流式)
    - Chat Completions (OpenAI兼容)
    - 分层模型管理 (Worker常驻 + Task按需)
    - 崩溃自动恢复
    """

    def __init__(self, config: MGConfig, dual_track: DualTrackEngine):
        self.config = config
        self.dual_track = dual_track

        # 模型注册表
        self.models: Dict[str, ModelInfo] = {}

        # 诊断信息 (必须在 _auto_discover_models 之前初始化)
        self._diagnostic_messages: List[str] = []

        # 自动配置模型
        self._auto_discover_models()

        # 从配置加载手动指定的模型
        self._load_model_registry()

        # 运行时状态
        self._worker_model: Optional[ModelInfo] = None  # 常驻轻量模型
        self._worker_process: Optional[subprocess.Popen] = None
        self._worker_port: int = 18890

        self._task_model: Optional[ModelInfo] = None    # 按需重量模型
        self._task_process: Optional[subprocess.Popen] = None
        self._task_port: int = 18891

        self._lock = threading.Lock()
        self._stats = InferenceStats()

        # 崩溃恢复
        self._crash_count = 0
        self._max_crash_recovery = 3
        self._crash_cooldown = 10  # 秒

        # 查找llama-server可执行文件
        self._llama_server_path = self._find_llama_server()

    def _auto_discover_models(self):
        """自动扫描并配置模型"""
        count, msg = self.config.auto_configure_models()
        if count == 0:
            self._diagnostic_messages.append(msg)
            logger.warning(f"Model auto-discovery: {msg}")
        else:
            logger.info(f"Model auto-discovery: {msg}")

    def _load_model_registry(self):
        """从配置加载模型注册表"""
        models_cfg = self.config.get("models", default={})
        for key in ["worker", "task", "worker_alt"]:
            info = models_cfg.get(key)
            if not isinstance(info, dict):
                continue

            model = ModelInfo(
                name=info.get("name", key),
                path=info.get("path", ""),
                size_gb=info.get("size_gb", 0),
                context_size=info.get("context_size", 4096),
                description=info.get("description", ""),
                role=info.get("role", "worker"),
            )

            # 验证模型文件存在
            if model.path and os.path.exists(model.path):
                self.models[key] = model
                logger.info(f"Registered model [{model.role}]: {model.name} ({model.size_gb}GB)")
            elif model.path:
                logger.warning(f"Model not found: {model.path}")
                self._diagnostic_messages.append(
                    f"模型 '{model.name}' 路径无效: {model.path}"
                )

    def _find_llama_server(self) -> Optional[str]:
        """查找llama-server可执行文件 (无硬编码绝对路径)"""
        search_paths = [
            # 打包后的exe路径
            os.path.join(sys._MEIPASS, "vendor", "llama.cpp", "llama-server.exe") if getattr(sys, 'frozen', False) else None,
            # 开发环境vendor目录
            str(PROJECT_ROOT / "vendor" / "llama.cpp" / "llama-server.exe"),
            # 项目同级vendor
            str(PROJECT_ROOT / "vendor" / "llama-server.exe"),
            # 配置中的路径 (相对路径)
            os.path.join(
                self.config.get("llm", "llama_bin_dir", default="./vendor/llama.cpp"),
                "llama-server.exe"
            ),
        ]

        # 也搜索 PATH
        if sys.platform == "win32":
            search_paths.append("llama-server.exe")

        for path in search_paths:
            if path and os.path.exists(path):
                abs_path = os.path.abspath(path)
                logger.info(f"Found llama-server at: {abs_path}")
                return abs_path

        msg = (
            "llama-server.exe 未找到!\n"
            "请执行以下操作之一:\n"
            "  1. 编译 llama.cpp 并将 llama-server.exe 放到 ./vendor/llama.cpp/ 目录\n"
            "  2. 在 config/default.yaml 中设置 llm.llama_bin_dir\n"
            "  3. 将 llama-server.exe 所在目录加入系统 PATH\n"
            "参考: https://github.com/ggml-org/llama.cpp"
        )
        self._diagnostic_messages.append(msg)
        logger.error(msg)
        return None

    @property
    def is_ready(self) -> bool:
        """检查LLM引擎是否就绪"""
        return (self._llama_server_path is not None and
                len(self.models) > 0)

    @property
    def has_models(self) -> bool:
        """是否有可用模型 (包括fallback模式)"""
        return len(self.models) > 0

    @property
    def is_fallback_mode(self) -> bool:
        """是否处于无模型降级模式"""
        return not self.is_ready

    def get_diagnostic_report(self) -> str:
        """获取启动诊断报告"""
        if not self._diagnostic_messages:
            return "✅ 所有检查通过"

        lines = ["⚠️ MG 启动诊断报告:", "=" * 50]
        for i, msg in enumerate(self._diagnostic_messages, 1):
            lines.append(f"\n{i}. {msg}")
        lines.append("\n" + "=" * 50)
        return "\n".join(lines)

    def start_worker(self, model_key: str = "worker") -> bool:
        """启动Worker模型 (常驻轻量) — 无模型时进入降级模式"""
        with self._lock:
            if self._worker_process is not None:
                logger.info("Worker already running")
                return True

            model = self.models.get(model_key) or self.models.get("worker_alt")
            if not model:
                # 尝试任意可用模型
                if self.models:
                    model = list(self.models.values())[0]
                    logger.info(f"Using {model.name} as worker (fallback)")
                else:
                    # 无模型 — 进入降级模式 (仍可启动, 工具系统可用)
                    logger.warning("No models available — entering fallback mode (tools only, no LLM)")
                    return True

            return self._start_model_server(
                model=model,
                port=self._worker_port,
                role="worker"
            )

    def start_task(self, model_key: str = "task") -> bool:
        """启动Task模型 (按需加载, 重型推理)"""
        with self._lock:
            if self._task_process is not None:
                logger.info("Task model already running")
                return True

            model = self.models.get(model_key)
            if not model:
                logger.error(f"Task model '{model_key}' not found")
                if self._worker_model:
                    logger.info("Falling back to worker model for task")
                    return True
                return False

            return self._start_model_server(
                model=model,
                port=self._task_port,
                role="task"
            )

    def _start_model_server(self, model: ModelInfo, port: int, role: str) -> bool:
        """启动llama-server进程"""
        if not self._llama_server_path:
            logger.error("llama-server not found")
            return False

        # 选择后端
        backend = self.dual_track.select_backend(model.size_gb)
        args = self.dual_track.get_llama_server_args(backend, model.path, port)

        # 构建命令行
        cmd = [self._llama_server_path] + args

        # CPU模式: 添加 --no-warmup 加速启动 (GPU模式保留warmup)
        if backend == ComputeBackend.CPU or not self.dual_track.has_gpu:
            cmd.append("--no-warmup")

        logger.info(f"Starting {role} model: {model.name} on port {port}, backend={backend.value}")
        logger.debug(f"Command: {' '.join(cmd)}")

        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=os.path.dirname(self._llama_server_path),
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )

            # 等待服务器就绪
            if not self._wait_for_server(port, process, timeout=120):
                # 读取错误输出帮助诊断
                stderr_output = ""
                try:
                    stderr_output = process.stderr.read().decode("utf-8", errors="replace")[:500]
                except Exception:
                    pass
                logger.error(f"{role} model failed to start within timeout")
                if stderr_output:
                    logger.error(f"llama-server stderr: {stderr_output}")
                process.terminate()
                return False

            if role == "worker":
                self._worker_process = process
                self._worker_model = model
            else:
                self._task_process = process
                self._task_model = model

            self.dual_track.state.active = True
            self.dual_track.state.backend = backend
            self.dual_track.state.loaded_model = model.name
            self.dual_track.state.started_at = time.time()

            # 重置崩溃计数
            self._crash_count = 0

            logger.info(f"{role} model ready: {model.name} ({backend.value})")
            return True

        except Exception as e:
            logger.error(f"Failed to start {role} model: {e}")
            return False

    def _wait_for_server(self, port: int, process: subprocess.Popen, timeout: int = 120) -> bool:
        """等待llama-server就绪"""
        health_url = f"http://127.0.0.1:{port}/health"
        start_time = time.time()

        while time.time() - start_time < timeout:
            try:
                resp = requests.get(health_url, timeout=2)
                if resp.status_code == 200:
                    return True
            except requests.ConnectionError:
                pass
            except Exception:
                pass

            # 检查进程是否崩溃
            if process and process.poll() is not None:
                stderr = process.stderr.read().decode('utf-8', errors='replace') if process.stderr else ""
                logger.error(f"Server process died: {stderr[-500:]}")
                return False

            time.sleep(1)

        return False

    def _recover_from_crash(self, port: int, role: str) -> bool:
        """崩溃自动恢复"""
        self._crash_count += 1
        if self._crash_count > self._max_crash_recovery:
            logger.error(f"Crash recovery limit reached ({self._max_crash_recovery}), giving up")
            return False

        logger.warning(f"Attempting crash recovery ({self._crash_count}/{self._max_crash_recovery})...")
        time.sleep(self._crash_cooldown)

        # 清理旧进程
        if role == "worker":
            self._stop_process(self._worker_process, "worker")
            self._worker_process = None
            self._worker_model = None
            return self.start_worker()
        else:
            self._stop_process(self._task_process, "task")
            self._task_process = None
            self._task_model = None
            return self.start_task()

    def _check_server_alive(self, port: int, role: str) -> bool:
        """检查服务器是否存活"""
        health_url = f"http://127.0.0.1:{port}/health"
        try:
            resp = requests.get(health_url, timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 512,
        use_task_model: bool = False,
        stream: bool = False,
    ) -> Any:
        """
        Chat completion (OpenAI兼容格式)

        Args:
            messages: [{"role": "user/assistant/system", "content": "..."}, ...]
            temperature: 生成温度
            max_tokens: 最大token数
            use_task_model: 是否使用Task模型(复杂任务)
            stream: 是否流式返回 (True时返回生成器)

        Returns:
            stream=False: OpenAI格式的completion响应 dict
            stream=True: Generator[str] 逐token输出
        """
        # 降级模式: 返回规则引擎回复 (OpenAI格式兼容)
        if self.is_fallback_mode:
            last_user_msg = ""
            for msg in reversed(messages):
                if msg.get("role") == "user":
                    last_user_msg = msg.get("content", "")
                    break

            fallback_content = self._fallback_generate(last_user_msg)

            if stream:
                def _fallback_stream():
                    yield fallback_content
                return _fallback_stream()

            return {
                "choices": [{
                    "message": {"role": "assistant", "content": fallback_content},
                    "finish_reason": "stop",
                    "index": 0,
                }],
                "usage": {"prompt_tokens": 0, "completion_tokens": len(fallback_content), "total_tokens": len(fallback_content)},
                "model": "mg-fallback",
            }

        port = self._task_port if (use_task_model and self._task_model) else self._worker_port
        role = "task" if (use_task_model and self._task_model) else "worker"

        if use_task_model and self._task_model is None:
            logger.info("Auto-starting task model...")
            if not self.start_task():
                logger.warning("Task model unavailable, using worker")
                port = self._worker_port
                role = "worker"

        if self._worker_model is None and self._task_model is None:
            if not self.start_worker():
                raise RuntimeError("No model available - 请检查模型配置")
            port = self._worker_port
            role = "worker"

        # 检查服务器是否存活, 崩溃则自动恢复
        if not self._check_server_alive(port, role):
            logger.warning(f"{role} server not responding, attempting recovery...")
            if not self._recover_from_crash(port, role):
                raise RuntimeError(f"{role} server crashed and recovery failed")
            # 恢复后重新确定端口
            port = self._task_port if (use_task_model and self._task_model) else self._worker_port

        payload = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

        try:
            if stream:
                return self._stream_chat(port, payload)
            else:
                resp = requests.post(
                    f"http://127.0.0.1:{port}/v1/chat/completions",
                    json=payload,
                    timeout=300
                )
                resp.raise_for_status()
                result = resp.json()

                # 更新统计
                usage = result.get("usage", {})
                self._stats.prompt_tokens += usage.get("prompt_tokens", 0)
                self._stats.completion_tokens += usage.get("completion_tokens", 0)
                self.dual_track.state.tokens_generated += usage.get("completion_tokens", 0)

                return result
        except requests.ConnectionError:
            # 尝试崩溃恢复
            if self._recover_from_crash(port, role):
                # 重试一次
                retry_port = self._task_port if (use_task_model and self._task_model) else self._worker_port
                if stream:
                    return self._stream_chat(retry_port, payload)
                resp = requests.post(
                    f"http://127.0.0.1:{retry_port}/v1/chat/completions",
                    json=payload,
                    timeout=300
                )
                resp.raise_for_status()
                return resp.json()
            raise RuntimeError(f"Model server not running on port {port} and recovery failed")
        except Exception as e:
            raise RuntimeError(f"Inference failed: {e}")

    def _stream_chat(self, port: int, payload: dict) -> Generator[str, None, None]:
        """流式chat completion - 真正的逐token SSE流"""
        try:
            resp = requests.post(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                json=payload,
                stream=True,
                timeout=300
            )
            resp.raise_for_status()

            for line in resp.iter_lines():
                if line:
                    line = line.decode('utf-8')
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                self.dual_track.state.tokens_generated += 1
                                yield content
                        except json.JSONDecodeError:
                            continue
        except Exception as e:
            raise RuntimeError(f"Stream inference failed: {e}")

    def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 256,
        use_task_model: bool = False,
    ) -> str:
        """简单文本生成 — 无模型时自动降级为规则引擎"""
        # 降级模式: 规则引擎回复
        if self.is_fallback_mode:
            return self._fallback_generate(prompt)

        messages = [{"role": "user", "content": prompt}]
        result = self.chat(messages, temperature, max_tokens, use_task_model)
        return result.get("choices", [{}])[0].get("message", {}).get("content", "")

    def generate_streaming(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 512,
        use_task_model: bool = False,
    ) -> Generator[str, None, None]:
        """流式文本生成 - 逐token yield, 无模型时降级为一次性输出"""
        if self.is_fallback_mode:
            # 降级模式: 一次性yield整个结果
            result = self._fallback_generate(prompt)
            yield result
            return

        messages = [{"role": "user", "content": prompt}]
        yield from self.chat(messages, temperature, max_tokens, use_task_model, stream=True)

    def stop_worker(self):
        """停止Worker模型"""
        with self._lock:
            self._stop_process(self._worker_process, "worker")
            self._worker_process = None
            self._worker_model = None

    def stop_task(self):
        """停止Task模型"""
        with self._lock:
            self._stop_process(self._task_process, "task")
            self._task_process = None
            self._task_model = None

    def _stop_process(self, process: Optional[subprocess.Popen], name: str):
        """安全停止子进程"""
        if process is None:
            return
        logger.info(f"Stopping {name} model...")
        try:
            process.terminate()
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            logger.warning(f"Force killing {name} model...")
            process.kill()
        except Exception as e:
            logger.error(f"Error stopping {name}: {e}")

    def shutdown(self):
        """关闭所有模型"""
        logger.info("Shutting down LLM Brain...")
        self.stop_worker()
        self.stop_task()
        self.dual_track.state.active = False

    @property
    def stats(self) -> InferenceStats:
        return self._stats

    def _fallback_generate(self, prompt: str) -> str:
        """
        无模型降级生成 — 基于规则的智能回复

        当没有 .gguf 模型文件或 llama-server 时, 提供基础的对话能力:
        1. 识别意图(问候/工具调用/问题/闲聊)
        2. 对工具相关请求引导使用Agent模式
        3. 对问候和闲聊直接回复
        4. 对复杂问题提示需要模型
        """
        prompt_lower = prompt.lower().strip()

        # 1. 问候
        greetings = ["你好", "hello", "hi", "嗨", "早上好", "下午好", "晚上好", "hey"]
        for g in greetings:
            if g in prompt_lower and len(prompt_lower) < 30:
                return "你好! 我是MG (Machine Genius), 本地AI助手。目前处于无模型降级模式, 基础功能仍可使用。输入 /help 查看可用命令, 或告诉我你需要什么帮助。"

        # 2. 工具相关 — 引导到Agent模式
        tool_keywords = ["搜索", "查找", "读取", "查看", "文件", "目录", "搜索文件",
                         "运行", "执行", "时间", "search", "read", "run", "list"]
        for kw in tool_keywords:
            if kw in prompt_lower:
                return (
                    f"我检测到你可能需要使用工具来完成这个请求。"
                    f"虽然当前没有LLM模型, 但MG的工具系统仍然可用。\n\n"
                    f"你可以:\n"
                    f"  1. 切换到Agent模式: /agent\n"
                    f"  2. 直接告诉我要做什么操作, 我会尝试用工具完成\n"
                    f"  3. 安装模型后获得完整AI能力: 将 .gguf 模型放到 ./models/ 目录"
                )

        # 3. 状态查询
        status_keywords = ["状态", "版本", "你是什么", "你是谁", "status", "version", "who"]
        for kw in status_keywords:
            if kw in prompt_lower:
                return (
                    f"MG v3.0.0 - Machine Genius\n"
                    f"模式: 无模型降级模式\n"
                    f"功能: 工具系统 ✅ | DAG引擎 ✅ | 天机OS ✅ | LLM推理 ❌\n"
                    f"输入 /status 查看详细状态"
                )

        # 4. 帮助请求
        help_keywords = ["帮助", "怎么用", "help", "使用说明"]
        for kw in help_keywords:
            if kw in prompt_lower:
                return (
                    "MG使用指南:\n"
                    "  /help  - 查看所有命令\n"
                    "  /status - 查看系统状态\n"
                    "  /agent - 切换到Agent模式(工具调用)\n"
                    "  /dag   - 切换到因果DAG模式\n\n"
                    "要获得完整AI能力, 请将 .gguf 模型文件放到 ./models/ 目录\n"
                    "推荐: Qwen2.5-3B-Instruct Q4 量化 (约2GB)\n"
                    "下载: https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF"
                )

        # 5. 通用回复
        return (
            "当前处于无模型降级模式, 无法进行深度推理和自然语言对话。\n\n"
            "你仍然可以:\n"
            "  • 使用工具: 文件读写、命令执行、搜索等\n"
            "  • 使用 /agent 切换到Agent模式执行任务\n"
            "  • 使用 /dag 开启因果DAG执行\n\n"
            "要启用完整AI能力, 请将 .gguf 模型文件放到 ./models/ 目录。\n"
            f"输入 /help 查看更多命令。"
        )

    def get_status(self) -> dict:
        """获取大脑状态"""
        return {
            "worker_model": self._worker_model.name if self._worker_model else None,
            "task_model": self._task_model.name if self._task_model else None,
            "worker_port": self._worker_port,
            "task_port": self._task_port,
            "llama_server_found": self._llama_server_path is not None,
            "models_registered": len(self.models),
            "crash_count": self._crash_count,
            "stats": {
                "prompt_tokens": self._stats.prompt_tokens,
                "completion_tokens": self._stats.completion_tokens,
                "total_tokens": self._stats.prompt_tokens + self._stats.completion_tokens,
            },
            "dual_track": self.dual_track.get_status(),
        }
