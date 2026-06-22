# -*- coding: utf-8 -*-
r"""
W229 BBVR 远程算力控制器 — 通过 SSH 真启/停/查 BBVR 上的 llama-server

BBVR 配置 (Tailscale):
- IP: 100.125.194.92 (Tailscale 网络)
- SSH user: Administrator
- SSH key: C:\Users\Administrator\.ssh\id_ed25519
- llama-server.exe: C:\miniconda3\Library\bin\llama-server.exe
- GGUF 模型: F:\AI-Models\qwen2.5-0.5b-instruct-q4_k_m.gguf (468MB)

GPU 限制: BBVR 是 GTX 1080 (Pascal compute 6.1), llama-server CUDA 不兼容
解决: CPU 模式 (-ngl 0) — 0.5B 模型 CPU 跑 30+ tok/sec
"""
import time
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any


class BBVRController:
    """
    BBVR 远程算力控制器 (SSH 真连 + 启停 llama-server)

    用法:
        ctrl = BBVRController()
        if ctrl.is_online():
            print("BBVR 在线")
            ctrl.start_llama(model="qwen2.5-0.5b", gpu=False)
            time.sleep(30)
            result = ctrl.chat("你好")
    """

    BBVR_HOST = "100.125.194.92"  # Tailscale IP
    BBVR_USER = "Administrator"
    SSH_KEY = r"C:\Users\Administrator\.ssh\id_ed25519"
    SSH_CMD = r"C:\Windows\System32\OpenSSH\ssh.exe"

    # BBVR 上的 GGUF 模型路径
    BBVR_MODELS = {
        "qwen2.5-0.5b": "F:\\AI-Models\\qwen2.5-0.5b-instruct-q4_k_m.gguf",
    }

    LLAMA_EXE = "C:\\miniconda3\\Library\\bin\\llama-server.exe"
    LLAMA_PORT = 19998
    LLAMA_URL = f"http://{BBVR_HOST}:{LLAMA_PORT}/v1"

    def __init__(self):
        self._ssh_base = [self.SSH_CMD, "-i", self.SSH_KEY,
                          "-o", "ConnectTimeout=10",
                          "-o", "StrictHostKeyChecking=no",
                          f"{self.BBVR_USER}@{self.BBVR_HOST}"]

    def ssh(self, cmd: str, timeout: int = 30) -> Dict[str, Any]:
        """真 SSH 调 BBVR"""
        full_cmd = self._ssh_base + [cmd]
        t0 = time.time()
        try:
            r = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
            elapsed = (time.time() - t0) * 1000
            return {
                "success": r.returncode == 0,
                "stdout": r.stdout,
                "stderr": r.stderr,
                "elapsed_ms": elapsed,
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "error": "SSH timeout", "elapsed_ms": (time.time() - t0) * 1000}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def is_online(self) -> bool:
        """BBVR 是否在线"""
        r = self.ssh("hostname && nvidia-smi --query-gpu=name --format=csv,noheader", timeout=15)
        if r["success"]:
            gpu = r["stdout"].strip().split("\n")[-1].strip() if r["stdout"] else ""
            return "BBVR" in r["stdout"] or "GPU" in r["stdout"] or len(gpu) > 5
        return False

    def get_gpu_info(self) -> Dict[str, Any]:
        """BBVR GPU 真信息"""
        r = self.ssh("nvidia-smi --query-gpu=name,memory.used,memory.free --format=csv,noheader", timeout=15)
        if r["success"] and r["stdout"]:
            parts = [p.strip() for p in r["stdout"].strip().split(",")]
            def parse_mb(s):
                s = s.replace("MiB", "").replace("MB", "").strip()
                try: return int(s)
                except: return 0
            return {
                "name": parts[0] if len(parts) > 0 else "unknown",
                "used_mb": parse_mb(parts[1]) if len(parts) > 1 else 0,
                "free_mb": parse_mb(parts[2]) if len(parts) > 2 else 0,
            }
        return {}

    def is_llama_running(self) -> bool:
        """BBVR 上 llama-server 是否在跑"""
        try:
            import requests
            r = requests.get(f"{self.LLAMA_URL}/models", timeout=5)
            return r.status_code == 200
        except Exception:
            return False

    def stop_llama(self) -> bool:
        """停 BBVR 上的 llama-server"""
        r = self.ssh("taskkill /F /IM llama-server.exe", timeout=15)
        time.sleep(2)
        return True

    def start_llama(self, model: str = "qwen2.5-0.5b", use_gpu: bool = False,
                    ctx_size: int = 4096, port: int = 19998) -> Dict[str, Any]:
        """
        在 BBVR 上启 llama-server

        Args:
            model: 模型短名 (BBVR_MODELS key)
            use_gpu: 是否用 GPU (GTX 1080 Pascal, llama-server CUDA 不兼容, 默认 False)
            ctx_size: context window
            port: 监听端口
        """
        if model not in self.BBVR_MODELS:
            return {"success": False, "error": f"unknown model: {model}"}

        model_path = self.BBVR_MODELS[model]
        ngl = "20" if use_gpu else "0"  # 0 = CPU 模式

        # 先杀旧进程
        self.stop_llama()
        time.sleep(2)

        # 后台启
        ps_cmd = (
            f'$p = Start-Process -FilePath "{self.LLAMA_EXE}" '
            f'-ArgumentList \'-m {model_path} --host 0.0.0.0 --port {port} '
            f'-c {ctx_size} -ngl {ngl} -t 8\' '
            f'-RedirectStandardOutput \'F:\\llama.log\' '
            f'-RedirectStandardError \'F:\\llama_err.log\' '
            f'-WindowStyle Hidden -PassThru; '
            f'Write-Output $p.Id; Write-Output $p.ProcessName'
        )
        r = self.ssh(f'powershell -Command "{ps_cmd}"', timeout=30)
        return {
            "success": r["success"],
            "stdout": r["stdout"],
            "stderr": r["stderr"],
            "model": model,
            "use_gpu": use_gpu,
            "ngl": ngl,
            "port": port,
        }

    def chat(self, prompt: str, model: str = "qwen2.5-0.5b", max_tokens: int = 100) -> Dict[str, Any]:
        """调 BBVR llama-server 真 chat"""
        try:
            import requests
            t0 = time.time()
            r = requests.post(
                f"{self.LLAMA_URL}/chat/completions",
                json={
                    "model": "qwen2.5-0.5b-instruct",
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens,
                    "temperature": 0.7,
                },
                timeout=120,
            )
            elapsed = (time.time() - t0) * 1000
            if r.status_code == 200:
                data = r.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                tokens = data.get("usage", {}).get("completion_tokens", 0)
                return {
                    "success": True,
                    "content": content,
                    "tokens": tokens,
                    "tok_per_sec": round(tokens / (elapsed / 1000), 2) if elapsed > 0 else 0,
                    "elapsed_ms": elapsed,
                    "backend": "bbvr_cpu",
                }
            return {"success": False, "error": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"success": False, "error": str(e)}


def demo():
    """真跑 BBVR"""
    print(f"[W229] BBVR 远程算力控制器 (Tailscale)")
    ctrl = BBVRController()

    online = ctrl.is_online()
    print(f"[W229] BBVR 在线: {online}")

    if not online:
        print("[W229] BBVR 不在线")
        return

    gpu = ctrl.get_gpu_info()
    print(f"[W229] BBVR GPU: {gpu}")

    print(f"\n[W229] 启 BBVR llama-server (CPU 模式)...")
    start_result = ctrl.start_llama(model="qwen2.5-0.5b", use_gpu=False)
    print(f"[W229] start: {start_result.get('success')}, output: {start_result.get('stdout', '')[:200]}")

    print(f"\n[W229] 等模型加载 (30s CPU)...")
    for i in range(6):
        time.sleep(5)
        if ctrl.is_llama_running():
            print(f"  {(i+1)*5}s: llama-server 在线!")
            break
        print(f"  {(i+1)*5}s: 还没起来")

    if ctrl.is_llama_running():
        print(f"\n[W229] 真 chat 测试 (qwen2.5-0.5b-instruct):")
        result = ctrl.chat("用中文一句话介绍你自己")
        print(f"  content: {result.get('content', '')[:200]}")
        print(f"  tok/sec: {result.get('tok_per_sec')}")
        print(f"  backend: {result.get('backend')}")
    else:
        print(f"\n[W229] llama-server 没起来, 看 log:")
        log = ctrl.ssh("type F:\\llama_err.log 2>nul | findstr /R \"error\"", timeout=15)
        print(f"  err: {log.get('stdout', '')[:500]}")


if __name__ == "__main__":
    demo()