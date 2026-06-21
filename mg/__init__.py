"""MG_MGX - 本地优先 Operator-First 智能体生态.

架构层次 (落地版 3 层):
    L1 Operator      - 原子操作员 (鼠标/键盘/截屏/进程/文件/Shell/浏览器/视觉/语音)
    L2 Workflow      - 50+ 单功能 + 33 个 Skeleton 骨架
    L3 Detective     - AntiDetect + 虚拟信号

附加层:
    Secretary       - 异步任务 + 垂直挖掘 + 失败自愈 (调度中枢)
    Persona         - 助手性格渲染

设计原则:
    - 不写无功能代码
    - 不硬编码 (配置驱动)
    - 不空值 (类型明确)
    - 每行嵌入集成逻辑链
    - 对标国际第一梯队
    - 自研,不解剖依赖第三方
    - **快加载慢展示** (W29+): PEP 562 lazy 顶层模块, 启动 < 50ms
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

__version__ = "0.1.0"
__author__ = "He Zong"
__license__ = "MIT"
__status__ = "Phase 0 (Foundation)"

# 项目根路径 (所有相对路径的基准)
from pathlib import Path

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

# 关键目录
LOGS_DIR: Path = PROJECT_ROOT / "logs"
OUTPUTS_DIR: Path = PROJECT_ROOT / "outputs"
CACHE_DIR: Path = PROJECT_ROOT / ".cache"
DATA_DIR: Path = PROJECT_ROOT / "mg" / "data"

# 确保目录存在
for _dir in (LOGS_DIR, OUTPUTS_DIR, CACHE_DIR, DATA_DIR):
    _dir.mkdir(parents=True, exist_ok=True)


def get_version() -> str:
    """返回版本号字符串."""
    return __version__


# ============================================================================
# W30: PEP 562 顶层 lazy 分发
# ============================================================================
# 启动 < 50ms: import mg 只加载元数据 + 路径, 业务模块按需触发
# 用法: import mg; mg.boot  →  自动 import mg.boot (首次触发)
# ============================================================================

# 这些是"立刻可用的轻量 API" (直接在 __init__ 加载, 不走 lazy)
_EAGER = frozenset({
    "PROJECT_ROOT", "LOGS_DIR", "OUTPUTS_DIR", "CACHE_DIR", "DATA_DIR",
    "get_version", "__version__", "__author__", "__license__", "__status__",
})


# 顶层 mg.<submodule> → mg.<submodule> 模块路径映射 (按需触发 import)
_LAZY_TOP_LEVEL: dict[str, str] = {
    # 启动/核心
    "boot": "mg.boot",
    "aegis": "mg.aegis",
    "architect": "mg.architect",
    "autofix": "mg.autofix",
    "core": "mg.core",
    "config": "mg.config",
    "cross_hook": "mg.cross_hook",
    "daemon": "mg.daemon",
    "dashboard": "mg.dashboard",
    "deploy": "mg.deploy",
    "detective": "mg.detective",
    "feedback": "mg.feedback",
    "heal": "mg.heal",
    "hooks": "mg.hooks",
    "i18n": "mg.i18n",
    "i18n_v2": "mg.i18n_v2",
    "interactive": "mg.interactive",
    "llm_patch": "mg.llm_patch",
    "llm_review": "mg.llm_review",
    "mcp": "mg.mcp",
    "metrics": "mg.metrics",
    "mobile": "mg.mobile",
    "orchestration": "mg.orchestration",
    "pairing": "mg.pairing",
    "persona": "mg.persona",
    "plan_mode": "mg.plan_mode",
    "plugin": "mg.plugin",
    "report": "mg.report",
    "review": "mg.review",
    "role_audit": "mg.role_audit",
    "sast_advanced": "mg.sast_advanced",
    "secretary": "mg.secretary",
    "skills": "mg.skills",
    "skeleton_v2": "mg.skeleton_v2",
    "skeletons": "mg.skeletons",
    "sse": "mg.sse",
    "taint": "mg.taint",
    "trend": "mg.trend",
    "ux": "mg.ux",
    "video_factory": "mg.video_factory",
    "voice_wake": "mg.voice_wake",
    "wake_train": "mg.wake_train",
    "webrtc": "mg.webrtc",
    "whisper_local": "mg.whisper_local",
    "workflows": "mg.workflows",
    # Operators
    "operators": "mg.operators",
    "operators_extra": "mg.operators_extra",
    # Adapter / Audit / Judge (W27 5 大新基础设施)
    "adapter": "mg.adapter",
    "audit": "mg.audit",
    "judge": "mg.judge",
    # 平台集成
    "im_lark": "mg.im_lark",
    "im_dingtalk": "mg.im_dingtalk",
    "im_wecom": "mg.im_wecom",
    "im_telegram": "mg.im_telegram",
    "im_discord": "mg.im_discord",
    "im_slack": "mg.im_slack",
    "llm_providers": "mg.llm_providers",
    # 历史
    "cli": "mg.cli",
    "mg_sdk": "mg.mg_sdk",
    "boot_main": "mg.__main__",
    # 渲染/安全/工具
    "renderers": "mg.renderers",
    "bandit": "mg.bandit",
    "trivy": "mg.trivy",
    "utils": "mg.utils",
}


_lazy_cache: dict[str, object] = {}


def __getattr__(name: str) -> object:
    """PEP 562: 顶层 lazy 分发.

    业务代码: import mg; mg.boot.boot() 不再需要先 import mg.boot
    首次访问 mg.<submodule> 时才 import, 缓存到 _lazy_cache.
    """
    if name in _EAGER:
        # 应该已经从模块顶层拿到, 但兜底
        return globals()[name]
    if name in _lazy_cache:
        return _lazy_cache[name]
    target = _LAZY_TOP_LEVEL.get(name)
    if target is None:
        raise AttributeError(f"module 'mg' has no attribute {name!r}")
    import importlib
    mod = importlib.import_module(target)
    _lazy_cache[name] = mod
    # 同时挂到 sys.modules['mg.<name>'] 便于 type 引用
    globals()[name] = mod
    return mod


def __dir__() -> list[str]:
    """支持 dir(mg)."""
    return sorted(set(globals().keys()) | _LAZY_TOP_LEVEL.keys())


__all__ = [
    "__version__",
    "__author__",
    "__license__",
    "__status__",
    "PROJECT_ROOT",
    "LOGS_DIR",
    "OUTPUTS_DIR",
    "CACHE_DIR",
    "DATA_DIR",
    "get_version",
    # Lazy submodule accessors (PEP 562)
    "__getattr__",
    "__dir__",
]
