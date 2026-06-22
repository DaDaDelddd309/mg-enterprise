#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MG Enterprise CLI 入口 (typer)
命令: mg api / mg dashboard / mg status / mg cc-lora / mg bbvr / mg tts / mg install
"""
import sys
import os
import json
import time
import subprocess
from pathlib import Path
from typing import Optional
import re

try:
    import typer
    from rich.console import Console
    from rich.table import Table
except ImportError:
    print("需要 typer + rich: pip install typer rich")
    sys.exit(1)

app = typer.Typer(
    name="mg",
    help="MG Enterprise v1.0.0 — 本地优先 Operator-First 智能体生态",
    add_completion=False,
)
console = Console()

MG_ROOT = Path(__file__).resolve().parent.parent


def _banner():
    console.print("""
[bold cyan]███╗   ███╗ ██████╗ [/bold cyan]   Enterprise v1.0.0
[bold cyan]████╗ ████║██╔════╝ [/bold cyan]   Operator-First 智能体
[bold cyan]██╔████╔██║██║  ███╗[/bold cyan]   本地优先 · 不依赖云
[bold cyan]██║╚██╔╝██║██║   ██║[/bold cyan]   200+ 业务模块
[bold cyan]██║ ╚═╝ ██║╚██████╔╝[/bold cyan]   10 行业 e2e
[bold cyan]╚═╝     ╚═╝ ╚═════╝ [/bold cyan]   CC 声线 + 业务
    """)


@app.command()
def status():
    """查看 MG 状态"""
    _banner()
    import platform
    import psutil
    console.print(f"[green]Python:[/green] {sys.version.split()[0]}")
    console.print(f"[green]Platform:[/green] {platform.system()} {platform.release()}")
    console.print(f"[green]CPU:[/green] {psutil.cpu_count(logical=False)} 核 / {psutil.cpu_count()} 线程")
    console.print(f"[green]Memory:[/green] {psutil.virtual_memory().total // 1024**3} GB")
    console.print(f"[green]MG Root:[/green] {MG_ROOT}")

    # GPU
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.free",
                           "--format=csv,noheader"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            parts = [p.strip() for p in r.stdout.strip().split(",")]
            console.print(f"[green]GPU:[/green] {parts[0]} ({parts[1]} used / {parts[2]} free MB)")
    except Exception:
        console.print("[yellow]GPU:[/yellow] n/a")

    # LM Studio
    try:
        import requests
        r = requests.get("http://localhost:1234/v1/models", timeout=3)
        if r.status_code == 200:
            n = len(r.json().get("data", []))
            console.print(f"[green]LM Studio:[/green] {n} 模型在线 (localhost:1234)")
    except Exception:
        console.print("[yellow]LM Studio:[/yellow] 离线")

    # BBVR (Tailscale)
    try:
        r = subprocess.run(
            ["ssh", "-i", r"C:\Users\Administrator\.ssh\id_ed25519",
             "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=no",
             "Administrator@100.125.194.92", "hostname"],
            capture_output=True, text=True, timeout=10,
        )
        if r.returncode == 0 and "BBVR" in r.stdout:
            console.print(f"[green]BBVR:[/green] 在线 (Tailscale 100.125.194.92)")
        else:
            console.print("[yellow]BBVR:[/yellow] 离线")
    except Exception:
        console.print("[yellow]BBVR:[/yellow] 不可达")


@app.command()
def api(
    host: str = typer.Option("0.0.0.0", help="监听地址"),
    port: int = typer.Option(8080, help="端口"),
    reload: bool = typer.Option(False, "--reload", help="热重载"),
):
    """启动 FastAPI 服务 (16 endpoints, 50+ 模块)"""
    _banner()
    console.print(f"[cyan]启动 FastAPI 服务 {host}:{port}...[/cyan]")
    cmd = [
        sys.executable, "-X", "utf8", "-m", "uvicorn",
        "mg.api.app:app",
        "--host", host, "--port", str(port),
    ]
    if reload:
        cmd.append("--reload")
    try:
        subprocess.run(cmd, cwd=str(MG_ROOT))
    except KeyboardInterrupt:
        console.print("\n[yellow]已停止[/yellow]")


@app.command()
def dashboard(
    port: int = typer.Option(9090, help="Web Dashboard 端口"),
):
    """启动 Web Dashboard (Grafana 风格)"""
    _banner()
    console.print(f"[cyan]启动 Dashboard :{port}...[/cyan]")
    console.print("[yellow]Dashboard 模块: mg/monitoring/w208_grafana.py[/yellow]")
    # 调 w208 真启
    try:
        subprocess.run([sys.executable, "-X", "utf8", "mg/monitoring/w208_grafana.py"],
                      cwd=str(MG_ROOT))
    except KeyboardInterrupt:
        console.print("\n[yellow]已停止[/yellow]")


@app.command()
def cc_lora(
    text: str = typer.Option("我是 CC 语音助手, 很高兴认识你", help="要合成的文本"),
    prompt: str = typer.Option("我不是什么魔女。我只是一个契约者而已。", help="参考文本"),
    out: str = typer.Option("D:\\MG_MGX\\outputs\\mg_cc_lora_output.wav", help="输出 WAV"),
):
    """用 CC 声线 LoRA 推理生成语音"""
    _banner()
    console.print(f"[cyan]CC LoRA 推理: {text[:50]}...[/cyan]")
    # 调 w233 真跑
    try:
        subprocess.run([
            sys.executable, "-X", "utf8", "mg/w233_cc_welcome.py",
        ], cwd=str(MG_ROOT))
    except KeyboardInterrupt:
        console.print("\n[yellow]已停止[/yellow]")


@app.command()
def tts(
    text: str = typer.Option(..., help="要合成的文本"),
    voice: str = typer.Option("cosyvoice3-qwen2.5-0.5b-speech", help="声音 ID"),
    out: str = typer.Option("D:\\MG_MGX\\outputs\\mg_tts_output.wav", help="输出 WAV"),
):
    """TTS 文本转语音 (LM Studio API)"""
    _banner()
    console.print(f"[cyan]TTS: {text[:50]}... voice={voice}[/cyan]")
    try:
        subprocess.run([sys.executable, "-X", "utf8", "mg/w217_cosyvoice.py"],
                      cwd=str(MG_ROOT))
    except KeyboardInterrupt:
        console.print("\n[yellow]已停止[/yellow]")


@app.command()
def bbvr(
    action: str = typer.Option("status", help="status/start/stop/chat"),
):
    """BBVR 远程算力管理"""
    _banner()
    if action == "status":
        subprocess.run([sys.executable, "-X", "utf8", "mg/w229_bbvr_controller.py"],
                      cwd=str(MG_ROOT))
    elif action == "start":
        try:
            from mg.w229_bbvr_controller import BBVRController
            ctrl = BBVRController()
            ctrl.start_llama(model="qwen2.5-0.5b", use_gpu=False)
        except Exception as e:
            console.print(f"[red]{e}[/red]")
    elif action == "stop":
        try:
            from mg.w229_bbvr_controller import BBVRController
            ctrl = BBVRController()
            ctrl.stop_llama()
        except Exception as e:
            console.print(f"[red]{e}[/red]")
    else:
        console.print(f"[red]未知 action: {action}[/red]")


@app.command()
def business(
    customers: int = typer.Option(200, help="客户数 (默认 200)"),
    llm: bool = typer.Option(True, help="用大模型评分"),
):
    """业务深度 e2e (W224/W231)"""
    _banner()
    console.print(f"[cyan]业务深度: {customers} 客户[/cyan]")
    if customers <= 20:
        subprocess.run([sys.executable, "-X", "utf8", "mg/w224_business_e2e.py"],
                      cwd=str(MG_ROOT))
    else:
        subprocess.run([sys.executable, "-X", "utf8", "mg/w231_business_e2e_v2.py"],
                      cwd=str(MG_ROOT))


@app.command()
def install():
    """一键安装 MG Enterprise (pip install -e .)"""
    _banner()
    console.print("[cyan]安装 MG Enterprise...[/cyan]")
    cmd = [sys.executable, "-m", "pip", "install", "-e", str(MG_ROOT), "--quiet"]
    r = subprocess.run(cmd)
    if r.returncode == 0:
        console.print("[green]✓ 安装完成[/green]")
        console.print("试用: mg status")
    else:
        console.print("[red]安装失败[/red]")


@app.command()
def shortcuts():
    """创建桌面快捷方式 (MG Enterprise Dashboard / API / Status)"""
    _banner()
    desktop = Path.home() / "Desktop"
    shell = __import__("win32com.client" if False else "subprocess", fromlist=[""])
    import subprocess as sp

    # 用 PowerShell 写 .lnk
    ps_script = '''
$shell = New-Object -ComObject WScript.Shell
$shortcuts = @(
    @{
        Name = "MG Enterprise Dashboard.lnk"
        Target = "python"
        Args = "-X utf8 -m mg dashboard"
        Icon = "%SystemRoot%\\System32\\imageres.dll,1"
    },
    @{
        Name = "MG Enterprise API.lnk"
        Target = "python"
        Args = "-X utf8 -m mg api"
        Icon = "%SystemRoot%\\System32\\imageres.dll,1"
    },
    @{
        Name = "MG Enterprise Status.lnk"
        Target = "python"
        Args = "-X utf8 -m mg status"
        Icon = "%SystemRoot%\\System32\\imageres.dll,1"
    }
)

foreach ($s in $shortcuts) {
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut(
        (Join-Path $env:USERPROFILE "Desktop\\" + $s.Name)
    )
    $lnk.TargetPath = $s.Target
    $lnk.Arguments = $s.Args
    $lnk.WorkingDirectory = "{MG_ROOT}"
    $lnk.IconLocation = $s.Icon
    $lnk.Description = "MG Enterprise - " + $s.Name
    $lnk.Save()
    Write-Output "Created: " $s.Name
}
'''.replace("{MG_ROOT}", str(MG_ROOT).replace("\\", "\\\\"))

    ps_path = MG_ROOT / "outputs" / "create_shortcuts.ps1"
    ps_path.parent.mkdir(parents=True, exist_ok=True)
    ps_path.write_text(ps_script, encoding="utf-8")

    console.print(f"[cyan]运行: powershell {ps_path}[/cyan]")
    r = sp.run(["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ps_path)],
              capture_output=True, text=True)
    if r.returncode == 0:
        console.print(r.stdout)
        console.print("[green]✓ 桌面快捷方式已创建[/green]")
    else:
        console.print(f"[red]{r.stderr}[/red]")


@app.command()
def version():
    """显示版本信息"""
    _banner()
    console.print("[green]MG Enterprise v1.0.0[/green]")
    console.print("[cyan]Build:[/cyan] 2026-06-22")
    console.print("[cyan]Branch:[/cyan] master")
    console.print("[cyan]Commits:[/cyan]")
    r = subprocess.run(["git", "-C", str(MG_ROOT), "log", "--oneline", "-5"],
                      capture_output=True, text=True)
    if r.returncode == 0:
        for line in r.stdout.strip().split("\n"):
            console.print(f"  {line}")


@app.command()
def github(
    action: str = typer.Argument("help", help="setup / push / status / help"),
    token: str = typer.Option("", "--token", "-t", help="GitHub PAT (setup 用)"),
    user: str = typer.Option("DaDaDelddd309", "--user", "-u", help="GitHub 用户名"),
    repo: str = typer.Option("mg-enterprise", "--repo", "-r", help="GitHub repo 名称"),
):
    """
    GitHub 推送 (W212/W234)

    用法:
        mgx github help            # 详细说明
        mgx github setup -t <TOKEN> # 配置 token (粘贴 PAT)
        mgx github status          # 看是否已配置
        mgx github push            # 真推送 (需先 setup)
    """
    _banner()
    bat = MG_ROOT / "scripts" / "push_to_github.bat"

    if action == "help":
        console.print("""
[bold]GitHub 推送指南[/bold]

1. 拿 PAT (5 分钟):
   浏览器: https://github.com/settings/tokens/new
   - Note: MG Mavis push
   - Expiration: 90 days
   - Scopes 勾: ☑ repo ☑ workflow ☑ write:packages
   - Generate token → 复制 ghp_xxxxx...

2. 配 token (一次性):
   [cyan]mgx github setup -t ghp_xxxxx[/cyan]

3. 真推送:
   [cyan]mgx github push[/cyan]

4. 看进度:
   浏览器: https://github.com/{user}/{repo}/actions

5. 拉 Docker 镜像 (Actions 跑完后):
   [cyan]docker pull ghcr.io/{user}/{repo}:1.0.0[/cyan]
""")
        return

    if action == "status":
        if not bat.exists():
            console.print(f"[red]脚本不存在: {bat}[/red]")
            return
        content = bat.read_text(encoding="utf-8")
        if "REPLACE_WITH_YOUR_TOKEN" in content:
            console.print("[yellow]⚠ Token 未配置[/yellow]")
            console.print(f"  跑: mgx github setup -t <TOKEN>")
        else:
            # 提取 token preview
            import re
            m = re.search(r"GITHUB_TOKEN=(\S+)", content)
            if m:
                tok = m.group(1)
                masked = tok[:8] + "..." + tok[-4:] if len(tok) > 12 else "***"
                console.print(f"[green]✓ Token 已配置: {masked}[/green]")
            console.print(f"  脚本: {bat}")
            console.print(f"  跑: mgx github push")
        return

    if action == "setup":
        if not token:
            console.print("[red]需要 --token 参数[/red]")
            console.print("用法: mgx github setup -t ghp_xxxxx")
            raise typer.Exit(1)
        if not (token.startswith("ghp_") or token.startswith("github_pat_")):
            console.print(f"[red]Token 格式错: 应该 ghp_... 开头[/red]")
            raise typer.Exit(1)

        # 写脚本
        content = bat.read_text(encoding="utf-8")
        content = re.sub(r"set GITHUB_USER=\S+", f"set GITHUB_USER={user}", content)
        content = re.sub(r"set GITHUB_REPO=\S+", f"set GITHUB_REPO={repo}", content)
        content = re.sub(r"set GITHUB_TOKEN=\S+", f"set GITHUB_TOKEN={token}", content)
        bat.write_text(content, encoding="utf-8")

        console.print(f"[green]✓ Token 已写入 {bat}[/green]")
        console.print(f"  User: {user}")
        console.print(f"  Repo: {repo}")
        console.print(f"  Token: {token[:8]}...{token[-4:]}")
        console.print()
        console.print("下一步: [cyan]mgx github push[/cyan]")
        return

    if action == "push":
        if not bat.exists():
            console.print(f"[red]脚本不存在: {bat}[/red]")
            return
        # 调 .bat
        console.print(f"[cyan]推送 D:\\MG_MGX 到 GitHub...[/cyan]")
        r = subprocess.run(["cmd", "/c", str(bat)], cwd=str(MG_ROOT))
        if r.returncode == 0:
            console.print("[green]✓ 推送完成[/green]")
            console.print(f"  https://github.com/{user}/{repo}")
            console.print(f"  https://github.com/{user}/{repo}/actions")
        else:
            console.print(f"[red]推送失败 (exit {r.returncode})[/red]")
        return

    console.print(f"[red]未知 action: {action}[/red]")
    console.print("用法: mgx github {help|status|setup -t TOKEN|push}")


if __name__ == "__main__":
    app()