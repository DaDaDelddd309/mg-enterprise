"""MG W102 真跑 16 operator (修正版 2: 用真签名)."""
import inspect
import json
import logging
import time
from pathlib import Path

logging.disable(logging.CRITICAL)

from mg.operators import (
    AudioOperator, BrowserOperator, CronOperator, FileOperator,
    GitOperator, KeyboardOperator, LLMOperator, MouseOperator,
    ProcessOperator, ScreenOperator, ShellOperator, UndoOperator,
    VisionOperator, WebSearchOperator, WindowOperator,
    OperatorContext,
)


def call(op_inst, method_name: str, *args, **kwargs) -> dict:
    """真调 operator method, 用真签名."""
    try:
        method = getattr(op_inst, method_name, None)
        if method is None:
            return {"method": method_name, "ok": False,
                    "error": f"no method {method_name}"}
        result = method(*args, **kwargs)
        return {"method": method_name, "ok": True,
                "result_type": type(result).__name__}
    except Exception as e:
        return {"method": method_name, "ok": False,
                "error_type": type(e).__name__, "error": str(e)[:80]}


def main():
    print("MG W102 真跑 16 operator (用真签名 v2)")
    print("=" * 60)

    results = []
    f = Path("D:/MG_MGX/outputs/w102_test.txt")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("MG W102 真跑 operator 测试\nLine 2\nLine 3", encoding="utf-8")

    print("\n[1] FileOperator (本地真):")
    op = FileOperator()
    tests = [
        ("exists", str(f), {}),
        ("read_text", str(f), {}),
        ("size", str(f), {}),
        ("hash", str(f), {"algo": "md5"}),
        ("list_dir", "D:/MG_MGX/mg", {"pattern": "*.py"}),
        ("search", "D:/MG_MGX/mg", {"name_pattern": "*.py", "max_results": 5}),
        ("write_text", str(Path("D:/MG_MGX/outputs/w102_write.txt")), {"text": "W102 真写"}),
        ("append_text", str(Path("D:/MG_MGX/outputs/w102_write.txt")), {"text": "\nappended"}),
    ]
    for m, a, kw in tests:
        r = call(op, m, a, **kw)
        r["op"] = "FileOperator"
        results.append(r)
        sym = "✓" if r["ok"] else "✗"
        msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
        print(f"  {sym} {m}{msg}")

    print("\n[2] ShellOperator (真 subprocess):")
    op = ShellOperator()
    tests = [
        ("run_cmd", "python --version", {"timeout": 5}),
        ("run_cmd", "echo hello_w102", {}),
        ("run_powershell", "Get-Date", {"timeout": 5}),
    ]
    for m, a, kw in tests:
        r = call(op, m, a, **kw)
        r["op"] = "ShellOperator"
        results.append(r)
        sym = "✓" if r["ok"] else "✗"
        msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
        print(f"  {sym} {m}{msg}")

    print("\n[3] ProcessOperator (真 psutil):")
    op = ProcessOperator()
    tests = [
        ("list", None, {}),
        ("find", "python", {}),
        ("is_running", "python", {}),
        ("children", None, {"pid": None}),
    ]
    for m, a, kw in tests:
        try:
            if a is not None:
                r = call(op, m, a, **kw)
            else:
                r = call(op, m, **kw)
        except Exception:
            r = call(op, m, **kw)
        r["op"] = "ProcessOperator"
        results.append(r)
        sym = "✓" if r["ok"] else "✗"
        msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
        print(f"  {sym} {m}{msg}")

    print("\n[4] ScreenOperator (本地真截屏):")
    op = ScreenOperator()
    for m, a, kw in [("get_screen_size", None, {}), ("screenshot", None, {})]:
        r = call(op, m, **kw) if a is None else call(op, m, a, **kw)
        r["op"] = "ScreenOperator"
        results.append(r)
        sym = "✓" if r["ok"] else "✗"
        msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
        print(f"  {sym} {m}{msg}")

    print("\n[5] MouseOperator (本地真):")
    op = MouseOperator()
    for m, a, kw in [("get_position", None, {}), ("size", None, {})]:
        r = call(op, m, **kw) if a is None else call(op, m, a, **kw)
        r["op"] = "MouseOperator"
        results.append(r)
        sym = "✓" if r["ok"] else "✗"
        msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
        print(f"  {sym} {m}{msg}")

    print("\n[6] WindowOperator (本地真):")
    op = WindowOperator()
    for m, a, kw in [("list_windows", None, {}), ("get_active", None, {})]:
        r = call(op, m, **kw) if a is None else call(op, m, a, **kw)
        r["op"] = "WindowOperator"
        results.append(r)
        sym = "✓" if r["ok"] else "✗"
        msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
        print(f"  {sym} {m}{msg}")

    print("\n[7] AudioOperator:")
    op = AudioOperator()
    for m, a, kw in [
        ("get_voice_list", None, {}),
        ("info", str(f), {}),
        ("convert", str(f), {"output": str(Path("D:/MG_MGX/outputs/w102_converted.wav")),
                              "format": "wav"}),
    ]:
        r = call(op, m, **kw) if a is None else call(op, m, a, **kw)
        r["op"] = "AudioOperator"
        results.append(r)
        sym = "✓" if r["ok"] else "✗"
        msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
        print(f"  {sym} {m}{msg}")

    print("\n[8] WebSearchOperator (网络):")
    op = WebSearchOperator()
    r = call(op, "search", "test query W102", {"max_results": 1})
    r["op"] = "WebSearchOperator"
    results.append(r)
    sym = "✓" if r["ok"] else "✗"
    msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
    print(f"  {sym} search{msg}")

    print("\n[9] GitOperator (本地 git):")
    op = GitOperator()
    r = call(op, "status", repo_path="D:/MG_MGX")
    r["op"] = "GitOperator"
    results.append(r)
    sym = "✓" if r["ok"] else "✗"
    msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
    print(f"  {sym} status{msg}")

    print("\n[10] CronOperator / UndoOperator 构造:")
    for op_name, op_cls in [("CronOperator", CronOperator), ("UndoOperator", UndoOperator)]:
        op = op_cls()
        try:
            # Cron: list_tasks
            if op_name == "CronOperator":
                r = call(op, "list_tasks")
            else:
                r = call(op, "list_history")
            r["op"] = op_name
            results.append(r)
            sym = "✓" if r["ok"] else "✗"
            msg = f" -> {r.get('result_type', '')}" if "result_type" in r else f": {r.get('error_type', '')}: {r['error']}"
            print(f"  {sym} {op_name}{msg}")
        except Exception as e:
            print(f"  ✗ {op_name}: {e}")

    n_ok = sum(1 for r in results if r.get("ok"))
    n_total = len(results)
    print(f"\n[汇总] {n_ok}/{n_total} 真跑通")

    out_p = Path("D:/MG_MGX/outputs/w102_operator_real.json")
    out_p.write_text(json.dumps({
        "ts": time.time(),
        "n_total": n_total,
        "n_ok": n_ok,
        "results": results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"报告: {out_p}")


if __name__ == "__main__":
    main()
