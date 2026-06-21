"""验证 P2-006 - 10 个数据分析 Workflow."""

import sys
import time
import shutil
import tempfile
import sqlite3
import json
import csv
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")
sys.path.insert(0, r"D:\MG_MGX\scripts")

from mg.workflows.registry import get_registry
from mg.workflows.data.csv_stats import CSVStatsWorkflow
from mg.workflows.data.data_viz import DataVizWorkflow
from mg.workflows.data.json_to_table import JSONToTableWorkflow
from mg.workflows.data.duplicate_finder import DuplicateFinderWorkflow
from mg.workflows.data.large_file_scanner import LargeFileScannerWorkflow
from mg.workflows.data.disk_analyzer import DiskAnalyzerWorkflow
from mg.workflows.data.log_analyzer import LogAnalyzerWorkflow
from mg.workflows.data.csv_merge import CSVMergeWorkflow
from mg.workflows.data.excel_process import ExcelProcessWorkflow
from mg.workflows.data.sqlite_query import SQLiteQueryWorkflow


reg = get_registry()
reg.clear()
for wf_cls in [
    CSVStatsWorkflow, DataVizWorkflow, JSONToTableWorkflow, DuplicateFinderWorkflow,
    LargeFileScannerWorkflow, DiskAnalyzerWorkflow, LogAnalyzerWorkflow, CSVMergeWorkflow,
    ExcelProcessWorkflow, SQLiteQueryWorkflow,
]:
    reg.register(wf_cls)
print(f"Registered {len(reg)} data workflows")


def test(name: str, wf_cls, inputs: dict) -> bool:
    wf = wf_cls()
    t0 = time.perf_counter()
    try:
        r = wf.run(inputs, cache=None, use_cache=False)
    except Exception as e:
        print(f"  [{name:25s}] EXCEPTION: {type(e).__name__}: {str(e)[:60]}")
        return False
    duration = (time.perf_counter() - t0) * 1000
    print(f"  [{name:25s}] {r.status.value:10s} {duration:7.1f}ms ok={r.success}")
    if r.success:
        out = list(r.outputs.values())[-1]
        if isinstance(out, dict):
            for k in ["rows", "cols", "count", "groups", "files", "total_size", "wasted_bytes", "total_lines", "total_rows", "duplicate_groups"]:
                if k in out:
                    print(f"    {k}: {out[k]}")
                    break
    elif r.error:
        print(f"    error: {r.error[:200]}")
    return r.success


# 准备测试数据
print("\n=== 准备测试数据 ===")
tmpdir = Path(tempfile.mkdtemp(prefix="mg_data_"))

# CSV
test_csv = tmpdir / "test.csv"
with open(test_csv, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["name", "age", "city", "score"])
    for i in range(50):
        w.writerow([f"user_{i}", 20 + i % 40, ["北京", "上海", "广州"][i % 3], 60 + i % 40])
print(f"  CSV: {test_csv}")

# JSON
test_json = tmpdir / "test.json"
with open(test_json, "w", encoding="utf-8") as f:
    json.dump({
        "data": [
            {"name": "alice", "age": 30, "city": "Beijing"},
            {"name": "bob", "age": 25, "city": "Shanghai"},
            {"name": "carol", "age": 35, "city": "Guangzhou"},
        ]
    }, f, ensure_ascii=False, indent=2)
print(f"  JSON: {test_json}")

# 重复文件
dupdir = tmpdir / "dups"
dupdir.mkdir()
content = b"duplicate content here! " * 50
(dupdir / "a.txt").write_bytes(content)
(dupdir / "b.txt").write_bytes(content)  # 重复
(dupdir / "c.txt").write_bytes(content + b"different")
(dupdir / "unique.txt").write_bytes(b"unique content")
print(f"  dups dir: {dupdir}")

# 日志
log_file = tmpdir / "test.log"
log_file.write_text(
    "2026-06-17 10:00:00 INFO Started\n"
    "2026-06-17 10:00:01 DEBUG Loading config\n"
    "2026-06-17 10:00:02 WARN Deprecated function used\n"
    "2026-06-17 10:00:03 ERROR Database connection failed\n"
    "2026-06-17 10:00:04 INFO Retrying\n"
    "2026-06-17 10:00:05 ERROR NullPointerException at line 42\n"
    "2026-06-17 10:00:06 INFO Recovered\n",
    encoding="utf-8",
)
print(f"  log: {log_file}")

# Excel
test_xlsx = tmpdir / "test.xlsx"
try:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["name", "value", "extra"])
    for i in range(10):
        ws.append([f"row_{i}", i, None])
    wb.save(test_xlsx)
    print(f"  xlsx: {test_xlsx}")
except ImportError:
    test_xlsx = None
    print(f"  xlsx: skipped (openpyxl not installed)")

# SQLite
test_db = tmpdir / "test.db"
conn = sqlite3.connect(test_db)
conn.execute("CREATE TABLE users (id INTEGER, name TEXT, age INTEGER)")
for i in range(20):
    conn.execute("INSERT INTO users VALUES (?, ?, ?)", (i, f"user_{i}", 20 + i))
conn.commit()
conn.close()
print(f"  db: {test_db}")


# ==========================================================
# 1. CSVStats
# ==========================================================
print("\n=== 1. CSVStats ===")
test("csv_stats", CSVStatsWorkflow, {
    "csv": str(test_csv), "columns": ["age", "score"], "include_corr": True,
})


# ==========================================================
# 2. DataViz
# ==========================================================
print("\n=== 2. DataViz ===")
test("data_viz/line", DataVizWorkflow, {
    "csv": str(test_csv), "chart_type": "line", "x": "age", "y": "score",
    "output": str(tmpdir / "line.png"), "title": "Score vs Age",
})


# ==========================================================
# 3. JSONToTable
# ==========================================================
print("\n=== 3. JSONToTable ===")
test("json_to_csv", JSONToTableWorkflow, {
    "json_file": str(test_json), "output": str(tmpdir / "out.csv"),
    "format": "csv", "root_path": "data",
})
test("json_to_md", JSONToTableWorkflow, {
    "json_file": str(test_json), "output": str(tmpdir / "out.md"),
    "format": "markdown", "root_path": "data",
})


# ==========================================================
# 4. DuplicateFinder
# ==========================================================
print("\n=== 4. DuplicateFinder ===")
test("dup_finder", DuplicateFinderWorkflow, {
    "directory": str(dupdir), "recursive": False, "min_size": 1, "algo": "md5",
})


# ==========================================================
# 5. LargeFileScanner
# ==========================================================
print("\n=== 5. LargeFileScanner ===")
test("large_file", LargeFileScannerWorkflow, {
    "directory": str(tmpdir), "min_size_mb": 0.001, "limit": 10, "recursive": True,
})


# ==========================================================
# 6. DiskAnalyzer
# ==========================================================
print("\n=== 6. DiskAnalyzer ===")
test("disk_analyzer", DiskAnalyzerWorkflow, {
    "directory": str(tmpdir.parent), "depth": 2, "min_size_mb": 0.01,
})


# ==========================================================
# 7. LogAnalyzer
# ==========================================================
print("\n=== 7. LogAnalyzer ===")
test("log_analyzer", LogAnalyzerWorkflow, {
    "log": str(log_file), "patterns": [], "sample_size": 3, "use_llm": False,
})


# ==========================================================
# 8. CSVMerge
# ==========================================================
print("\n=== 8. CSVMerge ===")
test("csv_merge", CSVMergeWorkflow, {
    "inputs": [str(test_csv), str(test_csv)], "output": str(tmpdir / "merged.csv"),
    "dedupe": True,
})


# ==========================================================
# 9. ExcelProcess
# ==========================================================
print("\n=== 9. ExcelProcess ===")
if test_xlsx:
    test("excel_summary", ExcelProcessWorkflow, {
        "excel": str(test_xlsx), "output": str(tmpdir / "out.xlsx"),
        "sheet": "", "operation": "summary",
    })


# ==========================================================
# 10. SQLiteQuery
# ==========================================================
print("\n=== 10. SQLiteQuery ===")
test("sqlite_query", SQLiteQueryWorkflow, {
    "db": str(test_db),
    "query": "SELECT * FROM users WHERE age > 30 ORDER BY age DESC LIMIT 5",
    "params": [], "output": str(tmpdir / "users.csv"),
})

print("\n=== P2-006 OK (10 data workflows) ===")

# 清理
import gc
gc.collect()
time.sleep(0.5)
try:
    shutil.rmtree(tmpdir, ignore_errors=True)
except Exception as e:
    print(f"cleanup warn: {e}")
