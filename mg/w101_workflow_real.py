"""MG W101 真跑 50 workflow (根据源码提取真实 input 字段).

不装会场: 用每个 workflow 源码里实际读取的字段名.
"""
from __future__ import annotations

import inspect
import json
import logging
import re
import time
from pathlib import Path

logging.disable(logging.CRITICAL)

from mg.workflows.registry import get_registry
from mg.workflows.base import WorkflowContext, OperatorError


def make_inputs(name: str, fields: set[str]) -> dict:
    """根据字段名造最小有效 inputs."""
    s = str(Path("D:/MG_MGX/tests/data/sample1.csv"))
    s2 = str(Path("D:/MG_MGX/tests/data/sample2.csv"))
    j = str(Path("D:/MG_MGX/tests/data/sample.json"))
    log = str(Path("D:/MG_MGX/tests/data/sample.log"))
    inp = {}
    # 优先匹配字段
    if "bvid" in fields:
        inp["bvid"] = "BV1GJ411x7h7"
    if "aid" in fields:
        inp["aid"] = 170001
    if "type" in fields:
        inp["type"] = "movie"
    if "id" in fields:
        inp["id"] = "1292052"
    if "url" in fields:
        inp["url"] = "https://example.com/test"
    if "query" in fields:
        inp["query"] = "test"
    if "video_id" in fields:
        inp["video_id"] = "dQw4w9WgXcQ"
    if "limit" in fields:
        inp["limit"] = 5
    if "lang" in fields:
        inp["lang"] = "en"
    if "cookie" in fields:
        inp["cookie"] = ""
    # 文件
    if "csv" in fields:
        inp["csv"] = s
    if "inputs" in fields and "files" not in fields:
        # csv_merge/pdf_merge 嵌套 inputs
        inp["inputs"] = [s, s2]
    if "files" in fields:
        inp["files"] = [s, s2]
    if "json_file" in fields:
        inp["json_file"] = j
    if "excel" in fields:
        inp["excel"] = s  # 不存在, 会触发 OperatorError, 但至少不是 KeyError
    if "log" in fields:
        inp["log"] = log
    if "db" in fields or "database" in fields:
        inp["db"] = str(Path("D:/MG_MGX/tests/data/sample.db"))
        inp["database"] = inp["db"]
    if "query" not in inp and "db" in inp:
        inp["query"] = "SELECT 1"
    if "pdf" in fields:
        inp["pdf"] = s
    if "pdfs" in fields:
        inp["pdfs"] = [s]
    if "audio" in fields:
        inp["audio"] = s
    if "image" in fields:
        inp["image"] = s  # csv 当 image 也会触发, 但至少不是 KeyError
    if "video" in fields:
        inp["video"] = s
    if "directory" in fields:
        inp["directory"] = "D:/MG_MGX/mg"
    if "source" in fields and "directory" not in fields:
        inp["source"] = "D:/MG_MGX/mg"
    if "dest" in fields:
        inp["dest"] = "D:/MG_MGX/outputs/w101_test"
    if "output" in fields:
        inp["output"] = "D:/MG_MGX/outputs/w101_test.bin"
    if "slides" in fields:
        inp["slides"] = [{"title": "T", "content": "C"}]
    if "title" in fields and "slides" not in fields:
        inp["title"] = "Test"
    if "text" in fields:
        inp["text"] = "测试"
    if "city" in fields:
        inp["city"] = "Beijing"
    if "days" in fields:
        inp["days"] = 1
    if "currency" in fields:
        inp["currency"] = "USD"
    if "nu" in fields:
        inp["nu"] = "1234567890"
    if "date" in fields:
        inp["date"] = "2027-07-01"
    if "origin" in fields:
        inp["origin"] = "PEK"
    if "dest_city" in fields:
        inp["dest_city"] = "SHA"
    if "owner" in fields:
        inp["owner"] = "python"
    if "repo" in fields:
        inp["repo"] = "cpython"
    if "ip" in fields:
        inp["ip"] = "8.8.8.8"
    if "domain" in fields:
        inp["domain"] = "example.com"
    if "category" in fields:
        inp["category"] = "tech"
    if "code" in fields:
        inp["code"] = "AAPL"
    if "market" in fields:
        inp["market"] = "us"
    if "engine" in fields:
        inp["engine"] = "default"
    if "languages" in fields:
        inp["languages"] = ["zh"]
    if "language" in fields and "languages" not in fields:
        inp["language"] = "zh"
    if "model" in fields:
        inp["model"] = "base"
    if "format" in fields and "output_format" not in fields:
        inp["format"] = "json"
    if "output_format" in fields:
        inp["output_format"] = "txt"
    if "start_sec" in fields:
        inp["start_sec"] = 0
    if "end_sec" in fields:
        inp["end_sec"] = 5
    if "opacity" in fields:
        inp["opacity"] = 0.5
    if "position" in fields:
        inp["position"] = "bottom-right"
    if "pattern" in fields:
        inp["pattern"] = "*.csv"
    if "replacement" in fields:
        inp["replacement"] = "renamed_*.csv"
    if "dry_run" in fields:
        inp["dry_run"] = True
    if "recursive" in fields:
        inp["recursive"] = False
    if "action" in fields:
        inp["action"] = "echo hello"
    if "task" in fields:
        inp["task"] = "test"
    if "task_name" in fields:
        inp["task_name"] = "test_w101"
    if "store_path" in fields:
        inp["store_path"] = "D:/MG_MGX/outputs/w101_cron.json"
    if "strategy" in fields:
        inp["strategy"] = "by_type"
    if "desktop" in fields:
        inp["desktop"] = str(Path.home() / "Desktop")
    if "days_threshold" in fields:
        inp["days_threshold"] = 30
    if "host" in fields:
        inp["host"] = "imap.example.com"
    if "port" in fields:
        inp["port"] = 993
    if "username" in fields:
        inp["username"] = "test"
    if "password" in fields:
        inp["password"] = "test"
    if "folder" in fields:
        inp["folder"] = "INBOX"
    if "subject_filter" in fields:
        inp["subject_filter"] = "test"
    if "fields" in fields:
        inp["fields"] = {"name": "test"}
    if "url" not in inp and "fields" in inp:
        inp["url"] = "https://example.com/form"
    if "wait_after_sec" in fields:
        inp["wait_after_sec"] = 1
    if "submit_selector" in fields:
        inp["submit_selector"] = "#submit"
    if "max_width" in fields:
        inp["max_width"] = 1000
    if "quality" in fields:
        inp["quality"] = 50
    if "stealth" in fields:
        inp["stealth"] = True
    if "username_selector" in fields:
        inp["username_selector"] = "#username"
    if "password_selector" in fields:
        inp["password_selector"] = "#password"
    if "success_indicator" in fields:
        inp["success_indicator"] = ".success"
    if "cookies_save_path" in fields:
        inp["cookies_save_path"] = "D:/MG_MGX/outputs/w101_cookies.json"
    if "region" in fields:
        inp["region"] = {"x": 0, "y": 0, "w": 100, "h": 100}
    if "target_lang" in fields:
        inp["target_lang"] = "zh"
    if "translate_engine" in fields:
        inp["translate_engine"] = "default"
    if "duration_sec" in fields:
        inp["duration_sec"] = 1
    if "fps" in fields:
        inp["fps"] = 1
    if "ocr_engine" in fields:
        inp["ocr_engine"] = "default"
    if "output_dir" in fields:
        inp["output_dir"] = "D:/MG_MGX/outputs/w101_screen"
    if "delay_sec" in fields:
        inp["delay_sec"] = 0
    if "full_page" in fields:
        inp["full_page"] = False
    if "width" in fields:
        inp["width"] = 800
    if "height" in fields:
        inp["height"] = 600
    if "wait_for" in fields:
        inp["wait_for"] = "body"
    if "voice" in fields:
        inp["voice"] = "default"
    if "speed" in fields:
        inp["speed"] = 1.0
    if "bitrate" in fields:
        inp["bitrate"] = "128k"
    if "auto_detect" in fields:
        inp["auto_detect"] = True
    if "method" in fields:
        inp["method"] = "lama"
    if "mask" in fields:
        inp["mask"] = s
    if "pages" in fields:
        inp["pages"] = [1]
    if "operation" in fields:
        inp["operation"] = "read"
    if "sheet" in fields:
        inp["sheet"] = "Sheet1"
    if "fill_value" in fields:
        inp["fill_value"] = ""
    if "root_path" in fields:
        inp["root_path"] = "data"
    if "chart_type" in fields:
        inp["chart_type"] = "bar"
    if "x" in fields:
        inp["x"] = "name"
    if "y" in fields:
        inp["y"] = "age"
    if "columns" in fields:
        inp["columns"] = ["age"]
    if "include_corr" in fields:
        inp["include_corr"] = False
    if "depth" in fields:
        inp["depth"] = 2
    if "min_size_mb" in fields:
        inp["min_size_mb"] = 100
    if "min_size" in fields:
        inp["min_size"] = 100
    if "algo" in fields:
        inp["algo"] = "hash"
    if "params" in fields:
        inp["params"] = []
    if "patterns" in fields:
        inp["patterns"] = ["ERROR"]
    if "sample_size" in fields:
        inp["sample_size"] = 100
    if "use_llm" in fields:
        inp["use_llm"] = False
    if "template" in fields:
        inp["template"] = "default"
    if "start_index" in fields:
        inp["start_index"] = 0
    if "keep" in fields:
        inp["keep"] = 5
    if "sender_filter" in fields:
        inp["sender_filter"] = ""
    if "mark_read" in fields:
        inp["mark_read"] = False
    if "formats" in fields:
        inp["formats"] = ["jpg"]
    if "dedupe" in fields:
        inp["dedupe"] = False
    return inp


def run_one(name: str, wf_cls, inputs: dict) -> dict:
    wf = wf_cls()
    ctx = WorkflowContext(workflow_name=name, inputs=inputs)
    steps = wf.define_steps()
    out = {"name": name, "n_steps": len(steps), "step_results": []}
    step_results = {}
    for s in steps:
        try:
            args = wf._build_step_args(s, ctx, step_results)
            result = s.action(**args)
            sr = {"name": s.name, "ok": True, "output_type": type(result).__name__}
            if isinstance(result, dict):
                step_results[s.name] = type("R", (), {"output": result})()
            out["step_results"].append(sr)
        except OperatorError as e:
            out["step_results"].append({
                "name": s.name, "ok": False,
                "error_type": "OperatorError", "error": str(e)[:80],
            })
            break
        except Exception as e:
            out["step_results"].append({
                "name": s.name, "ok": False,
                "error_type": type(e).__name__, "error": str(e)[:80],
            })
            break
    out["first_step_ok"] = out["step_results"][0]["ok"] if out["step_results"] else False
    out["all_ok"] = all(sr["ok"] for sr in out["step_results"]) if out["step_results"] else False
    return out


def main():
    reg = get_registry()
    print(f"MG W101 真跑 50 workflow (按源码真实字段造 inputs)")
    print(f"=" * 60)

    results = []
    for name, wf_cls in reg.list_all().items():
        wf = wf_cls()
        src = inspect.getsource(wf.define_steps)
        fields = set(re.findall(r'inputs\["([\w_]+)"\]', src)) | \
                 set(re.findall(r'inputs\.get\(\s*"([\w_]+)"', src))
        inputs = make_inputs(name, fields)
        r = run_one(name, wf_cls, inputs)
        results.append(r)

    n_step1_ok = sum(1 for r in results if r["first_step_ok"])
    n_all_ok = sum(1 for r in results if r["all_ok"])
    n_partial = sum(1 for r in results if r["first_step_ok"] and not r["all_ok"])
    err_types = {}
    for r in results:
        for sr in r["step_results"]:
            if not sr["ok"]:
                et = sr.get("error_type", "Unknown")
                err_types[et] = err_types.get(et, 0) + 1

    print(f"\n[汇总]")
    print(f"真注册: {len(results)}")
    print(f"step[0] 调通: {n_step1_ok}/{len(results)} ({n_step1_ok*100//len(results)}%)")
    print(f"全部 step 调通: {n_all_ok}/{len(results)} ({n_all_ok*100//len(results)}%)")
    print(f"部分调通: {n_partial}")
    print(f"error types: {err_types}")

    print(f"\n[全跑通的 workflow] ({n_all_ok})")
    for r in results:
        if r["all_ok"]:
            print(f"  ✓ {r['name']} ({r['n_steps']} steps)")

    print(f"\n[部分跑通] ({n_partial})")
    for r in results:
        if r["first_step_ok"] and not r["all_ok"]:
            err_step = next((s for s in r["step_results"] if not s["ok"]), None)
            err_name = err_step["name"] if err_step else "?"
            err_type = err_step.get("error_type", "?") if err_step else "?"
            err_msg = err_step.get("error", "")[:60] if err_step else ""
            print(f"  ~ {r['name']}: step1 OK, '{err_name}' fail {err_type}: {err_msg}")

    print(f"\n[step1 失败] ({len(results)-n_step1_ok})")
    for r in results:
        if not r["first_step_ok"]:
            sr = r["step_results"][0] if r["step_results"] else None
            et = sr.get("error_type", "?") if sr else "?"
            em = sr.get("error", "")[:60] if sr else ""
            print(f"  ✗ {r['name']}: {et}: {em}")

    out_p = Path("D:/MG_MGX/outputs/w101_workflow_real.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({
        "ts": time.time(),
        "n_total": len(results),
        "n_step1_ok": n_step1_ok,
        "n_all_ok": n_all_ok,
        "n_partial": n_partial,
        "err_types": err_types,
        "results": results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    main()
