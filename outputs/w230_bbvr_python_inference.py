"""
BBVR 端推理脚本 — W230
"""
import sys
import time

# 已装 llama-cpp-python, 直接用
print("[BBVR] 加载 GGUF...", flush=True)
from llama_cpp import Llama

model_path = r"F:\AI-Models\qwen2.5-0.5b-instruct-q4_k_m.gguf"
llm = Llama(model_path=model_path, n_ctx=4096, n_threads=8, n_gpu_layers=0, verbose=False)  # 强制 CPU, 绕开 CUDA 不兼容
print("[BBVR] 模型加载完成", flush=True)

print("[BBVR] 真推理测试...", flush=True)
t0 = time.time()
result = llm("用中文一句话介绍 Python 语言", max_tokens=80, temperature=0.7, stop=["\n\n"])
elapsed = time.time() - t0
text = result["choices"][0]["text"]
tokens = result["usage"]["completion_tokens"]
print(f"[BBVR] tokens={tokens}, tok_per_sec={tokens/elapsed:.1f}, elapsed={elapsed:.1f}s", flush=True)
print(f"[BBVR] content: {text}", flush=True)

# 再来一个 CC 业务相关测试
print("\n[BBVR] 业务测试 (CC 客户评分)...", flush=True)
t0 = time.time()
result2 = llm(
    "分析客户风险, 客户名=华信银行, 行业=finance, 层级=enterprise, MRR=99999. 只输出一个数字 0-100 和简短理由",
    max_tokens=50, temperature=0.3, stop=["\n\n"]
)
elapsed2 = time.time() - t0
text2 = result2["choices"][0]["text"]
tokens2 = result2["usage"]["completion_tokens"]
print(f"[BBVR] risk tokens={tokens2}, tok_per_sec={tokens2/elapsed2:.1f}", flush=True)
print(f"[BBVR] risk content: {text2}", flush=True)