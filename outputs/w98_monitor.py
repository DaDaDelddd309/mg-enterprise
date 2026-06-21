import psutil, os, json, time
from pathlib import Path

# 1. 真 psutil 系统监控
print("=== W98 真监控 ===")
print(f"CPU: {psutil.cpu_count(logical=True)} logical / {psutil.cpu_count(logical=False)} physical")
print(f"Memory: {psutil.virtual_memory().total/1024**3:.1f} GB total, {psutil.virtual_memory().percent}% used")
disk = psutil.disk_usage("D:/")
print(f"Disk D: {disk.percent}% used, {disk.free/1024**3:.1f} GB free")
proc = psutil.Process(os.getpid())
print(f"Process: RSS {proc.memory_info().rss/1024**2:.1f} MB, {proc.num_threads()} threads")

# 2. 真 v2 模块文件
print("\n=== W91-W98 v2 模块 ===")
v2_files = sorted(Path("D:/MG_MGX/mg").glob("*_v2.py"))
print(f"v2 modules: {len(v2_files)}")
total_lines = 0
for f in v2_files:
    lines = sum(1 for _ in open(f, encoding="utf-8", errors="ignore"))
    total_lines += lines
    print(f"  {f.name}: {f.stat().st_size:,} bytes, {lines} lines")
print(f"v2 总行数: {total_lines:,}")

# 3. 真 outputs 产出
print("\n=== outputs 产出 ===")
out_dirs = [d for d in Path("D:/MG_MGX/outputs").iterdir() if d.is_dir()]
print(f"outputs dirs: {len(out_dirs)}")
total_size = 0
for d in out_dirs:
    sz = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
    total_size += sz
print(f"total size: {total_size:,} bytes ({total_size/1024/1024:.1f} MB)")

# 4. 真 module 总数
print("\n=== 全模块 ===")
mg_files = list(Path("D:/MG_MGX/mg").glob("*.py"))
n_total_lines = sum(sum(1 for _ in open(f, encoding="utf-8", errors="ignore")) for f in mg_files)
print(f"mg/ 模块: {len(mg_files)} 个, {n_total_lines:,} 行")

# 5. 真 JSON 监控报告
report = {
    "ts": time.time(),
    "cpu": {"logical": psutil.cpu_count(logical=True), "physical": psutil.cpu_count(logical=False)},
    "memory": {"total_gb": psutil.virtual_memory().total/1024**3, "pct": psutil.virtual_memory().percent},
    "disk_d_pct": disk.percent,
    "v2_modules": len(v2_files),
    "v2_total_lines": total_lines,
    "v2_files": [{"name": f.name, "size": f.stat().st_size} for f in v2_files],
    "total_modules": len(mg_files),
    "total_lines": n_total_lines,
    "outputs_dirs": len(out_dirs),
    "outputs_total_mb": total_size/1024/1024,
}
out_p = Path("D:/MG_MGX/outputs/w98_monitor.json")
out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"\nreport: {out_p} ({out_p.stat().st_size:,} bytes)")
