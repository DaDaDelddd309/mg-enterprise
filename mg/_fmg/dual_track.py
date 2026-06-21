"""
MG CPU/GPU双轨引擎
自动检测硬件 -> 选择最优推理后端 -> 按需热切换
"""
import os
import sys
import time
import ctypes
import logging
import subprocess
import platform
from enum import Enum
from typing import Optional, Dict, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger("mg.dual_track")


class ComputeBackend(Enum):
    """计算后端类型"""
    CPU = "cpu"
    CUDA = "cuda"
    VULKAN = "vulkan"
    METAL = "metal"
    AUTO = "auto"


@dataclass
class GPUInfo:
    """GPU硬件信息"""
    name: str = "Unknown"
    vram_total_mb: int = 0
    vram_free_mb: int = 0
    cuda_version: str = ""
    cuda_available: bool = False
    compute_capability: str = ""


@dataclass
class TrackConfig:
    """推理轨道配置"""
    backend: ComputeBackend
    gpu_layers: int = 0
    threads: int = 8
    threads_batch: int = 8
    context_size: int = 4096
    batch_size: int = 512
    description: str = ""


@dataclass
class TrackState:
    """轨道运行时状态"""
    active: bool = False
    backend: ComputeBackend = ComputeBackend.CPU
    loaded_model: str = ""
    server_port: int = 0
    server_process: Optional[subprocess.Popen] = None
    started_at: float = 0.0
    tokens_generated: int = 0
    last_switch_time: float = 0.0


class DualTrackEngine:
    """
    CPU/GPU双轨引擎
    
    负责:
    1. 硬件检测与能力评估
    2. 自动选择最优后端
    3. 模型加载与轨道管理
    4. 按需热切换
    """

    def __init__(self, config):
        self.config = config
        self.gpu_info = GPUInfo()
        self.tracks: Dict[ComputeBackend, TrackConfig] = {}
        self.state = TrackState()
        self._detect_hardware()
        self._build_tracks()

    def _detect_hardware(self):
        """检测系统硬件能力"""
        # CPU信息
        cpu_count = os.cpu_count() or 4
        logger.info(f"CPU: {cpu_count} cores, {platform.processor()}")

        # GPU检测 - Windows NVIDIA
        if sys.platform == "win32":
            self._detect_nvidia_windows()
        elif sys.platform == "darwin":
            self._detect_apple_silicon()
        else:
            self._detect_linux_gpu()

        if self.gpu_info.cuda_available:
            logger.info(
                f"GPU: {self.gpu_info.name}, "
                f"VRAM: {self.gpu_info.vram_total_mb}MB, "
                f"CUDA: {self.gpu_info.cuda_version}"
            )
        else:
            logger.info("No CUDA-capable GPU detected, running in CPU mode")

    def _detect_nvidia_windows(self):
        """Windows NVIDIA GPU检测 (使用nvidia-smi)"""
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,memory.free,compute_cap",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0 and result.stdout.strip():
                parts = result.stdout.strip().split(",")
                if len(parts) >= 3:
                    self.gpu_info.name = parts[0].strip()
                    self.gpu_info.vram_total_mb = int(float(parts[1].strip()))
                    self.gpu_info.vram_free_mb = int(float(parts[2].strip()))
                    if len(parts) >= 4:
                        self.gpu_info.compute_capability = parts[3].strip()
                    self.gpu_info.cuda_available = True
        except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
            pass

        # 通过nvidia-smi获取CUDA版本
        if self.gpu_info.cuda_available:
            try:
                result = subprocess.run(
                    ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    self.gpu_info.cuda_version = result.stdout.strip()
            except Exception:
                pass

    def _detect_apple_silicon(self):
        """macOS Apple Silicon检测"""
        try:
            result = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"],
                                    capture_output=True, text=True, timeout=5)
            if "Apple" in result.stdout:
                self.gpu_info.name = "Apple Silicon"
                self.gpu_info.cuda_available = False
                # M系列芯片通过Metal加速
        except Exception:
            pass

    def _detect_linux_gpu(self):
        """Linux GPU检测"""
        try:
            result = subprocess.run(["nvidia-smi"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                self.gpu_info.cuda_available = True
        except Exception:
            pass

    def _build_tracks(self):
        """构建可用推理轨道"""
        cfg = self.config

        # CPU轨道 - 始终可用
        self.tracks[ComputeBackend.CPU] = TrackConfig(
            backend=ComputeBackend.CPU,
            gpu_layers=0,
            threads=cfg.get("llm", "cpu", "threads", default=8),
            threads_batch=cfg.get("llm", "cpu", "threads_batch", default=8),
            context_size=cfg.get("llm", "cpu", "context_size", default=4096),
            batch_size=cfg.get("llm", "cpu", "batch_size", default=512),
            description=f"CPU ({os.cpu_count() or 4} threads)"
        )

        # GPU轨道 - 仅当硬件支持
        if self.gpu_info.cuda_available:
            min_vram = cfg.get("dual_track", "min_vram_gb", default=4.0)
            if self.gpu_info.vram_free_mb >= min_vram * 1024:
                self.tracks[ComputeBackend.CUDA] = TrackConfig(
                    backend=ComputeBackend.CUDA,
                    gpu_layers=cfg.get("llm", "gpu", "gpu_layers", default=99),
                    threads=cfg.get("llm", "gpu", "threads", default=4),
                    threads_batch=cfg.get("llm", "gpu", "threads", default=4),
                    context_size=cfg.get("llm", "gpu", "context_size", default=8192),
                    batch_size=cfg.get("llm", "gpu", "batch_size", default=1024),
                    description=f"CUDA ({self.gpu_info.name}, {self.gpu_info.vram_free_mb}MB free)"
                )
                logger.info(f"GPU track available: {self.tracks[ComputeBackend.CUDA].description}")
            else:
                logger.warning(
                    f"GPU VRAM insufficient: {self.gpu_info.vram_free_mb}MB < {min_vram * 1024}MB required"
                )

    def select_backend(self, model_size_gb: float = 0) -> ComputeBackend:
        """
        自动选择最佳计算后端

        Args:
            model_size_gb: 模型大小(GB), 用于VRAM适配判断

        Returns:
            推荐的计算后端
        """
        auto_select = self.config.get("dual_track", "auto_select", default=True)
        prefer_gpu = self.config.get("dual_track", "prefer_gpu", default=True)

        if not auto_select:
            return ComputeBackend.CPU

        # 检查GPU是否可用且有足够空间
        if ComputeBackend.CUDA in self.tracks and prefer_gpu:
            gpu_track = self.tracks[ComputeBackend.CUDA]
            # 估算VRAM需求: 模型大小 + KV缓存 + 计算缓冲
            estimated_vram = (model_size_gb * 1024) + (gpu_track.context_size * 0.05) + 200
            if self.gpu_info.vram_free_mb >= estimated_vram:
                # 关键检查: llama.cpp 是否有 CUDA 后端 DLL
                if self._check_llama_cpp_cuda_support():
                    logger.info(f"Auto-selected GPU backend (VRAM: {self.gpu_info.vram_free_mb}MB >= {estimated_vram:.0f}MB)")
                    return ComputeBackend.CUDA
                else:
                    logger.info("GPU detected but llama.cpp lacks CUDA backend, falling back to CPU")
            else:
                logger.info(f"GPU VRAM insufficient for model, falling back to CPU")

        logger.info("Auto-selected CPU backend")
        return ComputeBackend.CPU

    def _check_llama_cpp_cuda_support(self) -> bool:
        """检查 llama.cpp 是否有 CUDA 后端"""
        # 检查 vendor/llama.cpp 目录下是否有 ggml-cuda DLL
        from .config import PROJECT_ROOT
        vendor_dir = PROJECT_ROOT / "vendor" / "llama.cpp"
        if vendor_dir.exists():
            for f in vendor_dir.iterdir():
                name_lower = f.name.lower()
                if "cuda" in name_lower and f.suffix.lower() == ".dll":
                    return True
        return False

    def get_llama_server_args(self, backend: ComputeBackend, model_path: str, port: int) -> list:
        """生成llama-server启动参数"""
        track = self.tracks.get(backend, self.tracks[ComputeBackend.CPU])

        args = [
            "-m", model_path,
            "--port", str(port),
            "--host", "127.0.0.1",
            "-c", str(track.context_size),
            "-b", str(track.batch_size),
            "-t", str(track.threads),
            "-tb", str(track.threads_batch),
            "--no-webui",  # 我们有自己的UI
        ]

        # GPU offload: 只在 CUDA 后端且有 CUDA ggml 后端时才加 -ngl
        if backend == ComputeBackend.CUDA:
            args.extend(["-ngl", str(track.gpu_layers)])
        else:
            # CPU模式: 明确指定0层GPU offload
            args.extend(["-ngl", "0"])

        return args

    def can_switch(self) -> bool:
        """检查是否允许热切换"""
        cooldown = self.config.get("dual_track", "switch_cooldown", default=30)
        elapsed = time.time() - self.state.last_switch_time
        if elapsed < cooldown:
            logger.debug(f"Switch cooldown: {cooldown - elapsed:.0f}s remaining")
            return False
        return True

    @property
    def available_backends(self) -> list:
        return list(self.tracks.keys())

    @property
    def has_gpu(self) -> bool:
        return ComputeBackend.CUDA in self.tracks

    def get_status(self) -> dict:
        """获取引擎状态报告"""
        return {
            "active_backend": self.state.backend.value,
            "gpu_name": self.gpu_info.name,
            "vram_total_mb": self.gpu_info.vram_total_mb,
            "vram_free_mb": self.gpu_info.vram_free_mb,
            "cuda_version": self.gpu_info.cuda_version,
            "available_backends": [b.value for b in self.tracks.keys()],
            "loaded_model": self.state.loaded_model,
            "tokens_generated": self.state.tokens_generated,
            "uptime": time.time() - self.state.started_at if self.state.started_at else 0,
        }
