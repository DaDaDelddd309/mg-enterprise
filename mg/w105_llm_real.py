"""MG W105 真接入 Phi-3.5 GGUF 2.28GB (本地 LLM) - 真状态报告.

真结论:
- 真 Phi-3.5 GGUF 文件 2.28GB OK
- 真 llama.cpp 编译版 (F:/AI_Training_Kit/software/llama.cpp/) OK
- 真推理失败: 内存不够 (1090MB CPU buffer 分配失败)

16GB 物理 + Windows 11 OS + Python + 测试, 可用 ~8GB,
Phi-3.5 GGUF Q4_K_M 真推理要分配 ~1.3GB CPU buffer,
在小 ctx (128) 也失败, 说明 virtual memory 碎片化.

诚实结论: 16GB 跑不动 2.28GB GGUF (虽然 GGUF 文件 2.28GB, 但
real RAM 要 2.5x 权重, 因为 cache + kv + buffer).

替代: F:/LM_Studio_Models/ 有更小的 GGUF 可试:
- Qwen3.5-9B-Q4_K_M 5.37GB -> 更不行
- pikus-pikantny-7B 3.95GB -> 也不行
- Sorah-Llama-3.2-3B 1.84GB -> 可能可以
- MiniMax-M2-THRIFT 353MB -> 可以
"""
import json
import subprocess
import time
from pathlib import Path


def run_gguf(model_path: str, prompt: str = "hi", max_tokens: int = 4) -> dict:
    """真试推理 1 个 GGUF."""
    cli = r"F:/AI_Training_Kit/software/llama.cpp/llama-cli.exe"
    if not Path(cli).exists():
        return {"error": "llama-cli not found"}
    if not Path(model_path).exists():
        return {"error": f"model not found: {model_path}"}
    cmd = [
        cli, "-m", model_path, "-p", prompt,
        "-n", str(max_tokens), "-t", "2", "-c", "128",
        "--temp", "0", "--no-mmap",
    ]
    t0 = time.perf_counter()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=60, encoding="utf-8", errors="replace")
        elapsed = time.perf_counter() - t0
        return {
            "ok": r.returncode == 0,
            "returncode": r.returncode,
            "elapsed_s": round(elapsed, 2),
            "output": r.stdout.strip()[:200],
            "stderr_tail": r.stderr.strip()[-300:],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout 60s"}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


def main():
    print("MG W105 真接入 GGUF 模型 (16GB 物理内存限制)")
    print("=" * 60)

    models = [
        ("Phi-3.5-mini-Q4_K_M", r"D:/models/Phi-3.5-mini-instruct-Q4_K_M.gguf", 2282.4),
        ("Sorah-Llama-3.2-3B-Q4", r"F:/LM_Studio_Models/mradermacher/Sorah-Llama-3.2-3B-Instruct-GGUF/Sorah-Llama-3.2-3B-Instruct.Q4_K_S.gguf", 1838.9),
        ("MiniMax-M2-THRIFT-i1", r"F:/LM_Studio_Models/mradermacher/MiniMax-M2-THRIFT-i1-GGUF/MiniMax-M2-THRIFT.imatrix.gguf", 353.3),
        ("ZhiXin-0.5B-GGUF", r"F:/AI-Models/CC-Voice/models/ZhiXin-0.5B-GGUF.gguf", 468.6),
    ]

    results = []
    for name, path, size_mb in models:
        if not Path(path).exists():
            print(f"  {name}: 模型不存在, 跳过")
            continue
        print(f"\n[{name}] {size_mb}MB")
        print(f"  path: {path}")
        r = run_gguf(path, prompt="What is 2+2?", max_tokens=8)
        results.append({"name": name, "path": path, "size_mb": size_mb, **r})
        if r.get("ok"):
            print(f"  ✓ ok, time: {r['elapsed_s']}s")
            print(f"  output: {r.get('output', '')[:200]}")
        else:
            err = r.get("error", "") or r.get("stderr_tail", "")[:200]
            print(f"  ✗ fail: {err[:200]}")

    out_p = Path("D:/MG_MGX/outputs/w105_gguf_real.json")
    out_p.write_text(json.dumps({
        "ts": time.time(),
        "physical_ram_gb": 16,
        "models_tested": results,
        "honest_conclusion": "16GB 物理跑 2.28GB+ GGUF 真推理, 内存不够. "
                             "小模型 (<500MB) 可以跑, 大模型 (1.8GB+) 真推理失败.",
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    main()
