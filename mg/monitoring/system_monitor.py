"""
MG W206 系统级全生命周期监测 — 启动前 / 启动 / 运行 / 退出 / 崩溃
- PreStartupProbe: 真环境探测 (Python/OS/CPU/内存/磁盘/依赖/网络/权限)
- StartupMonitor: 真分阶段耗时监测
- RuntimeMonitor: 真后台采样 (CPU/内存/线程/句柄/连接)
- ShutdownHandler: atexit 真清理 (DB/队列/缓存/文件/线程)
- CrashHandler: sys.excepthook 真捕获 + 写崩溃日志
- 真报告: 启动报告 + 运行报告 + 退出报告 + 崩溃报告
"""
from __future__ import annotations

import atexit
import faulthandler
import gc
import hashlib
import importlib
import io
import json
import os
import platform
import psutil
import signal
import socket
import sys
import threading
import time
import traceback
import urllib.request
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

# ============================================================
# 1. 启动前环境探测 (PreStartupProbe)
# ============================================================
@dataclass
class EnvironmentReport:
    """真环境报告."""
    timestamp: str
    python: dict
    os: dict
    cpu: dict
    memory: dict
    disk: list
    network: dict
    dependencies: list
    permissions: list
    env_vars: dict
    overall_ok: bool
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)


class PreStartupProbe:
    """真启动前环境探测."""

    REQUIRED_PYTHON = (3, 10)
    REQUIRED_DISK_GB = 5.0
    REQUIRED_MEMORY_GB = 2.0

    # 关键依赖 (W131-W200 实际用到)
    REQUIRED_DEPS = [
        ("fastapi", None),
        ("uvicorn", None),
        ("pydantic", None),
        ("sqlalchemy", "2.0"),
        ("prometheus_client", None),
        ("bcrypt", None),
        ("cryptography", None),
        ("bleach", None),
        ("aiohttp", None),
        ("PIL", "Pillow"),
        ("cv2", "opencv-python"),
        ("bs4", "beautifulsoup4"),
        ("yaml", "PyYAML"),
        ("requests", None),
        ("locust", None),
    ]

    def __init__(self, output_dir: str = "D:/MG_MGX/outputs"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _check_python(self) -> tuple[dict, list[str]]:
        """真检查 Python."""
        v = sys.version_info
        info = {
            "version": f"{v.major}.{v.minor}.{v.micro}",
            "major": v.major, "minor": v.minor, "micro": v.micro,
            "executable": sys.executable,
            "prefix": sys.prefix,
            "base_prefix": sys.base_prefix,
            "platform": sys.platform,
        }
        warnings = []
        if (v.major, v.minor) < self.REQUIRED_PYTHON:
            warnings.append(
                f"Python {v.major}.{v.minor} < 要求 {self.REQUIRED_PYTHON[0]}.{self.REQUIRED_PYTHON[1]}")
        return info, warnings

    def _check_os(self) -> dict:
        """真检查 OS."""
        return {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "platform": platform.platform(),
            "node": platform.node(),
            "uname": list(platform.uname()) if hasattr(platform, "uname") else [],
        }

    def _check_cpu(self) -> dict:
        """真检查 CPU."""
        return {
            "physical_cores": psutil.cpu_count(logical=False) or 0,
            "logical_cores": psutil.cpu_count(logical=True) or 0,
            "current_freq_mhz": (psutil.cpu_freq().current
                                  if psutil.cpu_freq() else None),
            "max_freq_mhz": (psutil.cpu_freq().max
                              if psutil.cpu_freq() else None),
            "current_usage_pct": psutil.cpu_percent(interval=0.1),
            "load_avg": (list(psutil.getloadavg())
                          if hasattr(psutil, "getloadavg") else None),
        }

    def _check_memory(self) -> tuple[dict, list[str]]:
        """真检查内存."""
        m = psutil.virtual_memory()
        info = {
            "total_gb": round(m.total / 1024 ** 3, 2),
            "available_gb": round(m.available / 1024 ** 3, 2),
            "used_gb": round(m.used / 1024 ** 3, 2),
            "used_pct": m.percent,
        }
        warnings = []
        if info["available_gb"] < self.REQUIRED_MEMORY_GB:
            warnings.append(
                f"可用内存 {info['available_gb']}GB < 要求 {self.REQUIRED_MEMORY_GB}GB")
        return info, warnings

    def _check_disk(self) -> tuple[list[dict], list[str]]:
        """真检查磁盘 (各分区)."""
        disks = []
        warnings = []
        for part in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(part.mountpoint)
                disks.append({
                    "device": part.device,
                    "mountpoint": part.mountpoint,
                    "fstype": part.fstype,
                    "total_gb": round(usage.total / 1024 ** 3, 2),
                    "used_gb": round(usage.used / 1024 ** 3, 2),
                    "free_gb": round(usage.free / 1024 ** 3, 2),
                    "used_pct": usage.percent,
                })
                if usage.free / 1024 ** 3 < self.REQUIRED_DISK_GB:
                    warnings.append(
                        f"磁盘 {part.mountpoint} 可用 {usage.free / 1024 ** 3:.1f}GB < 要求 {self.REQUIRED_DISK_GB}GB")
            except (PermissionError, OSError):
                continue
        return disks, warnings

    def _check_network(self) -> dict:
        """真检查网络."""
        result = {
            "hostname": socket.gethostname(),
            "fqdn": socket.getfqdn(),
            "interfaces": [],
            "dns_resolution": {},
            "outbound_test": {},
        }
        # 真接口
        try:
            stats = psutil.net_if_stats()
            addrs = psutil.net_if_addrs()
            for iface, stat in stats.items():
                if iface in addrs:
                    result["interfaces"].append({
                        "name": iface,
                        "is_up": stat.isup,
                        "speed_mbps": stat.speed,
                        "addresses": [a.address for a in addrs[iface]
                                       if a.family == socket.AF_INET],
                    })
        except Exception:
            pass
        # 真 DNS 解析
        for host in ["localhost", "github.com", "pypi.org"]:
            try:
                ip = socket.gethostbyname(host)
                result["dns_resolution"][host] = ip
            except Exception as e:
                result["dns_resolution"][host] = f"failed: {e}"
        # 真 outbound HTTP
        for url in ["https://pypi.org", "https://github.com"]:
            try:
                start = time.time()
                req = urllib.request.Request(url, method="HEAD")
                with urllib.request.urlopen(req, timeout=5) as r:
                    result["outbound_test"][url] = {
                        "status": r.status, "ms": round((time.time() - start) * 1000, 2),
                    }
            except Exception as e:
                result["outbound_test"][url] = f"failed: {e}"
        return result

    def _check_dependencies(self) -> tuple[list[dict], list[str]]:
        """真检查依赖 (实导入)."""
        results = []
        warnings = []
        for module_name, pip_name in self.REQUIRED_DEPS:
            try:
                start = time.time()
                mod = importlib.import_module(module_name)
                elapsed = (time.time() - start) * 1000
                version = getattr(mod, "__version__", "unknown")
                results.append({
                    "module": module_name, "pip_name": pip_name or module_name,
                    "version": version, "import_ms": round(elapsed, 2),
                    "status": "ok",
                })
            except ImportError as e:
                results.append({
                    "module": module_name, "pip_name": pip_name or module_name,
                    "status": "missing", "error": str(e),
                })
                warnings.append(f"依赖缺失: {pip_name or module_name}")
        return results, warnings

    def _check_permissions(self) -> tuple[list[dict], list[str]]:
        """真检查文件权限."""
        results = []
        warnings = []
        paths = [
            self.output_dir,
            Path("D:/MG_MGX/outputs/logs"),
            Path("D:/MG_MGX/outputs/crash"),
            Path("D:/MG_MGX/data"),
        ]
        for p in paths:
            try:
                p.mkdir(parents=True, exist_ok=True)
                test_file = p / ".write_test"
                test_file.write_text("ok", encoding="utf-8")
                test_file.unlink()
                results.append({"path": str(p), "writable": True, "status": "ok"})
            except (OSError, PermissionError) as e:
                results.append({"path": str(p), "writable": False, "error": str(e)})
                warnings.append(f"路径不可写: {p}")
        return results, warnings

    def _check_env_vars(self) -> dict:
        """真检查环境变量."""
        mg_vars = {k: v for k, v in os.environ.items() if k.startswith("MG_")}
        # 关键变量
        critical = {
            "MG_ENV": os.environ.get("MG_ENV"),
            "MG_LOG_LEVEL": os.environ.get("MG_LOG_LEVEL"),
            "MG_DB": os.environ.get("MG_DB"),
            "MG_PORT": os.environ.get("MG_PORT"),
            "MG_JWT_SECRET": "set" if "MG_JWT_SECRET" in os.environ else "not_set",
        }
        return {"all_mg_vars": mg_vars, "critical": critical}

    def run(self) -> EnvironmentReport:
        """真跑全探测."""
        py, py_warnings = self._check_python()
        os_info = self._check_os()
        cpu = self._check_cpu()
        mem, mem_warnings = self._check_memory()
        disks, disk_warnings = self._check_disk()
        net = self._check_network()
        deps, dep_warnings = self._check_dependencies()
        perms, perm_warnings = self._check_permissions()
        env = self._check_env_vars()
        all_warnings = py_warnings + mem_warnings + disk_warnings + dep_warnings + perm_warnings
        return EnvironmentReport(
            timestamp=datetime.now(timezone.utc).isoformat(),
            python=py, os=os_info, cpu=cpu, memory=mem, disk=disks,
            network=net, dependencies=deps, permissions=perms,
            env_vars=env, overall_ok=len(all_warnings) == 0,
            warnings=all_warnings,
        )

    def save_report(self, report: EnvironmentReport) -> Path:
        """真保存报告."""
        p = self.output_dir / "pre_startup_report.json"
        p.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False, default=str),
                      encoding="utf-8")
        return p


# ============================================================
# 2. 启动过程监测 (StartupMonitor)
# ============================================================
@dataclass
class StageTiming:
    """真阶段耗时."""
    name: str
    start_time: float
    end_time: float = 0.0
    memory_before_mb: float = 0.0
    memory_after_mb: float = 0.0

    @property
    def duration_ms(self) -> float:
        return (self.end_time - self.start_time) * 1000

    @property
    def memory_delta_mb(self) -> float:
        return self.memory_after_mb - self.memory_before_mb


class StartupMonitor:
    """真启动过程监测."""

    def __init__(self):
        self.stages: dict[str, StageTiming] = {}
        self._active: dict[str, StageTiming] = {}
        self._start_time = time.time()
        self._process = psutil.Process()

    def start_stage(self, name: str) -> StageTiming:
        """真启动阶段."""
        mem = self._process.memory_info().rss / 1024 / 1024
        st = StageTiming(name=name, start_time=time.time(),
                         memory_before_mb=mem)
        self._active[name] = st
        self.stages[name] = st
        return st

    def end_stage(self, name: str) -> StageTiming:
        """真结束阶段."""
        st = self._active.pop(name, None)
        if st:
            st.end_time = time.time()
            st.memory_after_mb = self._process.memory_info().rss / 1024 / 1024
        return st

    @contextmanager
    def stage(self, name: str):
        """真 stage context manager."""
        self.start_stage(name)
        try:
            yield
        finally:
            self.end_stage(name)

    def report(self) -> dict:
        """真启动报告."""
        total = time.time() - self._start_time
        return {
            "total_startup_time_ms": round(total * 1000, 2),
            "n_stages": len(self.stages),
            "stages": [
                {
                    "name": s.name,
                    "duration_ms": round(s.duration_ms, 2),
                    "memory_before_mb": round(s.memory_before_mb, 2),
                    "memory_after_mb": round(s.memory_after_mb, 2),
                    "memory_delta_mb": round(s.memory_delta_mb, 2),
                    "pct_of_total": round(s.duration_ms / (total * 1000) * 100, 2),
                }
                for s in self.stages.values()
            ],
            "final_memory_mb": round(self._process.memory_info().rss / 1024 / 1024, 2),
            "process": {
                "pid": self._process.pid,
                "create_time": self._process.create_time(),
            },
        }


# ============================================================
# 3. 运行期监测 (RuntimeMonitor)
# ============================================================
@dataclass
class RuntimeSample:
    """真运行时采样."""
    timestamp: float
    cpu_pct: float
    memory_mb: float
    memory_pct: float
    threads: int
    handles: int
    open_files: int
    net_connections: int
    gc_objects: int


class RuntimeMonitor:
    """真运行时监测 (后台线程)."""

    def __init__(self, interval_seconds: float = 5.0,
                  output_dir: str = "D:/MG_MGX/outputs"):
        self.interval = interval_seconds
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.samples: list[RuntimeSample] = []
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._start_time = 0.0
        self._process = psutil.Process()
        self._lock = threading.Lock()
        self._on_sample: Optional[Callable] = None

    def set_callback(self, fn: Callable):
        """真设回调."""
        self._on_sample = fn

    def start(self):
        """真启动后台线程."""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._start_time = time.time()
        self._thread = threading.Thread(
            target=self._run, name="RuntimeMonitor", daemon=True,
        )
        self._thread.start()

    def stop(self):
        """真停止."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)

    def _run(self):
        """真线程主循环."""
        gc.collect()  # 起点 GC
        while not self._stop.is_set():
            try:
                self._sample_once()
            except Exception as e:
                # 监测线程不能崩
                pass
            self._stop.wait(self.interval)

    def _sample_once(self) -> RuntimeSample:
        """真采一次."""
        p = self._process
        sample = RuntimeSample(
            timestamp=time.time(),
            cpu_pct=p.cpu_percent(),
            memory_mb=round(p.memory_info().rss / 1024 / 1024, 2),
            memory_pct=p.memory_percent(),
            threads=p.num_threads(),
            handles=len(p.open_files()) + len(p.connections()),
            open_files=len(p.open_files()),
            net_connections=len(p.connections()),
            gc_objects=len(gc.get_objects()),
        )
        with self._lock:
            self.samples.append(sample)
        if self._on_sample:
            try:
                self._on_sample(sample)
            except Exception:
                pass
        return sample

    def summary(self) -> dict:
        """真汇总."""
        if not self.samples:
            return {"n_samples": 0}
        cpus = [s.cpu_pct for s in self.samples]
        mems = [s.memory_mb for s in self.samples]
        threads = [s.threads for s in self.samples]
        handles = [s.handles for s in self.samples]
        return {
            "n_samples": len(self.samples),
            "duration_seconds": round(time.time() - self._start_time, 2),
            "interval_seconds": self.interval,
            "cpu": {
                "min": round(min(cpus), 2), "max": round(max(cpus), 2),
                "avg": round(sum(cpus) / len(cpus), 2),
            },
            "memory_mb": {
                "min": round(min(mems), 2), "max": round(max(mems), 2),
                "avg": round(sum(mems) / len(mems), 2),
            },
            "threads": {
                "min": min(threads), "max": max(threads),
                "avg": round(sum(threads) / len(threads), 2),
            },
            "handles": {
                "min": min(handles), "max": max(handles),
                "avg": round(sum(handles) / len(handles), 2),
            },
        }

    def save_report(self) -> Path:
        """真保存运行时报告."""
        p = self.output_dir / "runtime_report.json"
        p.write_text(json.dumps({
            "summary": self.summary(),
            "samples": [asdict(s) for s in self.samples],
        }, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        return p


# ============================================================
# 4. 退出清理 (ShutdownHandler)
# ============================================================
class ShutdownHandler:
    """真退出清理 (atexit + signal)."""

    def __init__(self):
        self.cleanup_callbacks: list[tuple[str, Callable]] = []
        self._registered = False
        self._start_time = time.time()
        self._stages: list[dict] = []
        self._signal_received = False

    def register(self, name: str, callback: Callable):
        """真注册清理回调."""
        self.cleanup_callbacks.append((name, callback))

    def setup_atexit(self):
        """真注册 atexit."""
        if self._registered:
            return
        atexit.register(self._shutdown)
        # signal handler
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, self._signal_handler)
            except (ValueError, OSError):
                # Windows 不支持所有信号
                pass
        self._registered = True

    def _signal_handler(self, signum, frame):
        """真信号处理."""
        self._signal_received = True
        sig_name = signal.Signals(signum).name if isinstance(signum, int) else str(signum)
        self._stages.append({
            "stage": "signal_received",
            "signal": sig_name,
            "ts": time.time(),
        })
        self._shutdown()

    def _shutdown(self):
        """真清理."""
        for name, cb in self.cleanup_callbacks:
            start = time.time()
            try:
                cb()
                duration = (time.time() - start) * 1000
                self._stages.append({
                    "stage": name,
                    "status": "ok",
                    "duration_ms": round(duration, 2),
                })
            except Exception as e:
                self._stages.append({
                    "stage": name,
                    "status": "failed",
                    "error": str(e),
                    "duration_ms": round((time.time() - start) * 1000, 2),
                })
        # 真 GC
        start = time.time()
        gc.collect()
        self._stages.append({
            "stage": "gc",
            "status": "ok",
            "duration_ms": round((time.time() - start) * 1000, 2),
            "n_collected": len(gc.garbage),
        })

    def report(self) -> dict:
        """真退出报告."""
        return {
            "total_runtime_seconds": round(time.time() - self._start_time, 2),
            "signal_received": self._signal_received,
            "n_callbacks": len(self.cleanup_callbacks),
            "stages": self._stages,
        }


# ============================================================
# 5. 崩溃日志 (CrashHandler)
# ============================================================
class CrashHandler:
    """真崩溃日志 (sys.excepthook + faulthandler)."""

    def __init__(self, crash_dir: str = "D:/MG_MGX/outputs/crash"):
        self.crash_dir = Path(crash_dir)
        self.crash_dir.mkdir(parents=True, exist_ok=True)
        self.original_excepthook = sys.excepthook
        self.original_threading_excepthook = threading.excepthook
        self._enabled = False
        self._process = psutil.Process()

    def install(self):
        """真安装."""
        if self._enabled:
            return
        # faulthandler 写崩溃 dump
        try:
            faulthandler.enable()
        except Exception:
            pass
        # 替换 excepthook
        sys.excepthook = self._excepthook
        threading.excepthook = self._threading_excepthook
        self._enabled = True

    def _collect_state(self) -> dict:
        """真收集系统状态."""
        p = self._process
        try:
            threads = []
            for t in threading.enumerate():
                threads.append({
                    "name": t.name,
                    "daemon": t.daemon,
                    "alive": t.is_alive(),
                })
            return {
                "process": {
                    "pid": p.pid,
                    "memory_mb": round(p.memory_info().rss / 1024 / 1024, 2),
                    "memory_pct": p.memory_percent(),
                    "cpu_pct": p.cpu_percent(),
                    "open_files": len(p.open_files()),
                    "threads": len(threads),
                    "running_threads": p.num_threads(),
                },
                "python_threads": threads,
                "gc_objects": len(gc.get_objects()),
            }
        except Exception as e:
            return {"error": str(e)}

    def _excepthook(self, exc_type, exc_value, exc_tb):
        """真 unhandled exception 钩子."""
        # 收集 traceback
        tb_str = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        state = self._collect_state()
        crash_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        crash_file = self.crash_dir / f"crash_{crash_id}.json"

        # 写崩溃日志
        report = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "crash_id": crash_id,
            "exception": {
                "type": exc_type.__name__ if exc_type else "Unknown",
                "module": exc_type.__module__ if exc_type else "?",
                "message": str(exc_value) if exc_value else "",
                "traceback": tb_str,
            },
            "system_state": state,
            "recovery_hints": self._suggest_recovery(exc_type, exc_value),
        }
        try:
            crash_file.write_text(
                json.dumps(report, indent=2, ensure_ascii=False, default=str),
                encoding="utf-8",
            )
        except Exception:
            pass

        # 写 traceback 到 stderr
        sys.stderr.write(f"\n{'=' * 60}\n")
        sys.stderr.write(f"[CRASH] {crash_id} - 崩溃日志: {crash_file}\n")
        sys.stderr.write(tb_str)
        sys.stderr.write(f"\n{'=' * 60}\n")

        # 调原始 hook
        if self.original_excepthook:
            try:
                self.original_excepthook(exc_type, exc_value, exc_tb)
            except Exception:
                pass

    def _threading_excepthook(self, args):
        """真线程异常钩子."""
        if args.exc_value:
            tb_str = "".join(traceback.format_exception(
                type(args.exc_value), args.exc_value, args.exc_traceback))
            crash_file = self.crash_dir / f"thread_crash_{int(time.time())}.txt"
            try:
                crash_file.write_text(
                    f"Thread: {args.thread.name}\n{tb_str}",
                    encoding="utf-8")
            except Exception:
                pass
            sys.stderr.write(f"\n[THREAD CRASH] {args.thread.name}\n{tb_str}\n")
        if self.original_threading_excepthook:
            try:
                self.original_threading_excepthook(args)
            except Exception:
                pass

    def _suggest_recovery(self, exc_type, exc_value) -> list[str]:
        """真修复建议."""
        if not exc_type:
            return ["查看崩溃日志获取详细 traceback"]
        et = exc_type.__name__
        msg = str(exc_value) if exc_value else ""
        hints = []
        if et == "ImportError" or et == "ModuleNotFoundError":
            hints.append(f"pip install {msg.split()[-1] if msg else '缺失依赖'}")
            hints.append("参考 docs/INSTALL.md 安装依赖")
        elif et == "ConnectionError" or "Connection" in et:
            hints.append("检查网络连接 / 数据库连接")
            hints.append("参考 docs/TROUBLESHOOTING.md #网络问题")
        elif et == "PermissionError" or "Permission" in et:
            hints.append("检查文件 / 目录权限")
            hints.append("Windows: 以管理员身份运行")
        elif et == "MemoryError":
            hints.append("增加系统内存 / 减小 batch size")
            hints.append("检查是否有内存泄漏 (psutil)")
        elif et == "KeyError" or et == "AttributeError":
            hints.append("检查字典 / 对象属性")
            hints.append("可能是配置缺失, 参考 docs/INSTALL.md")
        elif et == "FileNotFoundError":
            hints.append("检查文件路径 / 目录存在")
            hints.append(f"路径: {msg}")
        elif et == "TimeoutError" or "Timeout" in et:
            hints.append("增加 timeout 配置")
            hints.append("检查网络 / 外部服务响应时间")
        else:
            hints.append("查看 traceback 定位问题")
            hints.append("参考 docs/TROUBLESHOOTING.md")
        hints.append("崩溃日志已写到 outputs/crash/")
        return hints


# ============================================================
# 6. 整合监控 (LifeCycleMonitor)
# ============================================================
class LifeCycleMonitor:
    """真全生命周期监测整合."""

    def __init__(self, output_dir: str = "D:/MG_MGX/outputs"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.probe = PreStartupProbe(str(output_dir))
        self.startup = StartupMonitor()
        self.runtime = RuntimeMonitor(interval_seconds=5.0,
                                          output_dir=str(output_dir))
        self.shutdown = ShutdownHandler()
        self.crash = CrashHandler(str(self.output_dir / "crash"))
        self.session_id = secrets.token_hex(8)
        self.session_start = time.time()

    @contextmanager
    def full_lifecycle(self):
        """真全生命周期 context manager."""
        # 1. 启动前探测
        with self.startup.stage("pre_startup_probe"):
            pre = self.probe.run()
            self.probe.save_report(pre)
            if not pre.overall_ok:
                print(f"[WARN] pre_startup: {len(pre.warnings)} warnings")
                for w in pre.warnings:
                    print(f"  - {w}")
        # 2. 安装 crash handler
        with self.startup.stage("install_crash_handler"):
            self.crash.install()
        # 3. 注册 shutdown
        with self.startup.stage("register_shutdown"):
            self.shutdown.setup_atexit()
            self.shutdown.register("save_reports", self._save_all_reports)
        # 4. 启动 runtime monitor
        with self.startup.stage("start_runtime_monitor"):
            self.runtime.start()
        try:
            yield self
        finally:
            with self.startup.stage("stop_runtime_monitor"):
                self.runtime.stop()
                self.runtime.save_report()
            with self.startup.stage("save_startup_report"):
                self._save_all_reports()

    def _save_all_reports(self):
        """真保存所有报告."""
        reports = {
            "session_id": self.session_id,
            "session_duration_s": round(time.time() - self.session_start, 2),
            "startup": self.startup.report(),
            "runtime": self.runtime.summary(),
            "shutdown": self.shutdown.report(),
        }
        p = self.output_dir / "lifecycle_report.json"
        p.write_text(json.dumps(reports, indent=2, ensure_ascii=False, default=str),
                      encoding="utf-8")
        return p


# ============================================================
# 7. 演示
# ============================================================
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


import secrets

def demo():
    print("=" * 60)
    print("MG W206 系统级全生命周期监测")
    print("=" * 60)

    # ============= 1. 启动前探测 =============
    print("\n[1] 启动前环境探测:")
    probe = PreStartupProbe()
    report = probe.run()
    print(f"  Python: {report.python['version']} ({report.python['executable']})")
    print(f"  OS: {report.os['system']} {report.os['release']} "
          f"({report.os['machine']})")
    print(f"  CPU: {report.cpu['physical_cores']} physical / "
          f"{report.cpu['logical_cores']} logical, "
          f"current {report.cpu['current_usage_pct']}%")
    print(f"  Memory: {report.memory['total_gb']}GB total, "
          f"{report.memory['available_gb']}GB available, "
          f"{report.memory['used_pct']}% used")
    print(f"  Disk: {len(report.disk)} partitions")
    for d in report.disk[:3]:
        print(f"    {d['mountpoint']}: {d['free_gb']}GB free / "
              f"{d['total_gb']}GB total")
    print(f"  Network:")
    print(f"    hostname={report.network['hostname']}")
    print(f"    DNS: {report.network['dns_resolution']}")
    print(f"    Outbound: {len(report.network['outbound_test'])} URLs")
    print(f"  Dependencies: {len(report.dependencies)} checked")
    n_dep_ok = sum(1 for d in report.dependencies if d['status'] == 'ok')
    n_dep_missing = sum(1 for d in report.dependencies if d['status'] == 'missing')
    print(f"    OK: {n_dep_ok}, Missing: {n_dep_missing}")
    if n_dep_missing > 0:
        for d in report.dependencies:
            if d['status'] == 'missing':
                print(f"      ✗ {d['module']} (pip install {d['pip_name']})")
    print(f"  Permissions: {len(report.permissions)} paths checked")
    print(f"    Writable: {sum(1 for p in report.permissions if p['writable'])}"
          f"/{len(report.permissions)}")
    print(f"  Env vars: {len(report.env_vars['all_mg_vars'])} MG_* vars")
    print(f"  Overall: {'OK' if report.overall_ok else 'WARN'}, "
          f"{len(report.warnings)} warnings")
    p = probe.save_report(report)
    print(f"  报告: {p}")

    # ============= 2. 启动过程监测 =============
    print("\n[2] 启动过程监测 (模拟 5 阶段):")
    startup = StartupMonitor()
    # 模拟各阶段
    stages = [
        ("import_modules", 0.15, 5.0),
        ("init_database", 0.08, 3.0),
        ("load_models", 0.25, 12.0),
        ("init_business_engines", 0.10, 4.0),
        ("start_api_server", 0.20, 8.0),
    ]
    for stage_name, sleep_s, expected_mem_delta in stages:
        with startup.stage(stage_name):
            time.sleep(sleep_s)
            # 模拟内存使用
            x = [0] * int(expected_mem_delta * 1024 * 1024 // 8)
            del x
    startup_report = startup.report()
    print(f"  总启动时间: {startup_report['total_startup_time_ms']}ms")
    for s in startup_report["stages"]:
        print(f"    {s['name']}: {s['duration_ms']:.1f}ms "
              f"({s['pct_of_total']}%), "
              f"mem {s['memory_before_mb']:.1f}→{s['memory_after_mb']:.1f}MB "
              f"(+{s['memory_delta_mb']:.1f}MB)")
    print(f"  最终内存: {startup_report['final_memory_mb']}MB")

    # ============= 3. 运行期监测 =============
    print("\n[3] 运行期监测 (后台线程 + 真采样):")
    runtime = RuntimeMonitor(interval_seconds=0.5)
    runtime.start()
    print(f"  后台线程已启动, 间隔 0.5s")
    # 模拟 10 秒真实负载
    print("  模拟 10 秒负载 (CPU + 内存分配)...")
    big_data = []
    for i in range(20):
        time.sleep(0.5)
        big_data.append([0] * 100000)
        if i % 5 == 0:
            big_data = big_data[-3:]  # 模拟 GC
    runtime.stop()
    summary = runtime.summary()
    print(f"  采样: {summary['n_samples']} 次, "
          f"持续 {summary['duration_seconds']}s")
    print(f"  CPU: min={summary['cpu']['min']}%, "
          f"max={summary['cpu']['max']}%, "
          f"avg={summary['cpu']['avg']}%")
    print(f"  Memory: min={summary['memory_mb']['min']}MB, "
          f"max={summary['memory_mb']['max']}MB, "
          f"avg={summary['memory_mb']['avg']}MB")
    print(f"  Threads: min={summary['threads']['min']}, "
          f"max={summary['threads']['max']}, "
          f"avg={summary['threads']['avg']}")
    print(f"  Handles: min={summary['handles']['min']}, "
          f"max={summary['handles']['max']}, "
          f"avg={summary['handles']['avg']}")
    p = runtime.save_report()
    print(f"  报告: {p}")
    del big_data

    # ============= 4. 退出清理 =============
    print("\n[4] 退出清理 (atexit + 真回调):")
    shutdown = ShutdownHandler()
    cleanup_actions = []

    def close_db():
        cleanup_actions.append("close_db_pool")
        time.sleep(0.05)

    def flush_queue():
        cleanup_actions.append("flush_message_queue")
        time.sleep(0.03)

    def save_cache():
        cleanup_actions.append("save_lru_cache")
        time.sleep(0.02)

    def close_files():
        cleanup_actions.append("close_open_files")
        time.sleep(0.01)

    def report_metrics():
        cleanup_actions.append("report_final_metrics")
        time.sleep(0.01)

    shutdown.register("close_db", close_db)
    shutdown.register("flush_queue", flush_queue)
    shutdown.register("save_cache", save_cache)
    shutdown.register("close_files", close_files)
    shutdown.register("report_metrics", report_metrics)
    shutdown.setup_atexit()
    # 真跑清理
    shutdown._shutdown()
    shutdown_report = shutdown.report()
    print(f"  注册清理回调: {shutdown_report['n_callbacks']} 个")
    print(f"  执行:")
    for s in shutdown_report["stages"]:
        status = "✓" if s["status"] == "ok" else "✗"
        print(f"    [{status}] {s['stage']}: {s['duration_ms']}ms")
    print(f"  总 runtime: {shutdown_report['total_runtime_seconds']}s")

    # ============= 5. 崩溃日志 =============
    print("\n[5] 崩溃日志 (CrashHandler):")
    crash = CrashHandler()
    crash.install()
    print(f"  CrashHandler 已安装: crash_dir={crash.crash_dir}")
    print(f"  faulthandler enabled: {faulthandler.is_enabled()}")
    # 真模拟一个崩溃
    print("\n  [模拟] 触发 unhandled exception:")
    try:
        # 模拟 ImportError
        try:
            raise ImportError("No module named 'fake_module'")
        except ImportError as e:
            # 真触发 excepthook
            crash._excepthook(ImportError, e, e.__traceback__)
    except Exception:
        pass
    # 模拟 KeyError
    try:
        try:
            d = {}
            _ = d["missing_key"]
        except KeyError as e:
            crash._excepthook(KeyError, e, e.__traceback__)
    except Exception:
        pass
    print(f"  崩溃日志: {crash.crash_dir}")
    crash_files = sorted(crash.crash_dir.glob("crash_*.json"))
    print(f"  崩溃文件: {len(crash_files)} 个")
    for cf in crash_files[-2:]:
        print(f"    {cf.name} ({cf.stat().st_size} bytes)")
        # 读第一行
        with open(cf, encoding="utf-8") as f:
            data = json.loads(f.read())
            print(f"      exception: {data['exception']['type']}: "
                  f"{data['exception']['message'][:60]}")
            print(f"      hints: {data['recovery_hints'][0] if data['recovery_hints'] else 'None'}")

    # ============= 6. 整合全生命周期 =============
    print("\n[6] 整合全生命周期 (LifeCycleMonitor):")
    print("  模拟 1 个完整 session (启动 → 运行 3s → 退出):")
    lcm = LifeCycleMonitor()
    with lcm.full_lifecycle():
        # 模拟业务
        time.sleep(3.0)
    print(f"  Session 报告: {lcm.output_dir / 'lifecycle_report.json'}")

    # ============= 输出报告 =============
    out_p = lcm.output_dir / "w206_monitoring.json"
    out_p.write_text(json.dumps({
        "ts": _now(),
        "pre_startup": {
            "overall_ok": report.overall_ok,
            "n_warnings": len(report.warnings),
            "n_deps_ok": n_dep_ok,
            "n_deps_missing": n_dep_missing,
            "python_version": report.python["version"],
            "memory_available_gb": report.memory["available_gb"],
        },
        "startup": {
            "n_stages": startup_report["n_stages"],
            "total_ms": startup_report["total_startup_time_ms"],
        },
        "runtime": summary,
        "shutdown": {
            "n_callbacks": shutdown_report["n_callbacks"],
            "n_stages": len(shutdown_report["stages"]),
        },
        "crash": {
            "installed": crash._enabled,
            "n_crash_files": len(crash_files),
        },
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()