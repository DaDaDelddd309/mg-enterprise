"""
MG配置管理模块 V3.0
负责加载、验证和管理所有配置
支持: 环境变量替换、模型自动扫描、路径校验
"""
import os
import re
import sys
import glob
import yaml
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("mg.config")

# 默认配置路径优先级
CONFIG_SEARCH_PATHS = [
    "./config/default.yaml",
    "../config/default.yaml",
    os.path.join(os.path.dirname(__file__), "..", "config", "default.yaml"),
    os.path.join(sys._MEIPASS, "config", "default.yaml") if getattr(sys, 'frozen', False) else None,
]

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.absolute()

DEFAULT_CONFIG = {
    "system": {"name": "MG", "version": "3.0.0", "log_level": "INFO", "workspace": "./workspace"},
    "llm": {
        "llama_bin_dir": "./vendor/llama.cpp",
        "cpu": {"threads": 8, "threads_batch": 8, "context_size": 4096, "batch_size": 512},
        "gpu": {"gpu_layers": 99, "context_size": 8192, "batch_size": 1024, "threads": 4},
    },
    "models": {
        "scan_dirs": ["./models", "${MODEL_DIR}"],
    },
    "agent": {"max_iterations": 15, "temperature": 0.7, "top_p": 0.9,
              "react": {"enabled": True, "thought_tag": "思考", "action_tag": "行动",
                        "observation_tag": "观察", "answer_tag": "回答",
                        "parse_retry_count": 2, "history_window": 0}},
    "dual_track": {"auto_select": True, "min_vram_gb": 4.0, "prefer_gpu": True, "switch_cooldown": 30},
    "memory": {"short_term": {"max_turns": 50}, "long_term": {"enabled": True}},
    "security": {"blocked_paths": ["C:\\Windows", "C:\\Program Files"],
                 "sandbox": {"enabled": True, "timeout": 30}},
    "causal_dag": {"enabled": True, "max_attempts": 3,
                   "deviation_threshold": 0.6, "clarify_max_rounds": 3},
    "tianji": {"enabled": True, "default_strategy": "causal_dag",
               "weights": {"task_complexity": 0.35, "tool_availability": 0.25,
                           "model_capability": 0.25, "resource_cost": 0.15}},
    "cloud": {"enabled": False, "provider": "openai", "api_key": "",
              "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
              "delegate_threshold": 0.7},
}


class MGConfig:
    """MG全局配置管理器 V3.0"""

    def __init__(self, config_path: Optional[str] = None):
        self._config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        self._config_path = config_path
        self._load()
        self._resolve_env_vars()
        self._resolve_paths()

    def _find_config(self) -> Optional[str]:
        """查找配置文件"""
        if self._config_path and os.path.exists(self._config_path):
            return self._config_path
        for path in CONFIG_SEARCH_PATHS:
            if path and os.path.exists(path):
                return path
        return None

    def _load(self):
        """加载YAML配置"""
        path = self._find_config()
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    user_config = yaml.safe_load(f)
                if user_config:
                    self._deep_merge(self._config, user_config)
                logger.info(f"Loaded config from {path}")
            except Exception as e:
                logger.warning(f"Failed to load config {path}: {e}, using defaults")
        else:
            logger.info("No config file found, using defaults")

    def _deep_merge(self, base: dict, override: dict):
        """递归合并字典"""
        for key, value in override.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_merge(base[key], value)
            else:
                base[key] = value

    def _resolve_env_vars(self):
        """解析配置中的环境变量 ${VAR_NAME}"""
        self._resolve_env_vars_recursive(self._config)

    def _resolve_env_vars_recursive(self, obj):
        """递归替换环境变量"""
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(value, str):
                    obj[key] = self._expand_env(value)
                elif isinstance(value, (dict, list)):
                    self._resolve_env_vars_recursive(value)
        elif isinstance(obj, list):
            for i, value in enumerate(obj):
                if isinstance(value, str):
                    obj[i] = self._expand_env(value)
                elif isinstance(value, (dict, list)):
                    self._resolve_env_vars_recursive(value)

    @staticmethod
    def _expand_env(value: str) -> str:
        """展开字符串中的 ${VAR} 环境变量"""
        def replacer(match):
            var_name = match.group(1)
            env_val = os.environ.get(var_name, "")
            return env_val
        return re.sub(r'\$\{(\w+)\}', replacer, value)

    def _resolve_paths(self):
        """将相对路径转换为项目根目录下的绝对路径"""
        workspace = self.get("system", "workspace", default="./workspace")
        if not os.path.isabs(workspace):
            self.set("system", "workspace", value=str(PROJECT_ROOT / workspace))

        # 解析日志路径
        log_file = self.get("system", "log_file", default="")
        if log_file and not os.path.isabs(log_file):
            self.set("system", "log_file", value=str(PROJECT_ROOT / log_file))

    def get(self, *keys: str, default=None) -> Any:
        """
        通过路径获取配置值, 如 config.get('llm', 'cpu', 'threads')

        修复: 正确处理 falsy 值 (0, False, "")——只有 None 和 KeyError 时才返回 default
        """
        value = self._config
        for key in keys:
            if isinstance(value, dict):
                if key not in value:
                    return default
                value = value.get(key)
            else:
                return default
        # 关键修复: 只有 value is None 时才用 default, 允许 0/False/"" 通过
        return value if value is not None else default

    def set(self, *keys: str, value: Any):
        """设置配置值 (自动解析环境变量)"""
        target = self._config
        for key in keys[:-1]:
            if key not in target:
                target[key] = {}
            target = target[key]
        # 自动替换环境变量
        if isinstance(value, str):
            value = self._expand_env(value)
        target[keys[-1]] = value

    def scan_model_dirs(self) -> List[Dict[str, Any]]:
        """
        自动扫描模型目录, 发现 .gguf 文件

        Returns:
            [{"name": str, "path": str, "size_gb": float}, ...]
        """
        scan_dirs = self.get("models", "scan_dirs", default=[])
        if isinstance(scan_dirs, str):
            scan_dirs = [scan_dirs]

        discovered = []
        seen_paths = set()

        for scan_dir in scan_dirs:
            if not scan_dir:
                continue

            # 解析相对路径
            if not os.path.isabs(scan_dir):
                scan_dir = str(PROJECT_ROOT / scan_dir)

            if not os.path.isdir(scan_dir):
                logger.debug(f"Model scan dir not found: {scan_dir}")
                continue

            # 递归查找 .gguf 文件
            for gguf_path in glob.glob(os.path.join(scan_dir, "**", "*.gguf"), recursive=True):
                abs_path = os.path.abspath(gguf_path)
                if abs_path in seen_paths:
                    continue
                seen_paths.add(abs_path)

                size_bytes = os.path.getsize(gguf_path)
                size_gb = round(size_bytes / (1024 ** 3), 2)
                name = Path(gguf_path).stem

                discovered.append({
                    "name": name,
                    "path": abs_path,
                    "size_gb": size_gb,
                })
                logger.info(f"Discovered model: {name} ({size_gb}GB) at {abs_path}")

        # 按大小排序（小的优先做 worker）
        discovered.sort(key=lambda m: m["size_gb"])
        return discovered

    def auto_configure_models(self) -> Tuple[int, str]:
        """
        自动配置模型: 如果 models.worker/task 的 path 为空,
        从 scan_dirs 自动选择最合适的模型

        Returns:
            (registered_count, diagnostic_message)
        """
        discovered = self.scan_model_dirs()
        if not discovered:
            msg = (
                "未发现任何 .gguf 模型文件!\n"
                f"已扫描目录: {self.get('models', 'scan_dirs', default=[])}\n"
                "请执行以下操作之一:\n"
                "  1. 下载模型到 ./models/ 目录 (推荐 Qwen2.5-3B-Instruct Q4 量化)\n"
                "  2. 设置环境变量 MODEL_DIR 指向模型目录\n"
                "  3. 在 config/default.yaml 中手动指定模型路径\n"
                "推荐模型: https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF"
            )
            return 0, msg

        registered = 0

        # Worker: 选最小的模型
        worker_path = self.get("models", "worker", "path", default="")
        if not worker_path and discovered:
            smallest = discovered[0]
            self.set("models", "worker", "path", value=smallest["path"])
            self.set("models", "worker", "name", value=smallest["name"])
            self.set("models", "worker", "size_gb", value=smallest["size_gb"])
            registered += 1
            logger.info(f"Auto-configured worker: {smallest['name']} ({smallest['size_gb']}GB)")

        # Task: 选最大的模型 (和 worker 不同的话)
        task_path = self.get("models", "task", "path", default="")
        if not task_path and len(discovered) > 1:
            largest = discovered[-1]
            if largest["path"] != self.get("models", "worker", "path", default=""):
                self.set("models", "task", "path", value=largest["path"])
                self.set("models", "task", "name", value=largest["name"])
                self.set("models", "task", "size_gb", value=largest["size_gb"])
                registered += 1
                logger.info(f"Auto-configured task: {largest['name']} ({largest['size_gb']}GB)")

        # 如果只有一个模型, worker 和 task 用同一个
        if not task_path and len(discovered) == 1:
            only = discovered[0]
            self.set("models", "task", "path", value=only["path"])
            self.set("models", "task", "name", value=only["name"])
            self.set("models", "task", "size_gb", value=only["size_gb"])
            registered += 1
            logger.info(f"Single model mode: {only['name']} serves as both worker and task")

        return registered, f"自动发现 {len(discovered)} 个模型, 已注册 {registered} 个"

    def get_blocked_paths(self) -> List[str]:
        """获取安全禁止路径列表"""
        paths = self.get("security", "blocked_paths", default=[])
        return paths if isinstance(paths, list) else []

    def is_path_blocked(self, path: str) -> bool:
        """检查路径是否在禁止列表中"""
        abs_path = os.path.abspath(path)
        for blocked in self.get_blocked_paths():
            blocked_abs = os.path.abspath(blocked)
            if abs_path.startswith(blocked_abs):
                return True
        return False

    @property
    def config(self) -> Dict[str, Any]:
        return self._config

    def to_dict(self) -> Dict[str, Any]:
        return dict(self._config)


# 全局单例
_config_instance: Optional[MGConfig] = None


def get_config(config_path: Optional[str] = None) -> MGConfig:
    """获取全局配置实例"""
    global _config_instance
    if _config_instance is None:
        _config_instance = MGConfig(config_path)
    return _config_instance
