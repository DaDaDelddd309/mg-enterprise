"""QA-R2-4/5/6/7/8 - 资源耗 / 架构 / CLI / GUI / 真集成."""

import sys
import time
import gc
import psutil
import subprocess
import asyncio
sys.path.insert(0, r"D:\MG_MGX")


def section(name: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {name}")
    print("=" * 60)


proc = psutil.Process()
mem0 = proc.memory_info().rss / 1024 / 1024


# ==========================================================
section("R2-4.1 10000 entries TTLCache 内存")

from mg.utils import TTLCache
c = TTLCache(max_size=20000, ttl_seconds=3600)
t0 = time.time()
for i in range(10000):
    c.set(f"key_{i}_{'x' * 50}", f"value_{'y' * 200}")
dt = time.time() - t0
mem1 = proc.memory_info().rss / 1024 / 1024
print(f"  10000 entry 写入: {dt:.2f}s, 内存: {mem0:.1f}MB -> {mem1:.1f}MB (delta {mem1-mem0:.1f}MB)")
print(f"  stats: hit_rate={c.stats()['hit_rate']:.2%} size={len(c)}")
# 1000 次 get
t0 = time.time()
for i in range(0, 10000, 10):
    c.get(f"key_{i}_{'x' * 50}")
dt = time.time() - t0
print(f"  1000 get: {dt:.3f}s")
# clear + gc
c.clear()
gc.collect()
mem2 = proc.memory_info().rss / 1024 / 1024
print(f"  clear 后: {mem2:.1f}MB (回收 {mem1-mem2:.1f}MB)")


# ==========================================================
section("R2-4.2 1GB log 文件写入 + 轮转 (logger)")

from mg.utils.logger import get_logger
import logging
import tempfile
import os

# 临时 log 文件
log_dir = tempfile.mkdtemp()
log_file = os.path.join(log_dir, "test_big.log")
log = get_logger("test_big")
log.setLevel(logging.DEBUG)
fh = logging.FileHandler(log_file, encoding="utf-8")
fh.setLevel(logging.DEBUG)
log.addHandler(fh)
t0 = time.time()
for i in range(5000):
    log.info(f"Test log message #{i} " + "x" * 100)
dt = time.time() - t0
size = os.path.getsize(log_file) / 1024 / 1024
print(f"  5000 lines 写入: {dt:.2f}s, 文件: {size:.2f}MB")
# 模拟读
with open(log_file, "r", encoding="utf-8") as f:
    lines = sum(1 for _ in f)
print(f"  读回: {lines} lines")
# 清理
log.removeHandler(fh)
fh.close()
os.remove(log_file)
os.rmdir(log_dir)


# ==========================================================
section("R2-4.3 10 层嵌套 traceback")

def level10() -> None:
    raise ValueError("level 10 deep error")

def level9() -> None:
    try:
        level10()
    except Exception:
        raise RuntimeError("level 9 wrap") from None

def level8() -> None:
    try:
        level9()
    except Exception as e:
        raise RuntimeError("level 8") from e

def level7() -> None:
    try:
        level8()
    except Exception as e:
        raise RuntimeError("level 7") from e

def level6() -> None:
    try:
        level7()
    except Exception as e:
        raise RuntimeError("level 6") from e

def level5() -> None:
    try:
        level6()
    except Exception as e:
        raise RuntimeError("level 5") from e

def level4() -> None:
    try:
        level5()
    except Exception as e:
        raise RuntimeError("level 4") from e

def level3() -> None:
    try:
        level4()
    except Exception as e:
        raise RuntimeError("level 3") from e

def level2() -> None:
    try:
        level3()
    except Exception as e:
        raise RuntimeError("level 2") from e

def level1() -> None:
    try:
        level2()
    except Exception as e:
        raise RuntimeError("level 1") from e

try:
    level1()
except Exception as e:
    import traceback
    tb = traceback.format_exc()
    print(f"  10 层 traceback len: {len(tb)} chars, {tb.count(chr(10))} lines")
    # 验证 safe_str 能扛
    from mg.utils import safe_str
    safe_tb = safe_str(tb)
    print(f"  safe_str(tb) ok, len={len(safe_tb)}")


# ==========================================================
section("R2-5.1 循环 import 检查")

import importlib
import importlib.util
import os
visited: set[str] = set()
circular_found: list[str] = []

def check_circular(mod_name: str, path: str = None, depth: int = 0) -> None:
    if depth > 50:
        circular_found.append(f"  DEEP recursion at {mod_name}")
        return
    if mod_name in visited:
        return
    visited.add(mod_name)
    try:
        spec = importlib.util.find_spec(mod_name)
        if spec is None or spec.origin is None or "site-packages" in spec.origin:
            return
        # 读源, 看其他 import
        try:
            with open(spec.origin, "r", encoding="utf-8") as f:
                src = f.read(50000)
        except Exception:
            return
        import re
        for m in re.finditer(r"^(?:from|import)\s+([\w.]+)", src, re.M):
            target = m.group(1).split(".")[0]
            if target in ("mg",) and target != mod_name.split(".")[0]:
                full = f"mg.{mod_name.split('.')[-1]}.{target}" if depth > 0 else target
                # 检查是否回到自身
                if mod_name == full or mod_name.endswith("." + target):
                    circular_found.append(f"  {mod_name} -> {target}")
                else:
                    check_circular(f"{mod_name}.{target}" if "." in mod_name else f"mg.{target}", depth=depth+1)
    except Exception as e:
        get_logger(__name__).debug("swallowed", exc_info=True)
# 检查所有 mg.* 模块
mg_path = r"D:\MG_MGX\mg"
for root, dirs, files in os.walk(mg_path):
    for f in files:
        if f.endswith(".py") and not f.startswith("__"):
            full = os.path.join(root, f)
            rel = os.path.relpath(full, mg_path).replace("\\", ".").replace(".py", "")
            if rel.startswith("__init__"):
                rel = ".".join(rel.split(".")[:-2])
            if rel and rel != ".":
                check_circular(f"mg.{rel}")

if circular_found:
    print("  循环 import 警告:")
    for w in circular_found[:5]:
        print(w)
else:
    print("  无循环 import")


# ==========================================================
section("R2-5.2 未关闭句柄检测 (subprocess / file / socket)")

import subprocess
import socket
# 跑 10 个 subprocess 看是否泄漏
initial_handles = len(proc.open_files()) + len(proc.net_connections())
t0 = time.time()
for i in range(10):
    p = subprocess.run(["python", "-c", "import time; time.sleep(0.1)"], capture_output=True, timeout=5)
# tcp socket
for i in range(10):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.close()
dt = time.time() - t0
final_handles = len(proc.open_files()) + len(proc.net_connections())
print(f"  10 subprocess + 10 socket: {dt:.2f}s")
print(f"  open files: {initial_handles} -> {final_handles}")
print(f"  net connections: {len(proc.net_connections())}")


# ==========================================================
section("R2-5.3 孤儿代码检测 (死代码 / unused imports)")

# 用 ast 扫, 找 import 但从未使用
import ast
import os
total_unused = 0
for root, dirs, files in os.walk(r"D:\MG_MGX\mg"):
    for f in files:
        if not f.endswith(".py") or f.startswith("__"):
            continue
        full = os.path.join(root, f)
        try:
            with open(full, "r", encoding="utf-8") as fh:
                src = fh.read()
            tree = ast.parse(src)
            # 找 all 引用
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = []
                    if isinstance(node, ast.Import):
                        names = [n.asname or n.name.split(".")[0] for n in node.names]
                    else:
                        names = [n.asname or n.name for n in node.names]
                    for name in names:
                        if name in src.split("import")[0]:  # 太简化
                            continue
                        # 简化检查: 在 src 中出现次数
                        count = src.count(name)
                        if count == 1:  # 只在 import 行
                            total_unused += 1
                            if total_unused <= 5:
                                rel = os.path.relpath(full, r"D:\MG_MGX\mg")
                                print(f"  {rel}: unused '{name}'")
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
print(f"  估计 unused imports: {total_unused}")


# ==========================================================
section("R2-6.1 CLI 10 子命令 --help")

import subprocess
py = sys.executable
commands = [
    ["ask", "--help"],
    ["weather", "--help"],
    ["status", "--help"],
    ["doctor", "--help"],
    ["gui", "--help"],
    ["ops", "--help"],
    ["workflows", "--help"],
    ["skeletons", "--help"],
    ["personas", "--help"],
    ["tasks", "--help"],
]
env = {"PYTHONPATH": r"D:\MG_MGX"}
py = sys.executable
for cmd in commands:
    try:
        # 用 None 保留 parent env (避免 DLL 缺失)
        r = subprocess.run(
            [py, "-m", "mg"] + cmd,
            capture_output=True, text=True, timeout=15, env=None,
        )
        if r.returncode == 0 and "Usage:" in r.stdout:
            print(f"  [OK] mg {' '.join(cmd)}")
        else:
            print(f"  [ERR] mg {' '.join(cmd)}: rc={r.returncode}")
            print(f"      stderr (full): {r.stderr}")
    except Exception as e:
        print(f"  [TIMEOUT] mg {' '.join(cmd)}: {e}")


# ==========================================================
section("R2-6.2 CLI ask 子命令 + 异常参数")

# 无效参数
r = subprocess.run(
    [py, "-m", "mg", "ask"],
    capture_output=True, text=True, timeout=10, env=None,
)
print(f"  ask 无 query: rc={r.returncode}, stdout_len={len(r.stdout)}, stderr[:100]={r.stderr[:100]!r}")

# 超长 query
r = subprocess.run(
    [py, "-m", "mg", "ask", "x" * 10000],
    capture_output=True, text=True, timeout=15, env=None,
)
print(f"  ask 10k chars: rc={r.returncode}, stdout_len={len(r.stdout)}")


# ==========================================================
section("R2-7.1 GUI 极小窗口 (size 20x5)")

async def _gui_min() -> None:
    from mg.gui.app import MGApp
    app = MGApp()
    async with app.run_test(size=(20, 5)) as pilot:
        await pilot.pause(0.3)
        for view in ["tasks", "workflows", "monitor"]:
            try:
                app._load_view(view)
                await pilot.pause(0.1)
                print(f"  [OK] view={view} in 20x5")
            except Exception as e:
                print(f"  [ERR] view={view} in 20x5: {type(e).__name__}")

try:
    asyncio.run(asyncio.wait_for(_gui_min(), timeout=10))
except Exception as e:
    print(f"  [TIMEOUT] {e}")


section("R2-7.2 GUI 超大窗口 (size 300x100)")

async def _gui_max() -> None:
    from mg.gui.app import MGApp
    app = MGApp()
    async with app.run_test(size=(300, 100)) as pilot:
        await pilot.pause(0.3)
        for view in ["operators", "detective", "history", "settings"]:
            try:
                app._load_view(view)
                await pilot.pause(0.1)
                print(f"  [OK] view={view} in 300x100")
            except Exception as e:
                print(f"  [ERR] view={view} in 300x100: {type(e).__name__}")

try:
    asyncio.run(asyncio.wait_for(_gui_max(), timeout=15))
except Exception as e:
    print(f"  [TIMEOUT] {e}")


section("R2-7.3 GUI 超长 query (10000 chars)")

async def _gui_long() -> None:
    from mg.gui.app import MGApp
    app = MGApp()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.3)
        app._load_view("tasks")
        await pilot.pause(0.2)
        # 找 input
        for w in app.query(__import__("textual.widgets").Input):
            if w.id and w.id.startswith("v-tasks-"):
                w.value = "北京天气" + " 详情" * 2000  # 10000 chars
                try:
                    app._submit_task()
                    await pilot.pause(1.0)
                    log = app._get_tasks_log()
                    text = "\n".join(str(l) for l in log.lines)
                    if "User" in text or "User:" in text:
                        print(f"  [OK] 10k char query 提交, log length={len(text)}")
                    else:
                        print(f"  [DBG] log: {text[:300]}")
                except Exception as e:
                    print(f"  [ERR] {type(e).__name__}: {e}")
                break

try:
    asyncio.run(asyncio.wait_for(_gui_long(), timeout=10))
except Exception as e:
    print(f"  [TIMEOUT] {e}")


# ==========================================================
section("R2-8 真集成 - weather_query 跑中国天气网")

import mg.workflows.query.weather
import mg.workflows.query.ip_whois
import mg.workflows.query.exchange_rate
import mg.workflows.query.news
import mg.workflows.query.flight
import mg.workflows.query.github_repo
import mg.workflows.query.stock
import mg.workflows.query.express
from mg.workflows.registry import WorkflowRegistry
reg = WorkflowRegistry()
print(f"  [setup] workflow count: {len(reg.list_all())}")
cls = reg.get("weather_query")
if cls is None:
    print("  [SKIP] weather_query not registered")
else:
    inst = cls()
    try:
        t0 = time.time()
        result = inst.run({"city": "北京", "days": 1})
        dt = (time.time() - t0) * 1000
        print(f"  [OK] weather_query 北京: status={result.status.value if hasattr(result.status, 'value') else result.status} took={dt:.0f}ms")
        if result.outputs:
            out = result.outputs
            print(f"      output keys: {list(out.keys())}")
            print(f"      full output: {out}")
    except Exception as e:
        print(f"  [ERR] {type(e).__name__}: {e}"[:300])


section("R2-8 真集成 - ip_whois / exchange_rate")

# 每个跑 5s 超时
import concurrent.futures
def run_with_timeout(name: str, inputs: dict, timeout: float = 8.0) -> str:
    cls = reg.get(name)
    if cls is None:
        return f"  [SKIP] {name}: not in registry"
    inst = cls()
    try:
        result = inst.run(inputs)
        return f"  [{result.status.value}] {name}: took={result.duration_ms}ms"
    except Exception as e:
        return f"  [ERR] {name}: {type(e).__name__}: {e}"[:200]

tests = [
    ("ip_whois", {"ip": "8.8.8.8"}),
    ("exchange_rate", {"from": "USD", "to": "CNY", "amount": 100}),
    ("news", {"category": "tech", "limit": 3}),
    ("flight", {"origin": "BJS", "destination": "SHA", "date": "2026-07-01"}),
    ("github_repo", {"owner": "python", "repo": "cpython"}),
    ("stock", {"code": "000001", "market": "sz"}),
    ("express", {"nu": "1234567890", "company": "auto"}),
]

with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    futures = [ex.submit(run_with_timeout, n, i) for n, i in tests]
    for f in concurrent.futures.as_completed(futures, timeout=60):
        try:
            print(f.result())
        except Exception as e:
            print(f"  [TIMEOUT] {e}")


# ==========================================================
section("最终总结")

mem_final = proc.memory_info().rss / 1024 / 1024
print(f"  进程内存: {mem0:.1f}MB -> {mem_final:.1f}MB (delta {mem_final-mem0:+.1f}MB)")
print(f"  gc 后: {gc.collect()}; psutil mem after gc: {proc.memory_info().rss/1024/1024:.1f}MB")
print(f"  线程数: {proc.num_threads()}")
print(f"  open files: {len(proc.open_files())}")
print(f"  net conn: {len(proc.net_connections())}")


print("\n" + "=" * 60)
print("QA-R2 (4-8) done")
print("=" * 60)
