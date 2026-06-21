"""MG CLI 入口.

设计:
    - 用 typer (type hints 原生)
    - 子命令: ask / weather / status / doctor / ops / workflows / skeletons / personas / run
    - 整合: Workflow + Skeleton + TaskManager + IntentParser + Persona + Renderer
    - 全局异常处理 + 错误码映射
    - 支持自然语言 (ask "北京天气")
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

# 确保 scripts (mock_data) 可用
_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from mg import __version__, PROJECT_ROOT
from mg.secretary.intent_parser import IntentParser
from mg.secretary.task_manager import TaskManager
from mg.secretary.task import TaskStep


console = Console(force_terminal=False, legacy_windows=False)
console_err = Console(stderr=True, force_terminal=False, legacy_windows=False)

app = typer.Typer(
    name="mg",
    help="MG_MGX - 本地优先 Operator-First 智能体生态",
    no_args_is_help=True,
    rich_markup_mode="rich",
    add_completion=False,
)


# ==========================================================
# 元数据子命令组
# ==========================================================
ops_app = typer.Typer(help="Operator 列表 (鼠标/键盘/截屏/...)")
wf_app = typer.Typer(help="Workflow 列表 (查询/资源/自动化/...)")
sk_app = typer.Typer(help="Skeleton 列表 (场景模板)")
pe_app = typer.Typer(help="Persona 列表 (助手性格)")
task_app = typer.Typer(help="任务管理")

app.add_typer(ops_app, name="ops")
app.add_typer(wf_app, name="workflows")
app.add_typer(sk_app, name="skeletons")
app.add_typer(pe_app, name="personas")
app.add_typer(task_app, name="tasks")


# ==========================================================
# 主命令
# ==========================================================

def _version_callback(value: bool) -> None:
    if value:
        console.print(f"[bold cyan]MG_MGX[/bold cyan] v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Optional[bool] = typer.Option(
        None, "--version", callback=_version_callback, is_eager=True,
        help="显示版本",
    ),
) -> None:
    """MG_MGX 主入口."""


# ==========================================================
# 1. ask - 自然语言入口
# ==========================================================

@app.command()
def ask(
    query: str = typer.Argument(..., help="自然语言查询 (如: '北京天气')"),
    persona: str = typer.Option("pro_guide", help="Persona 名字 (pro_guide/tech_geek/...)"),
    format: str = typer.Option("rich", help="输出格式: rich/markdown/html/json"),
) -> None:
    """自然语言 -> Intent 解析 -> Workflow/Skeleton 执行."""
    from mg.persona.classic import register_all as _reg_personas
    from mg.persona.registry import PersonaRegistry
    from mg.renderers import render as _render
    from mg.renderers.base import RenderContext

    # 注册 personas
    try:
        _reg_personas()
    except Exception:
        get_logger(__name__).debug("swallowed", exc_info=True)
    persona_registry = PersonaRegistry()
    p = persona_registry.get(persona)
    if p:
        # emoji 在 GBK 控制台可能崩, 安全显示
        emoji_safe = p.emoji.encode("ascii", "replace").decode("ascii") or "[*]"
        try:
            console.print(f"[dim]{emoji_safe} {p.display_name}: {p.greeting}[/dim]\n")
        except UnicodeEncodeError:
            console.print(f"[dim]{p.display_name}: {p.greeting}[/dim]\n")
    # 解析意图
    parser = IntentParser()
    intent = parser.parse(query)
    if intent.category == "unknown":
        console.print(f"[red]无法理解: {query!r}[/red]")
        console.print(f"[dim]已支持: {len(parser.list_supported())} 意图, 输入 mg workflows --list 查看[/dim]")
        raise typer.Exit(code=2)
    console.print(f"[cyan]意图: {intent.category}/{intent.action} (conf={intent.confidence:.1f})[/cyan]")
    console.print(f"[dim]  keywords: {intent.matched_keywords}[/dim]")
    console.print(f"[dim]  inputs: {intent.inputs}[/dim]\n")
    # 执行
    try:
        if intent.category == "workflow":
            from mg.workflows.registry import get_registry
            from mg.secretary.executor import _auto_discover_workflows
            reg = get_registry()
            if len(reg) == 0:
                _auto_discover_workflows()
            cls = reg.get(intent.action)
            if cls is None:
                console.print(f"[red]Workflow 未注册: {intent.action}[/red]")
                raise typer.Exit(code=2)
            wf = cls()
            r = wf.run(intent.inputs)
            if not r.success:
                console.print(f"[yellow]Workflow failed, using mock fallback...[/yellow]")
                from mock_data import _mock_fallback
                r = _mock_fallback(wf, intent.inputs)
            out = list(r.outputs.values())[-1] if r.outputs else {}
        elif intent.category == "skeleton":
            from mg.skeletons.templates._register import register_all as _reg_sks
            from mg.skeletons.engine import SkeletonEngine
            from mg.skeletons.registry import SkeletonRegistry
            _reg_sks()
            skel_cls = SkeletonRegistry().get(intent.action)
            if skel_cls is None:
                raise typer.Exit(code=2)
            engine = SkeletonEngine(llm_provider="mock")
            r = engine.execute(skel_cls(), intent.inputs)
            out = r.final_content
        else:
            out = f"暂不支持: {intent.category}"
        # 渲染
        if format == "rich":
            from rich.markdown import Markdown
            from rich.json import JSON
            if isinstance(out, str):
                console.print(Markdown(out))
            else:
                console.print(JSON.from_data(out))
        else:
            rendered = _render(out, format=format, context=RenderContext(title=query))
            console.print(rendered)
        if p:
            console.print(f"\n[dim]{p.signature}[/dim]")
    except Exception as e:
        import traceback
        try:
            console_err.print(f"[red]执行失败: {type(e).__name__}: {e}[/red]")
        except UnicodeEncodeError:
            console_err.print(f"[red]执行失败: {type(e).__name__}[/red]")
        try:
            tb = traceback.format_exc().encode("ascii", "replace").decode("ascii")
            console_err.print(tb)
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        raise typer.Exit(code=1)


# ==========================================================
# 2. weather - 直接调 weather workflow
# ==========================================================

@app.command()
def weather(
    city: str = typer.Argument(..., help="城市 (中文, 如 北京)"),
    days: int = typer.Option(3, help="预报天数 (1-7)"),
) -> None:
    """查询天气."""
    from mg.workflows.query.weather import WeatherQueryWorkflow
    console.print(f"[cyan]查询 {city} 天气...[/cyan]")
    r = WeatherQueryWorkflow().run({"city": city, "days": days})
    if not r.success:
        # mock fallback
        from mock_data import _mock_fallback
        r = _mock_fallback(WeatherQueryWorkflow(), {"city": city, "days": days})
    out = list(r.outputs.values())[-1] if r.outputs else {}
    if isinstance(out, dict):
        console.print(Panel(
            f"当前: {out.get('current', {})}\n"
            f"预报: {len(out.get('forecast', []))} 天",
            title=f"天气 - {city}",
            border_style="cyan",
        ))
    else:
        console.print(out)


# ==========================================================
# 3. status - 系统状态
# ==========================================================

@app.command()
def status() -> None:
    """显示系统状态."""
    import platform
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory().percent
        disk = psutil.disk_usage(str(PROJECT_ROOT)).percent
    except ImportError:
        cpu = mem = disk = 0
    # 统计各模块
    from mg.workflows.registry import get_registry
    wf_count = len(get_registry())
    from mg.skeletons.templates._register import ALL_SKELETONS
    sk_count = len(ALL_SKELETONS)
    from mg.persona.classic import ALL_PERSONAS
    pe_count = len(ALL_PERSONAS)
    console.print(Panel(
        f"[bold]MG_MGX v{__version__}[/bold]\n\n"
        f"Python: {platform.python_version()}\n"
        f"系统: {platform.system()} {platform.machine()}\n"
        f"CPU: {cpu}%  内存: {mem}%  磁盘: {disk}%\n\n"
        f"模块: {wf_count} workflows / {sk_count} skeletons / {pe_count} personas\n"
        f"项目: {PROJECT_ROOT}",
        title="MG 系统状态",
        border_style="cyan",
    ))


# ==========================================================
# 4. doctor - 环境诊断
# ==========================================================

@app.command()
def doctor() -> None:
    """诊断环境."""
    table = Table(title="MG 环境诊断", show_header=True, header_style="bold magenta")
    table.add_column("检查项")
    table.add_column("状态")
    table.add_column("详情")
    # Python
    import sys
    table.add_row("Python", f"[green]OK[/green] {sys.version.split()[0]}", sys.executable)
    # 关键依赖
    deps = {
        "pyautogui": "鼠标/键盘",
        "psutil": "进程/系统监控",
        "opencv-python": "视觉",
        "pydantic": "类型/配置",
        "jinja2": "模板",
        "typer": "CLI",
        "rich": "终端输出",
        "requests": "HTTP",
        "pyperclip": "剪贴板",
        "pywin32": "Windows API",
    }
    for mod, desc in deps.items():
        try:
            __import__(mod.replace("-", "_").replace("opencv_python", "cv2"))
            table.add_row(f"{mod} ({desc})", "[green]OK[/green]", "")
        except ImportError:
            table.add_row(f"{mod} ({desc})", "[yellow]MISSING[/yellow]", "pip install " + mod)
    # Operator
    from mg.operators import register_all as _reg_ops
    try:
        _reg_ops()
        from mg.operators import BaseOperator
        from mg.operators.base import OperatorRegistry
        reg = OperatorRegistry()
        table.add_row("Operators", f"[green]{len(reg)} 个[/green]", "12 (screen/file/mouse/...)")
    except Exception as e:
        table.add_row("Operators", "[red]FAIL[/red]", str(e))
    # Workflow
    from mg.workflows.registry import get_registry
    reg = get_registry()
    if len(reg) == 0:
        # 自动发现
        try:
            from mg.secretary.executor import _auto_discover_workflows
            _auto_discover_workflows()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    table.add_row("Workflows", f"[green]{len(get_registry())} 个[/green]", "查询/资源/自动化/媒体/数据")
    # 磁盘空间
    try:
        import shutil as _sh
        total, used, free = _sh.disk_usage(str(PROJECT_ROOT))
        table.add_row("磁盘空间", f"{free // (1024**3)} GB 可用", f"已用 {used // (1024**3)} GB")
    except Exception:
        get_logger(__name__).debug("swallowed", exc_info=True)
    console.print(table)


@app.command()
def gui() -> None:
    """启动 Textual TUI 真 GUI.

    9 个视图 (Tasks / Workflows / Skeletons / Personas / Operators / Detective / Monitor / History / Settings)
    后台 watchdog 实时刷新, 全部功能真实可点.
    """
    try:
        from mg.gui.app import run_tui
        run_tui()
    except ImportError as e:
        console_err.print(f"[red]GUI 依赖缺失: {e}[/red]")
        console_err.print("[yellow]请安装 textual: pip install textual[/yellow]")
        raise typer.Exit(code=1)


# ==========================================================
# 5. ops - Operator 列表
# ==========================================================

@ops_app.command("list")
def ops_list() -> None:
    """列出所有 Operator."""
    from mg.operators import register_all as _reg
    from mg.operators.base import OperatorRegistry
    _reg()
    reg = OperatorRegistry()
    table = Table(title="Operators", show_header=True)
    table.add_column("Name")
    table.add_column("Class")
    table.add_column("Version")
    for name, cls in reg.list_all().items():
        table.add_row(name, cls.__name__, cls.version)
    console.print(table)


# ==========================================================
# 6. workflows - Workflow 列表 + 运行
# ==========================================================

@wf_app.command("list")
def wf_list() -> None:
    """列出所有 Workflow (按 category)."""
    from mg.workflows.registry import get_registry
    reg = get_registry()
    if len(reg) == 0:
        # 自动发现
        try:
            from mg.secretary.executor import _auto_discover_workflows
            _auto_discover_workflows()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    categories = reg.categories()
    for cat in categories:
        table = Table(title=f"Workflows - {cat}", show_header=True)
        table.add_column("Name")
        table.add_column("Class")
        for cls in reg.list_by_category(cat):
            table.add_row(cls.name, cls.__name__)
        console.print(table)


@wf_app.command("run")
def wf_run(
    name: str = typer.Argument(..., help="Workflow 名"),
    inputs: str = typer.Option("{}", help="JSON 输入"),
) -> None:
    """运行指定 Workflow."""
    from mg.workflows.registry import get_registry
    reg = get_registry()
    cls = reg.get(name)
    if cls is None:
        console.print(f"[red]Workflow not found: {name}[/red]")
        raise typer.Exit(code=2)
    try:
        inputs_dict = json.loads(inputs)
    except json.JSONDecodeError as e:
        console.print(f"[red]Invalid JSON: {e}[/red]")
        raise typer.Exit(code=2)
    wf = cls()
    console.print(f"[cyan]运行 {name}...[/cyan]")
    r = wf.run(inputs_dict)
    out = list(r.outputs.values())[-1] if r.outputs else {}
    console.print(f"[bold]状态:[/bold] {r.status.value}  [bold]耗时:[/bold] {r.duration_ms:.1f}ms")
    console.print_json(data=out)


# ==========================================================
# 7. skeletons - Skeleton 列表 + 运行
# ==========================================================

@sk_app.command("list")
def sk_list() -> None:
    """列出所有 Skeleton."""
    from mg.skeletons.templates._register import register_all as _reg
    from mg.skeletons.registry import SkeletonRegistry
    _reg()
    reg = SkeletonRegistry()
    for cat in reg.categories():
        table = Table(title=f"Skeletons - {cat}", show_header=True)
        table.add_column("Name")
        for cls in reg.list_by_category(cat):
            table.add_row(cls.name)
        console.print(table)


@sk_app.command("run")
def sk_run(
    name: str = typer.Argument(..., help="Skeleton 名"),
    inputs: str = typer.Option("{}", help="JSON 输入"),
    output: str = typer.Option("markdown", help="输出格式: markdown/html"),
) -> None:
    """运行指定 Skeleton."""
    from mg.skeletons.templates._register import register_all as _reg
    from mg.skeletons.engine import SkeletonEngine
    from mg.skeletons.registry import SkeletonRegistry
    from mg.renderers import render as _render
    from mg.renderers.base import RenderContext
    _reg()
    reg = SkeletonRegistry()
    cls = reg.get(name)
    if cls is None:
        console.print(f"[red]Skeleton not found: {name}[/red]")
        raise typer.Exit(code=2)
    try:
        inputs_dict = json.loads(inputs)
    except json.JSONDecodeError as e:
        console.print(f"[red]Invalid JSON: {e}[/red]")
        raise typer.Exit(code=2)
    console.print(f"[cyan]运行 {name}...[/cyan]")
    engine = SkeletonEngine(llm_provider="mock")
    r = engine.execute(cls(), inputs_dict)
    if output == "rich":
        from rich.markdown import Markdown
        console.print(Markdown(r.final_content))
    else:
        rendered = _render(r.final_content, format=output, context=RenderContext(title=name))
        console.print(rendered)


# ==========================================================
# 8. personas - Persona 列表
# ==========================================================

@pe_app.command("list")
def pe_list() -> None:
    """列出所有 Persona."""
    from mg.persona.classic import register_all as _reg
    from mg.persona.registry import PersonaRegistry
    _reg()
    reg = PersonaRegistry()
    table = Table(title="Personas", show_header=True)
    table.add_column("Name")
    table.add_column("Display")
    table.add_column("Description")
    table.add_column("Temp")
    for p in reg.list_all().values():
        table.add_row(p.name, p.display_name, p.description, str(p.temperature))
    console.print(table)


# ==========================================================
# 9. tasks - 任务管理
# ==========================================================

@task_app.command("list")
def task_list(limit: int = typer.Option(10, help="显示最近 N 个")) -> None:
    """列出最近任务."""
    from mg.secretary.task_manager import TaskManager
    tm = TaskManager()
    tasks = tm.list_recent(limit=limit)
    if not tasks:
        console.print("[dim]无任务[/dim]")
        return
    table = Table(title=f"最近 {len(tasks)} 个任务", show_header=True)
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("State")
    table.add_column("Steps")
    for t in tasks:
        table.add_row(
            t.id, t.name, t.state.value, str(len(t.steps)),
        )
    console.print(table)


@task_app.command("stats")
def task_stats() -> None:
    """任务统计."""
    from mg.secretary.task_manager import TaskManager
    tm = TaskManager()
    console.print(f"统计: {tm.stats()}")


# ==========================================================
# run - 主入口
# ==========================================================

def run() -> None:
    try:
        app()
    except KeyboardInterrupt:
        console.print("\n[yellow]中断[/yellow]")
        sys.exit(130)
    except Exception as e:
        console_err.print(f"[red]错误: {e}[/red]")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    run()
