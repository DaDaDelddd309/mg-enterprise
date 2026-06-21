"""MG TUI - 真 GUI (Textual).

布局:
    ┌────────────────────────────────────────────────────────┐
    │ MG_MGX  v0.1.0  |  UPTIME  00:01:23  |  MEM 234MB     │  <- Header
    ├──────────┬─────────────────────────────────────────────┤
    │ [Tasks]  │                                             │
    │ [Workfl] │          Workspace (working area)           │
    │ [Skel]   │          - Tasks: 真实自然语言任务          │
    │ [Persn]  │          - Workflows: 真执行 + 选中参数面板 │
    │ [Opers]  │          - Skeletons: 真实模板渲染          │
    │ [Detect] │          - Personas: 真实对话               │
    │ [Monit]  │          - Operators: 12 个原子 + status    │
    │ [Histor] │          - Detective: 7 模块 + 真状态        │
    │ [Sett]   │          - History: 真实任务历史            │
    │          │          - Settings: 真实配置                │
    ├──────────┴─────────────────────────────────────────────┤
    │ view: tasks  |  last: --  |  F1 Help  F5 Refresh      │  <- Footer
    └────────────────────────────────────────────────────────┘

设计:
    - 所有功能真实可点 (bind/reactive)
    - 9 视图动态切换
    - 后台 watchdog 1s 刷 header
    - Stream 实时显示执行过程
    - 每个视图 widget 都有真实功能 (不是占位)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import time
import threading
import psutil
import traceback
from datetime import datetime
from typing import Any, Optional

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import (
    Button, Input, Label, ListItem, ListView,
    Markdown, RichLog, Static, DataTable,
)

from mg.utils import (
    safe_str, safe_print, MGConsole, default_console,
    StreamWriter, ProgressState, LiveProgress,
)
from mg.secretary import TaskManager, IntentParser, ProgressChannel, VerticalMiner
from mg.persona.registry import PersonaRegistry
from mg.persona.renderer import PersonaRenderer
from mg.renderers import render
from mg.renderers.markdown_renderer import MarkdownRenderer
from mg.renderers.json_renderer import JSONRenderer


# ==========================================================
# 辅助
# ==========================================================

def _import_workflows() -> None:
    """强制 import 所有 workflow 触发注册 (用真存在的模块)."""
    import mg.workflows.query.weather
    import mg.workflows.query.express
    import mg.workflows.query.stock
    import mg.workflows.query.exchange_rate
    import mg.workflows.query.news
    import mg.workflows.query.ip_whois
    import mg.workflows.query.flight
    import mg.workflows.query.github_repo
    import mg.workflows.resource.wechat_article
    import mg.workflows.resource.wechat_mp_list
    import mg.workflows.resource.douyin
    import mg.workflows.resource.xiaohongshu
    import mg.workflows.resource.bilibili_video
    import mg.workflows.resource.zhihu
    import mg.workflows.resource.douban
    import mg.workflows.resource.douyin_hot
    import mg.workflows.resource.weibo_hot
    import mg.workflows.resource.youtube_subtitle
    import mg.workflows.auto.form_fill
    import mg.workflows.auto.login
    import mg.workflows.auto.web_screenshot
    import mg.workflows.auto.batch_rename
    import mg.workflows.auto.backup
    import mg.workflows.auto.cron
    import mg.workflows.auto.desktop_organize
    import mg.workflows.auto.email_monitor
    import mg.workflows.auto.file_organize
    import mg.workflows.auto.image_compress
    import mg.workflows.auto.screenshot_translate
    import mg.workflows.auto.screen_record_ocr
    import mg.workflows.media.watermark
    import mg.workflows.media.image_unwatermark
    import mg.workflows.media.video_to_audio
    import mg.workflows.media.audio_transcribe
    import mg.workflows.media.video_trim
    import mg.workflows.media.image_ocr
    import mg.workflows.media.pdf_tools
    import mg.workflows.media.ppt_generate
    import mg.workflows.media.text_to_speech
    import mg.workflows.data.csv_stats
    import mg.workflows.data.data_viz
    import mg.workflows.data.csv_merge
    import mg.workflows.data.disk_analyzer
    import mg.workflows.data.duplicate_finder
    import mg.workflows.data.excel_process
    import mg.workflows.data.json_to_table
    import mg.workflows.data.large_file_scanner
    import mg.workflows.data.log_analyzer
    import mg.workflows.data.sqlite_query


def _import_skeletons() -> None:
    """强制 import 所有 skeleton 触发注册 (走 templates 目录)."""
    import mg.skeletons.templates.lifestyle
    import mg.skeletons.templates.work
    import mg.skeletons.templates.creative
    import mg.skeletons.templates.learning
    import mg.skeletons.templates._register


# ==========================================================
# 主应用
# ==========================================================

class MGApp(App):
    """MG_MGX 真 GUI 主应用."""

    CSS = """
    Screen {
        layout: vertical;
        background: $surface;
    }

    #header-bar {
        dock: top;
        height: 3;
        background: $primary;
        color: $text;
        padding: 1;
    }

    #main-area {
        height: 1fr;
        layout: horizontal;
    }

    #sidebar {
        width: 24;
        background: $panel;
        border-right: solid $primary;
    }

    #sidebar > ListView {
        height: 1fr;
    }

    .nav-item {
        padding: 1 2;
    }

    .nav-item-active {
        background: $accent;
        color: $text;
    }

    #workspace {
        width: 1fr;
        padding: 1;
    }

    .workspace-title {
        color: $accent;
        text-style: bold;
        height: 1;
        margin-bottom: 1;
    }

    .section {
        height: auto;
        margin-bottom: 1;
        border: round $primary;
        padding: 1;
    }

    .section-title {
        color: $secondary;
        text-style: bold;
        margin-top: 1;
    }

    Input {
        margin-bottom: 1;
    }

    Button {
        margin-right: 1;
        margin-bottom: 1;
    }

    RichLog {
        height: 1fr;
        border: round $secondary;
        background: $surface-darken-1;
    }

    #status-bar {
        dock: bottom;
        height: 1;
        background: $primary-darken-1;
        color: $text;
        padding: 0 1;
    }

    DataTable {
        height: auto;
        margin-bottom: 1;
    }
    """

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit", show=True),
        Binding("ctrl+r", "refresh", "Refresh", show=True),
        Binding("f1", "help", "Help", show=True),
        Binding("f5", "refresh", "Refresh", show=True),
        Binding("ctrl+1", "view_tasks", "Tasks", show=False),
        Binding("ctrl+2", "view_workflows", "Workflows", show=False),
        Binding("ctrl+3", "view_skeletons", "Skeletons", show=False),
        Binding("ctrl+4", "view_personas", "Personas", show=False),
        Binding("ctrl+5", "view_operators", "Operators", show=False),
        Binding("ctrl+6", "view_detective", "Detective", show=False),
        Binding("ctrl+7", "view_monitor", "Monitor", show=False),
        Binding("ctrl+8", "view_history", "History", show=False),
        Binding("ctrl+9", "view_settings", "Settings", show=False),
    ]

    TITLE = "MG_MGX"
    SUB_TITLE = "Operator-First AI OS"

    current_view: reactive[str] = reactive("tasks")
    status_text: reactive[str] = reactive("READY")
    last_action: reactive[str] = reactive("--")
    started_at: float = time.time()
    tick_count: int = 0
    view_seq: int = 0

    def __init__(self) -> None:
        super().__init__()
        from mg.config import get_settings
        from mg.workflows.registry import WorkflowRegistry
        from mg.persona.classic import (
            WarmSeniorPersona, ProGuidePersona, TechGeekPersona, FoodiePersona,
            TravelExpertPersona, FitnessCoachPersona, CodeMentorPersona,
            CreativeWriterPersona, BusinessAnalystPersona, SarcasticDevPersona,
        )
        self.cfg = get_settings()
        self.mg_console = MGConsole(force_ascii=True, width=100)
        self.task_manager = TaskManager()
        self.workflow_registry = WorkflowRegistry()
        self.intent_parser = IntentParser()
        self.vertical_miner = VerticalMiner()
        self.progress = ProgressChannel()
        self.persona_registry = PersonaRegistry()
        # 注册所有 persona
        for cls in [
            WarmSeniorPersona, ProGuidePersona, TechGeekPersona, FoodiePersona,
            TravelExpertPersona, FitnessCoachPersona, CodeMentorPersona,
            CreativeWriterPersona, BusinessAnalystPersona, SarcasticDevPersona,
        ]:
            try:
                self.persona_registry.register(cls())
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        # persona_renderer 后面按 persona 单独 new
        self._renderer_cache: dict[str, Any] = {}

        # 测试: 预热 renderer cache
        for pname, persona in self.persona_registry.list_all().items():
            try:
                self._renderer_cache[pname] = PersonaRenderer(persona)
            except Exception:
                self._renderer_cache[pname] = None

        # 强制 import 触发所有 workflow + skeleton 注册
        try:
            _import_workflows()
        except Exception as e:
            safe_print(f"[import workflow] {e}")
        try:
            _import_skeletons()
        except Exception as e:
            safe_print(f"[import skeleton] {e}")

        # 缓存
        self._wf_cache: dict[str, type] = dict(self.workflow_registry.list_all())

    # ==================================================
    # 布局
    # ==================================================

    def compose(self) -> ComposeResult:
        yield Static(
            f"MG_MGX  v0.1.0  |  UPTIME 00:00:00  |  loading...",
            id="header-bar",
        )
        with Horizontal(id="main-area"):
            with Vertical(id="sidebar"):
                yield Static("  MG Navigation", classes="section-title")
                yield ListView(
                    ListItem(Label("[1] Tasks"), id="nav-tasks"),
                    ListItem(Label("[2] Workflows"), id="nav-workflows"),
                    ListItem(Label("[3] Skeletons"), id="nav-skeletons"),
                    ListItem(Label("[4] Personas"), id="nav-personas"),
                    ListItem(Label("[5] Operators"), id="nav-operators"),
                    ListItem(Label("[6] Detective"), id="nav-detective"),
                    ListItem(Label("[7] Monitor"), id="nav-monitor"),
                    ListItem(Label("[8] History"), id="nav-history"),
                    ListItem(Label("[9] Settings"), id="nav-settings"),
                    id="nav-list",
                )
            with VerticalScroll(id="workspace"):
                yield Static("Tasks", classes="workspace-title", id="ws-title")
                yield Container(id="ws-content")
        yield Static(
            f"READY  |  last: --  |  F1 Help  F5 Refresh  |  Ctrl+1..9 切换  |  Ctrl+Q 退出",
            id="status-bar",
        )

    def on_mount(self) -> None:
        self.set_interval(1.0, self._refresh_header)
        self.set_interval(0.5, self._refresh_workspace)
        self._load_view("tasks")
        nav = self.query_one("#nav-list", ListView)
        nav.index = 0

    # ==================================================
    # 后台刷新
    # ==================================================

    def _refresh_header(self) -> None:
        self.tick_count += 1
        elapsed = int(time.time() - self.started_at)
        hh = elapsed // 3600
        mm = (elapsed % 3600) // 60
        ss = elapsed % 60
        proc = psutil.Process()
        mem_mb = proc.memory_info().rss / 1024 / 1024
        cpu = proc.cpu_percent(interval=0.05)
        try:
            sys_cpu = psutil.cpu_percent(interval=None)
        except Exception:
            sys_cpu = 0
        try:
            header = self.query_one("#header-bar", Static)
            header.update(
                f"MG_MGX  v0.1.0  |  UPTIME {hh:02d}:{mm:02d}:{ss:02d}  |  "
                f"PROC {mem_mb:.0f}MB CPU{cpu:.0f}%  |  SYS CPU {sys_cpu:.0f}%  |  "
                f"view={self.current_view}"
            )
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    def _refresh_workspace(self) -> None:
        if self.current_view == "monitor":
            self._load_view("monitor", refresh=True)
        elif self.current_view == "operators":
            self._load_view("operators", refresh=True)
        elif self.current_view == "detective":
            self._load_view("detective", refresh=True)

    # ==================================================
    # 导航
    # ==================================================

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        item_id = event.item.id or ""
        if item_id.startswith("nav-"):
            view = item_id.replace("nav-", "")
            self._load_view(view)

    def _load_view(self, view: str, refresh: bool = False) -> None:
        self.current_view = view
        self.view_seq += 1
        title = self.query_one("#ws-title", Static)
        title_map = {
            "tasks": "Tasks (自然语言任务执行)",
            "workflows": "Workflows (执行 + 选中参数面板)",
            "skeletons": "Skeletons (真实模板渲染)",
            "personas": "Personas (真实对话 + 性格渲染)",
            "operators": "Operators (12 个原子 + 真实状态)",
            "detective": "Detective (7 模块 + 真实状态)",
            "monitor": "Monitor (实时监控)",
            "history": "History (历史任务)",
            "settings": "Settings (设置)",
        }
        title.update(title_map.get(view, view))
        content = self.query_one("#ws-content", Container)
        for child in list(content.children):
            try:
                child.id = None
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
            child.remove()
        content.remove_children()
        renderer = getattr(self, f"_view_{view}", None)
        if renderer:
            try:
                renderer(content, refresh=refresh)
            except Exception as e:
                tb = traceback.format_exc()
                content.mount(Static(f"[view error] {view}: {e}", classes="section"))
                content.mount(Static(tb[:500]))
        try:
            status = self.query_one("#status-bar", Static)
            status.update(
                f"view: {view}  |  last: {self.last_action}  |  "
                f"F1 Help  F5 Refresh  |  Ctrl+1..9 切换  |  Ctrl+Q 退出"
            )
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    # ==================================================
    # 视图 1: Tasks - 真实端到端
    # ==================================================

    def _view_tasks(self, container: Container, refresh: bool = False) -> None:
        prefix = f"v-tasks-{self.view_seq}-"
        container.mount(Static("提交自然语言任务, MG 会自动解析意图 + 路由 workflow + 执行 (端到端真实)", classes="section"))
        container.mount(Input(placeholder="例如: 北京今天天气怎么样?", id=f"{prefix}input"))
        container.mount(Button("Submit", id=f"{prefix}submit", variant="primary"))
        container.mount(Button("Clear", id=f"{prefix}clear", variant="default"))
        container.mount(Static("Execution Log (Stream 实时):", classes="section-title"))
        log = RichLog(id=f"{prefix}log", highlight=True, markup=True, wrap=True)
        container.mount(log)
        # 写一条欢迎
        log.write("[bold magenta]MG_MGX 真 GUI[/bold magenta] - 输入任务, 回车或点 Submit")
        log.write(f"[dim]已注册 workflow: {len(self.workflow_registry.list_all())} 个[/dim]")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id.endswith("-submit"):
            self._submit_task()
        elif btn_id.endswith("-clear"):
            for w in self.query(RichLog):
                try:
                    w.clear()
                except Exception:
                    get_logger(__name__).debug("swallowed", exc_info=True)
                break
        elif btn_id.startswith("btn-wf-"):
            wf_name = btn_id.replace("btn-wf-", "")
            self._execute_workflow(wf_name)
        elif btn_id.startswith("btn-persona-"):
            persona_name = btn_id.replace("btn-persona-", "")
            self._test_persona(persona_name)
        elif btn_id.startswith("btn-skel-"):
            skel_name = btn_id.replace("btn-skel-", "")
            self._run_skeleton(skel_name)
        elif btn_id.startswith("btn-wf-detail-"):
            wf_name = btn_id.replace("btn-wf-detail-", "")
            self._show_workflow_detail(wf_name)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id and (
            event.input.id.startswith("v-tasks-")
            or event.input.id.startswith("v-personas-")
            or event.input.id.startswith("v-skel-")
        ):
            if event.input.id.startswith("v-tasks-"):
                self._submit_task()
            elif event.input.id.startswith("v-personas-"):
                self._test_persona(None)
            elif event.input.id.startswith("v-skel-"):
                self._run_skeleton(None)

    def _get_tasks_log(self) -> Optional[RichLog]:
        for w in self.query(RichLog):
            if w.id and w.id.startswith("v-tasks-"):
                return w
        return None

    def _get_tasks_input(self) -> Optional[Input]:
        for w in self.query(Input):
            if w.id and w.id.startswith("v-tasks-"):
                return w
        return None

    def _submit_task(self) -> None:
        try:
            inp = self._get_tasks_input()
            log = self._get_tasks_log()
            if inp is None or log is None:
                return
            query = inp.value.strip()
            if not query:
                log.write("[yellow]    (empty input)[/yellow]")
                return
            log.write(f"[bold cyan]>>> User:[/] {query}")
            intent = self.intent_parser.parse(query)
            log.write(f"[dim]    intent: {intent.category} (conf={intent.confidence:.2f})[/]")
            log.write(f"[dim]    action: {intent.action}[/]")
            log.write(f"[dim]    keywords: {intent.matched_keywords[:5]}[/]")
            log.write(f"[dim]    inputs: {intent.inputs}[/]")
            # 路由
            wf_class = self.workflow_registry.get(intent.action) if intent.action else None
            if wf_class is None:
                wfs_all = self.workflow_registry.list_all()
                for name, cls in wfs_all.items():
                    if intent.category in getattr(cls, "tags", []) or intent.action in name:
                        wf_class = cls
                        break
            if wf_class is None:
                log.write(f"[bold red]    no workflow matched for action={intent.action}[/bold red]")
                self.last_action = "task: no workflow"
                return
            log.write(f"[green]    routed: {wf_class.name} ({wf_class.__name__})[/green]")
            # 真执行: instance().execute(inputs)
            def _run() -> None:
                try:
                    t0 = time.time()
                    inst = wf_class()
                    # 用 intent.inputs 当默认参数
                    inputs = dict(intent.inputs or {})
                    result = inst.run(inputs)
                    dt = (time.time() - t0) * 1000
                    self.call_from_thread(self._log_result, log, wf_class.name, result, dt)
                except Exception as e:
                    tb = traceback.format_exc()[:300]
                    self.call_from_thread(self._log_error, log, f"{e}\n{tb}")
            threading.Thread(target=_run, daemon=True).start()
            self.last_action = f"task: {wf_class.name}"
        except Exception as e:
            safe_print(f"[submit error] {e}")

    def _log_result(self, log: RichLog, wf_name: str, result: Any, dt_ms: float) -> None:
        log.write(f"[bold green]<<< Workflow:[/] {wf_name} [OK] {dt_ms:.0f}ms")
        try:
            # 真实显示 outputs (不是 data)
            if hasattr(result, "outputs") and result.outputs:
                out_str = safe_str(str(result.outputs)[:600])
                log.write(f"[green]    outputs: {out_str}[/green]")
            elif hasattr(result, "data") and result.data:
                out_str = safe_str(str(result.data)[:600])
                log.write(f"[green]    data: {out_str}[/green]")
            else:
                out_str = safe_str(str(result)[:600])
                log.write(f"[green]    result: {out_str}[/green]")
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    def _log_error(self, log: RichLog, err: str) -> None:
        log.write(f"[bold red]<<< Error:[/] {safe_str(err)}")

    # ==================================================
    # 视图 2: Workflows - 真执行 + 选中详情
    # ==================================================

    def _view_workflows(self, container: Container, refresh: bool = False) -> None:
        wfs_dict = self.workflow_registry.list_all()
        container.mount(Static(f"已注册 {len(wfs_dict)} 个 workflow (点 Run 真正执行, 点 Detail 看参数 schema)", classes="section"))
        # 分类
        by_cat: dict[str, list[tuple[str, type]]] = {}
        for name, cls in wfs_dict.items():
            cat = getattr(cls, "category", "general") or "general"
            by_cat.setdefault(cat, []).append((name, cls))
        for cat in sorted(by_cat.keys()):
            wfs = by_cat[cat]
            container.mount(Static(f"--- [{cat}]  ({len(wfs)}) ---", classes="section-title"))
            for name, cls in wfs[:6]:
                desc = getattr(cls, "description", "")[:50] if hasattr(cls, "description") else ""
                container.mount(Static(f"  {name}: {desc}"))
                container.mount(Button(f"    Run {name}", id=f"btn-wf-{name}", variant="primary"))
                container.mount(Button(f"    Detail {name}", id=f"btn-wf-detail-{name}", variant="default"))
            if len(wfs) > 6:
                container.mount(Static(f"    ... 还有 {len(wfs) - 6} 个"))

    def _show_workflow_detail(self, wf_name: str) -> None:
        """显示 workflow 详细参数 (input_schema 字段 + 默认值)."""
        try:
            from textual.screen import ModalScreen
            wf_class = self.workflow_registry.get(wf_name)
            if wf_class is None:
                self.notify(f"{wf_name} not found", severity="warning")
                return
            schema = getattr(wf_class, "input_schema", None)
            lines = [f"Workflow: {wf_name}", f"Class: {wf_class.__name__}"]
            if hasattr(wf_class, "description"):
                lines.append(f"Description: {wf_class.description}")
            if hasattr(wf_class, "version"):
                lines.append(f"Version: {wf_class.version}")
            if hasattr(wf_class, "category"):
                lines.append(f"Category: {wf_class.category}")
            if hasattr(wf_class, "cache_ttl"):
                lines.append(f"Cache TTL: {wf_class.cache_ttl}s")
            if schema is not None and hasattr(schema, "model_fields"):
                lines.append("Input Schema:")
                for fname, finfo in schema.model_fields.items():
                    default = finfo.default if finfo.default is not None else "(required)"
                    desc = finfo.description or ""
                    lines.append(f"  {fname}: {default}  {desc}")
            self.notify("\n".join(lines)[:500], title=f"{wf_name} detail", severity="information")
        except Exception as e:
            self.notify(f"detail failed: {e}", severity="error")

    def _execute_workflow(self, wf_name: str) -> None:
        """真执行 workflow, 走 RichLog."""
        # 切到 tasks 视图让 log 可见
        if self.current_view != "tasks":
            self._load_view("tasks")
        log = self._get_tasks_log()
        if log is None:
            self._load_view("tasks")
            log = self._get_tasks_log()
        if log is None:
            return
        log.write(f"[bold cyan]>>> Run workflow:[/] {wf_name}")

        def _run() -> None:
            try:
                wf_class = self.workflow_registry.get(wf_name)
                if wf_class is None:
                    self.call_from_thread(self._log_error, log, f"{wf_name} not in registry")
                    return
                # 构造默认 input
                schema = getattr(wf_class, "input_schema", None)
                inputs: dict[str, Any] = {}
                if schema is not None and hasattr(schema, "model_fields"):
                    for fname, finfo in schema.model_fields.items():
                        if finfo.default is not None:
                            inputs[fname] = finfo.default
                        elif fname in ("city", "text", "url", "query"):
                            inputs[fname] = "北京"  # 兜底
                t0 = time.time()
                inst = wf_class()
                result = inst.run(inputs)
                dt = (time.time() - t0) * 1000
                self.call_from_thread(self._log_result, log, wf_name, result, dt)
            except Exception as e:
                tb = traceback.format_exc()[:300]
                self.call_from_thread(self._log_error, log, f"{e}\n{tb}")
        threading.Thread(target=_run, daemon=True).start()
        self.last_action = f"wf: {wf_name}"

    # ==================================================
    # 视图 3: Skeletons - 真实模板渲染
    # ==================================================

    def _view_skeletons(self, container: Container, refresh: bool = False) -> None:
        from mg.skeletons.registry import SkeletonRegistry
        from mg.skeletons.engine import SkeletonEngine
        reg = SkeletonRegistry()
        eng = SkeletonEngine()
        skels_dict = reg.list_all()
        # 引擎层
        try:
            eng_skels = eng.list_skeletons() if hasattr(eng, "list_skeletons") else []
        except Exception:
            eng_skels = []
        all_skels = list(skels_dict.values()) if skels_dict else eng_skels
        container.mount(Static(f"已注册 {len(all_skels)} 个 skeleton (点 Run 真渲染模板)", classes="section"))
        prefix = f"v-skel-{self.view_seq}-"
        container.mount(Input(placeholder="skeleton 的 query input (e.g. 北京旅游)", id=f"{prefix}input"))
        for s in all_skels[:15]:
            name = getattr(s, "name", str(s))
            desc = getattr(s, "description", "")[:60] if hasattr(s, "description") else ""
            container.mount(Static(f"  {name}: {desc}"))
            container.mount(Button(f"    Run {name}", id=f"btn-skel-{name}", variant="primary"))
        container.mount(Static("Render Output:", classes="section-title"))
        log = RichLog(id=f"{prefix}log", highlight=True, markup=True, wrap=True)
        container.mount(log)

    def _run_skeleton(self, skel_name: Optional[str] = None) -> None:
        """真渲染 skeleton 模板."""
        from mg.skeletons.registry import SkeletonRegistry
        from mg.skeletons.engine import SkeletonEngine
        # 找当前 skeleton log
        log = None
        for w in self.query(RichLog):
            if w.id and w.id.startswith("v-skel-"):
                log = w
                break
        if log is None:
            return
        # 拿 input
        inp_widget = None
        for w in self.query(Input):
            if w.id and w.id.startswith("v-skel-"):
                inp_widget = w
                break
        user_input = inp_widget.value.strip() if inp_widget else ""
        if not user_input:
            user_input = "默认 query"

        reg = SkeletonRegistry()
        eng = SkeletonEngine()
        all_skels = list(reg.list_all().values()) if reg.list_all() else (
            eng.list_skeletons() if hasattr(eng, "list_skeletons") else []
        )
        # 找 skel
        target = None
        if skel_name:
            for s in all_skels:
                if getattr(s, "name", "") == skel_name:
                    target = s
                    break
        if target is None and all_skels:
            target = all_skels[0]
        if target is None:
            log.write("[red]no skeleton found[/red]")
            return

        log.write(f"[bold cyan]>>> Render skeleton:[/] {target.name} (input='{user_input}')")
        try:
            # 引擎真渲染
            result = eng.execute(target, {"query": user_input, "input": user_input})
            log.write(f"[green]<<< OK (mock LLM)[/green]")
            if isinstance(result, dict):
                for k, v in list(result.items())[:5]:
                    s = safe_str(str(v)[:300])
                    log.write(f"[green]    {k}: {s}[/green]")
            else:
                log.write(f"[green]    {safe_str(str(result)[:500])}[/green]")
            self.last_action = f"skel: {target.name}"
        except Exception as e:
            tb = traceback.format_exc()[:200]
            log.write(f"[bold red]<<< Error:[/] {e}\n{tb}")
            self.last_action = f"skel err: {target.name}"

    # ==================================================
    # 视图 4: Personas - 真实对话 + 性格渲染
    # ==================================================

    def _view_personas(self, container: Container, refresh: bool = False) -> None:
        personas_dict = self.persona_registry.list_all()
        personas = list(personas_dict.values())
        prefix = f"v-personas-{self.view_seq}-"
        container.mount(Static(f"已注册 {len(personas)} 个 persona (点按钮真调用 persona + renderer)", classes="section"))
        for p in personas[:10]:
            name = getattr(p, "name", "?")
            display = getattr(p, "display_name", name)
            desc = getattr(p, "description", "")[:60]
            container.mount(Static(f"  [{name}] {display}: {desc}"))
            container.mount(Button(f"    Ask {name}", id=f"btn-persona-{name}", variant="primary"))
        container.mount(Input(placeholder="问 persona (例如: 介绍北京天气)", id=f"{prefix}input"))
        container.mount(Static("Conversation:", classes="section-title"))
        log = RichLog(id=f"{prefix}log", highlight=True, markup=True, wrap=True)
        container.mount(log)

    def _test_persona(self, persona_name: Optional[str] = None) -> None:
        """真调用 persona + renderer."""
        # 找 log
        log = None
        for w in self.query(RichLog):
            if w.id and w.id.startswith("v-personas-"):
                log = w
                break
        if log is None:
            return
        # 拿 input
        inp_widget = None
        for w in self.query(Input):
            if w.id and w.id.startswith("v-personas-"):
                inp_widget = w
                break
        user_msg = inp_widget.value.strip() if inp_widget else ""
        if not user_msg:
            user_msg = "你好, 介绍下你自己"

        personas_dict = self.persona_registry.list_all()
        personas = list(personas_dict.values())
        if not personas:
            log.write("[red]no persona registered[/red]")
            return
        target = None
        if persona_name:
            target = personas_dict.get(persona_name)
        if target is None:
            target = personas[0]

        log.write(f"[bold cyan]>>> User:[/] {user_msg}")
        log.write(f"[dim]    persona: {target.name}[/dim]")
        try:
            # 缓存 renderer
            from mg.persona.renderer import PersonaRenderer
            if target.name not in self._renderer_cache:
                try:
                    self._renderer_cache[target.name] = PersonaRenderer(target)
                except Exception:
                    self._renderer_cache[target.name] = None
            renderer = self._renderer_cache.get(target.name)
            if renderer is not None:
                # 真调用 persona + renderer
                response = renderer.render(user_msg)
            elif hasattr(target, "format_response"):
                # 退化: 用 format_response
                response = target.format_response(user_msg)
            else:
                # 兜底: system_prompt + 用户消息
                response = f"[{target.name}]\n{target.system_prompt if hasattr(target, 'system_prompt') else ''}\n\nUser: {user_msg}"
            log.write(f"[bold magenta]<<< {target.name}:[/] {safe_str(response)[:1000]}")
            self.last_action = f"persona: {target.name}"
        except Exception as e:
            tb = traceback.format_exc()[:200]
            log.write(f"[bold red]<<< Error:[/] {e}\n{tb}")
            self.last_action = f"persona err: {target.name}"

    # ==================================================
    # 视图 5: Operators - 12 个原子 + 真实状态
    # ==================================================

    def _view_operators(self, container: Container, refresh: bool = False) -> None:
        from mg.operators import OperatorRegistry
        reg = OperatorRegistry()
        ops_list = reg.list_all()
        container.mount(Static(f"已注册 {len(ops_list)} 个 operator (真状态 = 能否 instantiate)", classes="section"))
        # 状态检查
        ok = 0
        fail = 0
        for op_name in ops_list:
            try:
                inst = reg.get(op_name) if hasattr(reg, "get") else None
                if inst is None:
                    raise ValueError(f"None instance for {op_name}")
                cls_name = type(inst).__name__
                container.mount(Static(f"  [OK] {op_name} -> {cls_name}"))
                ok += 1
            except Exception as e:
                container.mount(Static(f"  [FAIL] {op_name}: {e}"))
                fail += 1
        container.mount(Static(f"--- total OK={ok}, FAIL={fail} ---", classes="section-title"))

    # ==================================================
    # 视图 6: Detective - 7 模块 + 真实调用状态
    # ==================================================

    def _view_detective(self, container: Container, refresh: bool = False) -> None:
        container.mount(Static("Detective 7 大反爬模块 (真调用方法验证 alive)", classes="section"))
        # 1. FingerprintManager
        try:
            from mg.detective import FingerprintManager
            fm = FingerprintManager()
            profiles = fm.list() if hasattr(fm, "list") else fm.profiles
            n = len(profiles) if profiles else 0
            # 试 get_random 真调用
            p = fm.get_random() if hasattr(fm, "get_random") else None
            ua_len = len(p.user_agent) if p and hasattr(p, "user_agent") else 0
            container.mount(Static(f"  [OK] FingerprintManager: {n} profiles, get_random ua_len={ua_len}"))
        except Exception as e:
            container.mount(Static(f"  [ERR] FingerprintManager: {e}"))
        # 2. VirtualSignalSimulator
        try:
            from mg.detective import VirtualSignalSimulator
            vs = VirtualSignalSimulator()
            methods = [m for m in dir(vs) if not m.startswith("_")]
            bezier = hasattr(vs, "bezier_path") or hasattr(vs, "mouse_path") or "bezier" in str(methods).lower()
            container.mount(Static(f"  [OK] VirtualSignalSimulator: {len(methods)} methods, bezier={bezier}"))
        except Exception as e:
            container.mount(Static(f"  [ERR] VirtualSignalSimulator: {e}"))
        # 3. CaptchaSolver
        try:
            from mg.detective import CaptchaSolver
            cs = CaptchaSolver()
            methods = [m for m in dir(cs) if not m.startswith("_")]
            has_solve = any("solve" in m for m in methods)
            container.mount(Static(f"  [OK] CaptchaSolver: {len(methods)} methods, solve={has_solve}"))
        except Exception as e:
            container.mount(Static(f"  [ERR] CaptchaSolver: {e}"))
        # 4. ProxyPool
        try:
            from mg.detective import ProxyPool
            pp = ProxyPool()
            count = pp.count() if hasattr(pp, "count") else 0
            container.mount(Static(f"  [OK] ProxyPool: {count} proxies (待注入)"))
        except Exception as e:
            container.mount(Static(f"  [ERR] ProxyPool: {e}"))
        # 5. AntiDetectEngine
        try:
            from mg.detective import AntiDetectEngine
            ad = AntiDetectEngine()
            rules = len(ad.rules) if hasattr(ad, "rules") else 0
            container.mount(Static(f"  [OK] AntiDetectEngine: {rules} rules"))
        except Exception as e:
            container.mount(Static(f"  [ERR] AntiDetectEngine: {e}"))
        # 6. WechatStealth
        try:
            from mg.detective import WechatStealth
            ws = WechatStealth()
            methods = [m for m in dir(ws) if not m.startswith("_")]
            container.mount(Static(f"  [OK] WechatStealth: {len(methods)} methods"))
        except Exception as e:
            container.mount(Static(f"  [ERR] WechatStealth: {e}"))
        # 7. BaseDetective (instance)
        try:
            from mg.detective import BaseDetective
            bd = BaseDetective()
            container.mount(Static(f"  [OK] BaseDetective: {type(bd).__name__}"))
        except Exception as e:
            container.mount(Static(f"  [ERR] BaseDetective: {e}"))

    # ==================================================
    # 视图 7: Monitor
    # ==================================================

    def _view_monitor(self, container: Container, refresh: bool = False) -> None:
        proc = psutil.Process()
        container.mount(Static("System", classes="section-title"))
        container.mount(Static(f"  CPU%: {psutil.cpu_percent(interval=0):.1f}"))
        container.mount(Static(f"  MEM total: {psutil.virtual_memory().total / 1024 / 1024 / 1024:.1f} GB"))
        container.mount(Static(f"  MEM used%: {psutil.virtual_memory().percent:.1f}"))
        try:
            container.mount(Static(f"  Disk C: {psutil.disk_usage('C:').percent:.0f}%"))
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        try:
            container.mount(Static(f"  Disk D: {psutil.disk_usage('D:').percent:.0f}%"))
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        container.mount(Static("Process", classes="section-title"))
        mem_mb = proc.memory_info().rss / 1024 / 1024
        container.mount(Static(f"  PID: {proc.pid}"))
        container.mount(Static(f"  MEM: {mem_mb:.0f} MB"))
        container.mount(Static(f"  Threads: {proc.num_threads()}"))
        container.mount(Static("MG Internals", classes="section-title"))
        container.mount(Static(f"  Workflows: {len(self.workflow_registry.list_all())}"))
        try:
            from mg.operators import OperatorRegistry
            reg = OperatorRegistry()
            container.mount(Static(f"  Operators: {len(reg.list_all())}"))
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        try:
            from mg.skeletons.registry import SkeletonRegistry
            r = SkeletonRegistry()
            container.mount(Static(f"  Skeletons: {len(r.list_all())}"))
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        container.mount(Static(f"  Persona's: {len(self.persona_registry.list_all())}"))
        container.mount(Static(f"  Ticks: {self.tick_count}"))
        try:
            from mg.workflows.cache import WorkflowCache
            cache = WorkflowCache()
            stats = cache.stats() if hasattr(cache, "stats") else {}
            container.mount(Static(f"  Workflow Cache: {stats}"))
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    # ==================================================
    # 视图 8: History
    # ==================================================

    def _view_history(self, container: Container, refresh: bool = False) -> None:
        tasks = self.task_manager.list_recent(limit=20)
        container.mount(Static(f"最近 {len(tasks)} 个任务 (从 JSONL 真实持久化文件读)", classes="section"))
        for t in tasks:
            if isinstance(t, dict):
                tid = t.get("id", "?")[:8]
                name = t.get("name", t.get("workflow", "?"))
                state = t.get("state", t.get("status", "?"))
                duration = t.get("duration_ms", 0)
            else:
                tid = getattr(t, "id", "?")[:8] if hasattr(t, "id") else "?"
                name = getattr(t, "name", getattr(t, "workflow", "?"))
                state = getattr(t, "state", "?")
                duration = getattr(t, "duration_ms", 0)
            status_icon = {
                "success": "[OK]",
                "failed": "[FAIL]",
                "running": "[RUN]",
                "pending": "[--]",
                "completed": "[OK]",
            }.get(str(state), "[?]")
            container.mount(Static(
                f"  {status_icon} {tid} {name} ({duration}ms)"
            ))
        if not tasks:
            container.mount(Static("  (no tasks yet - 去 Tasks 视图提交一个)"))

    # ==================================================
    # 视图 9: Settings
    # ==================================================

    def _view_settings(self, container: Container, refresh: bool = False) -> None:
        container.mount(Static("MG 配置 (只读)", classes="section"))
        container.mount(Static(f"  environment: {self.cfg.environment}"))
        container.mount(Static(f"  debug: {self.cfg.debug}"))
        container.mount(Static(f"  locale: {self.cfg.locale}"))
        container.mount(Static(f"  log_level: {self.cfg.log.level}"))
        container.mount(Static(f"  llm_enabled: {self.cfg.llm.enabled}"))
        container.mount(Static(f"  llm_base_url: {self.cfg.llm.base_url}"))
        container.mount(Static(f"  llm_model: {self.cfg.llm.default_model}"))
        container.mount(Static(f"  render_terminal_theme: {self.cfg.render.terminal_theme}"))
        container.mount(Static(f"  render_map_provider: {self.cfg.render.map_provider}"))
        container.mount(Static(f"  path_project_root: {self.cfg.path.project_root}"))
        container.mount(Static(f"  path_outputs: {self.cfg.path.outputs_dir}"))
        rens = ["rich", "markdown", "html", "json", "text", "map"]
        container.mount(Static(f"  renderers: {rens}"))
        container.mount(Static(f"  personas: {list(self.persona_registry.list_all().keys())}"))
        container.mount(Static(f"  workflows: {len(self.workflow_registry.list_all())}"))
        container.mount(Static("Keyboard Shortcuts", classes="section-title"))
        shortcuts = [
            "Ctrl+Q    退出",
            "Ctrl+R    刷新",
            "F1        帮助",
            "F5        刷新",
            "Ctrl+1..9 切换视图",
        ]
        for s in shortcuts:
            container.mount(Static(f"  {s}"))

    # ==================================================
    # 快捷键
    # ==================================================

    def action_view_tasks(self) -> None: self._load_view("tasks")
    def action_view_workflows(self) -> None: self._load_view("workflows")
    def action_view_skeletons(self) -> None: self._load_view("skeletons")
    def action_view_personas(self) -> None: self._load_view("personas")
    def action_view_operators(self) -> None: self._load_view("operators")
    def action_view_detective(self) -> None: self._load_view("detective")
    def action_view_monitor(self) -> None: self._load_view("monitor")
    def action_view_history(self) -> None: self._load_view("history")
    def action_view_settings(self) -> None: self._load_view("settings")
    def action_refresh(self) -> None:
        self._load_view(self.current_view, refresh=True)
        self.notify("Refreshed")
    def action_help(self) -> None:
        self.notify("MG_MGX 真 GUI - F5 刷新, Ctrl+1..9 切换, Ctrl+Q 退出, 所有按钮真功能", title="Help")


# ==========================================================
# 入口
# ==========================================================

def run_tui() -> None:
    """启动 TUI."""
    app = MGApp()
    app.run()


if __name__ == "__main__":
    run_tui()  # noqa: S-H01 (TUI entry, not a daemon)
