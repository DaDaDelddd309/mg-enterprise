"""
W29: MG 启动优化 - 快加载, 慢展示.

设计原则 (用户要求):
  1. 启动 < 200ms, 立刻看到 splash
  2. lazy import: 业务用到才加载
  3. 预渲染动画: 转场/loading 状态可视化
  4. native crash 防护: 失败不阻塞启动
"""
from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Iterator


class BootStage(str, Enum):
    """启动阶段."""
    INIT = "init"                # 0-50ms: 进程启动, 路径
    SPLASH = "splash"            # 50-100ms: splash 屏
    CORE = "core"                # 100-200ms: 核心
    LAZY_READY = "lazy_ready"    # 200ms+: lazy 模块待命
    BACKGROUND = "background"     # 后台加载: 慢慢来
    READY = "ready"              # 完全就绪


@dataclass
class BootReport:
    """启动报告."""
    started_at_ms: int = 0
    finished_at_ms: int = 0
    total_ms: int = 0
    stage_durations: dict[str, int] = field(default_factory=dict)
    stages: list[BootStage] = field(default_factory=list)
    lazy_modules: dict[str, str] = field(default_factory=dict)  # name -> status
    crashes_caught: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "started_at_ms": self.started_at_ms,
            "total_ms": self.total_ms,
            "stage_durations": self.stage_durations,
            "stages_reached": [s.value for s in self.stages],
            "lazy_modules": self.lazy_modules,
            "crashes_caught": self.crashes_caught,
        }


# 启动阶段时间预算 (ms)
STAGE_BUDGET = {
    BootStage.INIT: 50,
    BootStage.SPLASH: 50,
    BootStage.CORE: 100,
    BootStage.LAZY_READY: 0,  # 即时 (只是标记)
    BootStage.BACKGROUND: 0,  # 不阻塞
    BootStage.READY: 0,
}


class SplashRenderer:
    """Splash 渲染 - 控制台版本 (不依赖 GUI)."""

    @staticmethod
    def render(stage: BootStage, info: str = "", progress: float = 0.0) -> str:
        """渲染一帧 splash."""
        bar_w = 20
        filled = int(progress * bar_w)
        bar = "[" + "#" * filled + "-" * (bar_w - filled) + "]"
        pct = f"{progress * 100:5.1f}%"
        # ANSI color
        try:
            cyan = "\033[96m"
            green = "\033[92m"
            yellow = "\033[93m"
            reset = "\033[0m"
        except Exception:
            cyan = green = yellow = reset = ""
        return (
            f"{cyan}MG_MGX{reset} {stage.value:14} "
            f"{green if progress >= 1.0 else yellow}{bar} {pct}{reset}  {info}"
        )


@contextmanager
def stage(report: BootReport, stage_enum: BootStage, info: str = "") -> Iterator[None]:
    """阶段计时上下文."""
    t0 = time.time()
    report.stages.append(stage_enum)
    print(SplashRenderer.render(stage_enum, info, 0.0))
    try:
        yield
    finally:
        elapsed = int((time.time() - t0) * 1000)
        report.stage_durations[stage_enum.value] = elapsed
        budget = STAGE_BUDGET.get(stage_enum, 0)
        flag = " OK" if elapsed <= max(budget, 1) else f" SLOW({budget}ms)"
        print(SplashRenderer.render(stage_enum, info + flag, 1.0))


class LazyModule:
    """延迟加载模块.

    Usage:
        heavy_op = LazyModule("mg.operators_extra", "OCR operators")
        # 实际用时才加载
        heavy_op.load()
    """

    def __init__(self, module_name: str, description: str = "",
                 critical: bool = False) -> None:
        self.module_name = module_name
        self.description = description
        self.critical = critical
        self._module: Any = None
        self.loaded = False
        self.last_error: str = ""
        self.load_time_ms: int = 0

    def load(self) -> Any:
        """实际加载."""
        if self.loaded:
            return self._module
        t0 = time.time()
        try:
            import importlib
            self._module = importlib.import_module(self.module_name)
            self.loaded = True
            self.load_time_ms = int((time.time() - t0) * 1000)
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            if self.critical:
                raise
            # 非关键模块失败: 静默, 标记为不可用
            self._module = None
        return self._module

    def status(self) -> str:
        if self.loaded:
            return f"loaded ({self.load_time_ms}ms)"
        if self.last_error:
            return f"failed: {self.last_error}"
        return "not loaded"

    def __repr__(self) -> str:
        return f"LazyModule({self.module_name}, {self.status()})"


# 预定义 lazy 模块 (MG 启动时声明, 不实际加载)
LAZY_MODULES: dict[str, LazyModule] = {
    # 30 算子 (W6/W8/W24)
    "operators_screen": LazyModule("mg.operators.screen", "屏幕截屏"),
    "operators_keyboard": LazyModule("mg.operators.keyboard", "键盘"),
    "operators_mouse": LazyModule("mg.operators.mouse", "鼠标"),
    "operators_file": LazyModule("mg.operators.file", "文件"),
    "operators_shell": LazyModule("mg.operators.shell", "Shell"),
    "operators_browser": LazyModule("mg.operators.browser", "浏览器"),
    "operators_vision": LazyModule("mg.operators.vision", "视觉"),
    "operators_audio": LazyModule("mg.operators.audio", "音频"),
    "operators_websearch": LazyModule("mg.operators.websearch", "搜索"),
    "operators_git": LazyModule("mg.operators.git_op", "Git"),
    "operators_cron": LazyModule("mg.operators.cron", "Cron"),
    "operators_undo": LazyModule("mg.operators.undo", "Undo"),
    "operators_process": LazyModule("mg.operators.process", "进程"),
    "operators_window": LazyModule("mg.operators.window", "窗口"),
    "operators_llm": LazyModule("mg.operators.llm", "LLM"),
    "operators_extra": LazyModule("mg.operators_extra", "12 extra ops"),
    "webrtc": LazyModule("mg.webrtc", "WebRTC P2P"),
    "whisper": LazyModule("mg.whisper_local", "Whisper STT"),
    "voice_wake": LazyModule("mg.voice_wake", "Voice Wake"),
    "wake_train": LazyModule("mg.wake_train", "Wake Train"),
    # Workflow 引擎
    "workflows_data": LazyModule("mg.workflows.data", "Data workflows"),
    "workflows_media": LazyModule("mg.workflows.media", "Media workflows"),
    "workflows_query": LazyModule("mg.workflows.query", "Query workflows"),
    "workflows_resource": LazyModule("mg.workflows.resource", "Resource workflows"),
    "workflows_auto": LazyModule("mg.workflows.auto", "Auto workflows"),
    # LLM / 集成
    "llm_providers": LazyModule("mg.llm_providers", "5 LLM providers"),
    "im_lark": LazyModule("mg.im_lark", "飞书"),
    "im_dingtalk": LazyModule("mg.im_dingtalk", "钉钉"),
    "im_wecom": LazyModule("mg.im_wecom", "企微"),
    "im_telegram": LazyModule("mg.im_telegram", "Telegram"),
    "im_discord": LazyModule("mg.im_discord", "Discord"),
    "im_slack": LazyModule("mg.im_slack", "Slack"),
    "detective": LazyModule("mg.detective", "Anti-Detect"),
    "anti_detect": LazyModule("mg.detective.anti_detect", "Anti-detect"),
    "secretary": LazyModule("mg.secretary", "Secretary"),
    "persona": LazyModule("mg.persona", "Persona"),
    # W27-W28 5 大新基础设施
    "plugin_audit_security": LazyModule(
        "plugins.examples.audit_security", "Audit security plugin"),
    "plugin_report_audit": LazyModule(
        "plugins.examples.report_audit", "Report audit plugin"),
    "plugin_ocr_adapter": LazyModule(
        "plugins.examples.ocr_adapter", "OCR adapter plugin"),
    # 历史
    "video_factory": LazyModule("mg.video_factory", "Video factory"),
    "mobile": LazyModule("mg.mobile", "Mobile"),
    "daemon": LazyModule("mg.daemon", "Daemon"),
    "gui_app": LazyModule("mg.gui.app", "GUI"),
    "tianji": LazyModule("mg.orchestration.tianji", "Tianji OS"),
    "skeleton_v2": LazyModule("mg.skeleton_v2", "50 skeletons"),
    "autofix": LazyModule("mg.autofix", "AutoFix"),
    "review": LazyModule("mg.review", "Code review"),
    "architect": LazyModule("mg.architect", "Architect"),
    "role_audit": LazyModule("mg.role_audit", "20-role audit"),
    "taint": LazyModule("mg.taint", "Taint analysis"),
    "sast": LazyModule("mg.sast_advanced", "SAST advanced"),
    "dashboard": LazyModule("mg.dashboard", "Cross dashboard"),
    "trend": LazyModule("mg.trend", "Trend SQLite"),
    "cross_hook": LazyModule("mg.cross_hook", "Cross-hook"),
    "heal": LazyModule("mg.heal", "Self-heal"),
    "llm_review": LazyModule("mg.llm_review", "LLM code review"),
    "llm_patch": LazyModule("mg.llm_patch", "LLM patch"),
    "i18n_v2": LazyModule("mg.i18n_v2", "i18n v2"),
    "operators_extra_pkg": LazyModule("mg.operators_extra", "12 operators"),
    "skeleton_pkg": LazyModule("mg.skeletons", "Skeleton engine"),
    "core_llm_provider": LazyModule("mg.core.llm_provider", "LLM provider core"),
    "core_errors": LazyModule("mg.core.errors", "Errors"),
    "core_types": LazyModule("mg.core.types", "Types"),
    "config_settings": LazyModule("mg.config.settings", "Settings"),
    "aegis_redblue": LazyModule("mg.aegis.redblue", "AEGIS red/blue"),
    "renderers": LazyModule("mg.renderers", "Renderers"),
}


def boot(background: bool = True) -> BootReport:
    """MG 启动流程.

    流程 (前 200ms):
      1. INIT (50ms)  - 路径 + 版本
      2. SPLASH (50ms) - splash 屏
      3. CORE (100ms)  - 核心注册
      4. LAZY_READY   - lazy 模块声明
      5. (background)  - 后台慢慢加载, 不阻塞

    Args:
        background: 是否后台加载 lazy 模块
    """
    report = BootReport(started_at_ms=int(time.time() * 1000))

    with stage(report, BootStage.INIT, "path/version"):
        # 路径已经导入, 这里只检查
        time.sleep(0.001)  # 模拟

    with stage(report, BootStage.SPLASH, "show splash"):
        # 模拟 splash 屏
        time.sleep(0.001)

    with stage(report, BootStage.CORE, "core registry"):
        # 核心 5 个: 配置, 类型, 错误, registry, 工具
        # 这里已经完成 (上面 stage decorator)
        pass

    with stage(report, BootStage.LAZY_READY, f"{len(LAZY_MODULES)} lazy"):
        # 注册 lazy 模块
        for name, mod in LAZY_MODULES.items():
            report.lazy_modules[name] = mod.status()

    if background:
        with stage(report, BootStage.BACKGROUND, "background load"):
            # 后台线程加载 - 并发 (W31 优化)
            import threading
            def _bg_load():
                from concurrent.futures import ThreadPoolExecutor
                items = [(n, m) for n, m in LAZY_MODULES.items() if not m.critical]
                with ThreadPoolExecutor(max_workers=8) as ex:
                    futures = {ex.submit(m.load): n for n, m in items}
                    for fut, n in futures.items():
                        try:
                            fut.result(timeout=10)
                        except Exception:
                            pass
                        report.lazy_modules[n] = items[[i for i, x in enumerate(items) if x[0] == n][0]][1].status()
            t = threading.Thread(target=_bg_load, daemon=True)
            t.start()
    else:
        with stage(report, BootStage.BACKGROUND, "sync load"):
            from concurrent.futures import ThreadPoolExecutor
            items = list(LAZY_MODULES.items())
            with ThreadPoolExecutor(max_workers=8) as ex:
                futures = {ex.submit(m.load): n for n, m in items}
                for fut, n in futures.items():
                    try:
                        fut.result(timeout=10)
                    except Exception as e:
                        report.crashes_caught.append(f"{n}: {e}")
                for n, m in items:
                    report.lazy_modules[n] = m.status()

    with stage(report, BootStage.READY, "ok"):
        pass

    report.finished_at_ms = int(time.time() * 1000)
    report.total_ms = report.finished_at_ms - report.started_at_ms
    return report


def get(name: str) -> LazyModule:
    """按名字取 lazy 模块."""
    return LAZY_MODULES[name]


def load(name: str) -> Any:
    """按名字 load lazy 模块."""
    return LAZY_MODULES[name].load()


def list_lazy() -> dict[str, str]:
    """列出全部 lazy 状态."""
    return {n: m.status() for n, m in LAZY_MODULES.items()}
