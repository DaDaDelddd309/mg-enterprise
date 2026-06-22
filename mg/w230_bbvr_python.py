r"""
W230 BBVR Python 推理 (绕开 CUDA 不兼容)
BBVR llama-server CUDA 12.6 vs GTX 1080 Pascal compute 6.1 不兼容
但 Python + llama-cpp-python 用 CPU 跑 0.5B GGUF 应该 30+ tok/sec
"""
import os
import sys
import time
import json
from pathlib import Path


# 通过 SSH 在 BBVR 上跑的 Python 脚本
BBVR_PY_SCRIPT = r"""
# BBVR 端: 安装 + 推理
import sys
import subprocess

print("[BBVR] 装 llama-cpp-python (CPU)...")
subprocess.run([sys.executable, "-m", "pip", "install", "llama-cpp-python", "--quiet"], check=False)

print("[BBVR] 加载 GGUF...")
from llama_cpp import Llama
model_path = r"F:\AI-Models\qwen2.5-0.5b-instruct-q4_k_m.gguf"
llm = Llama(model_path=model_path, n_ctx=4096, n_threads=8, verbose=False)
print("[BBVR] 模型加载完成")

print("[BBVR] 真推理测试...")
t0 = time.time()
result = llm("用中文一句话介绍 Python 语言", max_tokens=80, temperature=0.7, stop=["\n\n"])
elapsed = time.time() - t0
text = result["choices"][0]["text"]
tokens = result["usage"]["completion_tokens"]
print(f"[BBVR] tokens={tokens}, tok_per_sec={tokens/elapsed:.1f}, elapsed={elapsed:.1f}s")
print(f"[BBVR] content: {text}")
"""


def deploy_to_bbvr():
    """通过 SSH 把 Python 脚本传到 BBVR 跑"""
    import subprocess

    SSH_KEY = r"C:\Users\Administrator\.ssh\id_ed25519"
    BBVR_USER = "Administrator"
    BBVR_HOST = "100.125.194.92"  # Tailscale IP
    SSH_CMD = r"C:\Windows\System32\OpenSSH\ssh.exe"

    # 写脚本到本地 temp
    script_path = Path(r"D:\MG_MGX\outputs\w230_bbvr_python_inference.py")
    script_path.parent.mkdir(parents=True, exist_ok=True)
    script_path.write_text(BBVR_PY_SCRIPT, encoding="utf-8")

    # 通过 SSH 在 BBVR 上跑
    print(f"[W230] 通过 SSH ({BBVR_USER}@{BBVR_HOST}) 在 BBVR 上跑 Python 推理...")
    print(f"[W230] 脚本: {script_path}")
    print()

    # cat 脚本 + 跑 (单 SSH 调用)
    full_cmd = [
        SSH_CMD, "-i", SSH_KEY,
        "-o", "ConnectTimeout=10",
        "-o", "StrictHostKeyChecking=no",
        f"{BBVR_USER}@{BBVR_HOST}",
        f'python -X utf8 -c "import time; exec(open(r\\"D:\\llama_inference.py\\").read())"',
    ]

    # 先传脚本
    scp_cmd = [
        SSH_CMD.replace("ssh.exe", "scp.exe"),
        "-i", SSH_KEY,
        "-o", "ConnectTimeout=10",
        "-o", "StrictHostKeyChecking=no",
        str(script_path),
        f"{BBVR_USER}@{BBVR_HOST}:D:/llama_inference.py",
    ]

    print("[W230] 1. 传脚本到 BBVR D:/llama_inference.py")
    try:
        r1 = subprocess.run(scp_cmd, capture_output=True, text=True, timeout=60)
        print(f"  scp exit={r1.returncode}")
        if r1.stdout: print(f"  stdout: {r1.stdout[:200]}")
        if r1.stderr: print(f"  stderr: {r1.stderr[:200]}")
    except FileNotFoundError:
        # scp.exe 不存在, 用 cat + pipe
        print("  scp.exe 不存在, 用 cat 传脚本")
        cat_cmd = full_cmd[:-1] + [f'cat > D:\\llama_inference.py']
        with open(script_path) as f:
            script_content = f.read()
        r1c = subprocess.run(cat_cmd, input=script_content, capture_output=True, text=True, timeout=60)
        print(f"  cat exit={r1c.returncode}")

    # 跑脚本
    print("\n[W230] 2. BBVR 上跑 Python 推理...")
    run_cmd = full_cmd[:-1] + ['python -X utf8 D:\\llama_inference.py']
    try:
        r2 = subprocess.run(run_cmd, capture_output=True, text=True, timeout=300)
        print(r2.stdout)
        if r2.stderr:
            print(f"[stderr] {r2.stderr[:500]}")
    except subprocess.TimeoutExpired:
        print("[W230] 超时 5 分钟")
    except Exception as e:
        print(f"[W230] ERR: {e}")


def main():
    deploy_to_bbvr()


if __name__ == "__main__":
    main()