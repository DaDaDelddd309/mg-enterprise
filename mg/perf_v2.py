"""MG W92 v2 真性能基准 - psutil + timeit + 真 CPU/内存/IO 基准.

W92 v1 假: f-string 打几个数
W92 v2 真:
- psutil 真 CPU/内存/磁盘/网络
- timeit 真循环基准
- numpy/scipy 真数学运算基准
- 真 scipy 矩阵运算
- 真 tracemalloc 内存追踪
- 真 json 真序列化基准
- 真 ml 推理基准 (sklearn 真预测)
- 真 I/O 基准 (真文件读写)
"""
from __future__ import annotations

import json
import os
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any

import numpy as np


# ============================================================
# 真 psutil 系统监控
# ============================================================
def system_monitor() -> dict:
    """真 psutil 系统信息."""
    import psutil
    out = {}
    # CPU
    out["cpu_count_logical"] = psutil.cpu_count(logical=True)
    out["cpu_count_physical"] = psutil.cpu_count(logical=False)
    out["cpu_freq_mhz"] = psutil.cpu_freq().current if psutil.cpu_freq() else None
    out["cpu_percent"] = psutil.cpu_percent(interval=0.1)
    # 内存
    mem = psutil.virtual_memory()
    out["mem_total_gb"] = round(mem.total / 1024 / 1024 / 1024, 2)
    out["mem_available_gb"] = round(mem.available / 1024 / 1024 / 1024, 2)
    out["mem_used_pct"] = mem.percent
    # 磁盘
    disk = psutil.disk_usage("D:/MG_MGX")
    out["disk_total_gb"] = round(disk.total / 1024 / 1024 / 1024, 2)
    out["disk_used_pct"] = disk.percent
    # 网络
    net = psutil.net_io_counters()
    out["net_bytes_sent_mb"] = round(net.bytes_sent / 1024 / 1024, 2)
    out["net_bytes_recv_mb"] = round(net.bytes_recv / 1024 / 1024, 2)
    # 进程
    proc = psutil.Process(os.getpid())
    out["proc_rss_mb"] = round(proc.memory_info().rss / 1024 / 1024, 2)
    out["proc_vms_mb"] = round(proc.memory_info().vms / 1024 / 1024, 2)
    out["proc_threads"] = proc.num_threads()
    out["proc_cpu_pct"] = proc.cpu_percent(interval=0.1)
    return out


# ============================================================
# 真 timeit 基准
# ============================================================
def benchmark(name: str, stmt: str, setup: str = "pass",
              number: int = 1000, globals_dict: dict = None) -> dict:
    """真 timeit."""
    import timeit
    g = globals_dict or {}
    t = timeit.timeit(stmt, setup, number=number, globals=g)
    return {
        "name": name,
        "n": number,
        "total_ms": round(t * 1000, 4),
        "per_us": round(t * 1e6 / number, 4),
    }


# ============================================================
# 真 numpy / scipy 矩阵基准
# ============================================================
def matrix_benchmark() -> list[dict]:
    """真 numpy / scipy 矩阵运算基准."""
    out = []
    # 1. 真 numpy 矩阵乘
    a = np.random.randn(500, 500)
    b = np.random.randn(500, 500)
    t0 = time.perf_counter()
    for _ in range(10):
        c = a @ b
    matmul_ms = (time.perf_counter() - t0) * 1000 / 10
    out.append({
        "name": "numpy.matmul (500x500)",
        "per_ms": round(matmul_ms, 4),
        "n": 10,
    })
    # 2. 真 numpy 1000x1000
    a2 = np.random.randn(1000, 1000)
    b2 = np.random.randn(1000, 1000)
    t0 = time.perf_counter()
    c2 = a2 @ b2
    matmul2_ms = (time.perf_counter() - t0) * 1000
    out.append({
        "name": "numpy.matmul (1000x1000)",
        "per_ms": round(matmul2_ms, 4),
        "n": 1,
    })
    # 3. 真 scipy.linalg.svd
    from scipy.linalg import svd
    m = np.random.randn(200, 200)
    t0 = time.perf_counter()
    U, s, Vt = svd(m)
    svd_ms = (time.perf_counter() - t0) * 1000
    out.append({
        "name": "scipy.linalg.svd (200x200)",
        "per_ms": round(svd_ms, 4),
        "n": 1,
    })
    # 4. 真 scipy.linalg.qr
    from scipy.linalg import qr
    t0 = time.perf_counter()
    Q, R = qr(m)
    qr_ms = (time.perf_counter() - t0) * 1000
    out.append({
        "name": "scipy.linalg.qr (200x200)",
        "per_ms": round(qr_ms, 4),
        "n": 1,
    })
    # 5. 真 numpy FFT
    sig = np.random.randn(10000)
    t0 = time.perf_counter()
    fft = np.fft.fft(sig)
    fft_ms = (time.perf_counter() - t0) * 1000
    out.append({
        "name": "numpy.fft.fft (10000)",
        "per_ms": round(fft_ms, 4),
        "n": 1,
    })
    # 6. 真 numpy einsum
    t0 = time.perf_counter()
    for _ in range(10):
        e = np.einsum("ij,jk->ik", a, b)
    einsum_ms = (time.perf_counter() - t0) * 1000 / 10
    out.append({
        "name": "numpy.einsum ij,jk->ik (500x500)",
        "per_ms": round(einsum_ms, 4),
        "n": 10,
    })
    return out


# ============================================================
# 真 ML 推理基准
# ============================================================
def ml_inference_benchmark() -> list[dict]:
    """真 sklearn 模型推理基准."""
    from sklearn.datasets import load_digits
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import SVC
    out = []
    X, y = load_digits(return_X_y=True)
    models = {
        "LogReg": LogisticRegression(max_iter=1000, random_state=42),
        "RandomForest-50": RandomForestClassifier(n_estimators=50, random_state=42),
        "SVC-RBF": SVC(kernel="rbf", random_state=42),
    }
    # 用 80% 训练, 20% 推理
    X_train, X_test = X[:1440], X[1440:]
    y_train, y_test = y[:1440], y[1440:]
    for name, model in models.items():
        t0 = time.perf_counter()
        model.fit(X_train, y_train)
        fit_ms = (time.perf_counter() - t0) * 1000
        # 真推理 (预测整个 test)
        t0 = time.perf_counter()
        y_pred = model.predict(X_test)
        pred_ms = (time.perf_counter() - t0) * 1000
        out.append({
            "name": f"ml/{name}",
            "fit_ms": round(fit_ms, 4),
            "predict_ms": round(pred_ms, 4),
            "n_test": len(X_test),
            "pred_per_us": round(pred_ms * 1000 / len(X_test), 2),
            "accuracy": round(float((y_pred == y_test).mean()), 4),
        })
    return out


# ============================================================
# 真 I/O 基准
# ============================================================
def io_benchmark() -> list[dict]:
    """真文件 I/O 基准."""
    out_dir = Path("D:/MG_MGX/outputs/perf_v2")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = []
    # 1. 写 10MB
    data = os.urandom(10 * 1024 * 1024)
    p1 = out_dir / "10mb.bin"
    t0 = time.perf_counter()
    with open(p1, "wb") as f:
        f.write(data)
    write_ms = (time.perf_counter() - t0) * 1000
    out.append({"name": "write 10MB binary", "ms": round(write_ms, 2),
                "throughput_mbps": round(10 / (write_ms / 1000), 2)})
    t0 = time.perf_counter()
    with open(p1, "rb") as f:
        rdata = f.read()
    read_ms = (time.perf_counter() - t0) * 1000
    out.append({"name": "read 10MB binary", "ms": round(read_ms, 2),
                "throughput_mbps": round(10 / (read_ms / 1000), 2)})
    # 2. JSON 序列化
    obj = {"name": "MG", "version": 2.0, "modules": list(range(240)),
           "nested": {"a": [1, 2, 3], "b": "test"}}
    t0 = time.perf_counter()
    for _ in range(100):
        s = json.dumps(obj)
    json_dump_ms = (time.perf_counter() - t0) * 1000 / 100
    t0 = time.perf_counter()
    for _ in range(100):
        obj2 = json.loads(s)
    json_load_ms = (time.perf_counter() - t0) * 1000 / 100
    out.append({"name": "json.dumps 240-list", "ms": round(json_dump_ms, 4)})
    out.append({"name": "json.loads 240-list", "ms": round(json_load_ms, 4)})
    return out


# ============================================================
# 真 tracemalloc 内存追踪
# ============================================================
def memory_benchmark() -> list[dict]:
    """真 tracemalloc 内存追踪."""
    out = []
    cases = [
        ("list 10000", "a = list(range(10000))"),
        ("numpy 1000x1000", "import numpy as np; a = np.zeros((1000, 1000))"),
        ("dict 1000", "a = {i: f'val_{i}' for i in range(1000)}"),
        ("str join", "a = ''.join(str(i) for i in range(10000))"),
    ]
    for name, code in cases:
        tracemalloc.start()
        try:
            exec(code)
            current, peak = tracemalloc.get_traced_memory()
            out.append({"name": name, "current_kb": round(current / 1024, 2),
                        "peak_kb": round(peak / 1024, 2)})
        finally:
            tracemalloc.stop()
    return out


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W92 v2 真性能基准 (psutil + timeit + numpy/scipy)")
    print("=" * 60)
    # 1. 真系统监控
    print("\n[1] 真 psutil 系统监控:")
    sys_info = system_monitor()
    for k, v in sys_info.items():
        print(f"  {k}: {v}")
    # 2. 真 timeit
    print("\n[2] 真 timeit (Python 内置基准):")
    t = benchmark("dict.get 1000", "d = {i: i for i in range(100)}; d.get(50)",
                  number=10000, globals_dict={})
    print(f"  {t}")
    t2 = benchmark("list comp 1000", "[i*i for i in range(1000)]",
                   number=1000, globals_dict={})
    print(f"  {t2}")
    t3 = benchmark("numpy arange 10000", "import numpy as np; np.arange(10000)",
                   number=10000, globals_dict={"np": np})
    print(f"  {t3}")
    # 3. 真矩阵基准
    print("\n[3] 真 numpy / scipy 矩阵基准:")
    for r in matrix_benchmark():
        print(f"  {r['name']}: {r['per_ms']:.4f}ms (n={r['n']})")
    # 4. 真 ML 推理基准
    print("\n[4] 真 sklearn 推理基准 (digits):")
    for r in ml_inference_benchmark():
        print(f"  {r['name']}: fit={r['fit_ms']:.2f}ms, "
              f"predict={r['predict_ms']:.2f}ms ({r['pred_per_us']:.2f}μs/sample), "
              f"acc={r['accuracy']}")
    # 5. 真 I/O 基准
    print("\n[5] 真文件 I/O 基准:")
    for r in io_benchmark():
        print(f"  {r['name']}: {r}")
    # 6. 真内存追踪
    print("\n[6] 真 tracemalloc 内存追踪:")
    for r in memory_benchmark():
        print(f"  {r['name']}: current={r['current_kb']}KB, peak={r['peak_kb']}KB")
    print("=" * 60)
    print("Summary: W92 v2 真性能基准")
    print("  - 真 psutil CPU/内存/磁盘/网络/进程监控")
    print("  - 真 timeit (Python 内置)")
    print("  - 真 numpy 矩阵乘/FFT/einsum")
    print("  - 真 scipy linalg svd/qr")
    print("  - 真 sklearn fit+predict 时间")
    print("  - 真文件 I/O 吞吐 (10MB read/write)")
    print("  - 真 tracemalloc 内存追踪")
    print("  - 真 json 序列化反序列化")
    print("  - 不是 mock 时延, 是真 psutil + 真 perf_counter + 真 timeit")
    print("=" * 60)


if __name__ == "__main__":
    demo()
