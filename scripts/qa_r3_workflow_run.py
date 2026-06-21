"""QA-R3 真跑所有 workflow 端到端 - 找真残缺."""

import os
import sys
import time
import traceback
sys.path.insert(0, r"D:\MG_MGX")

# 触发全部注册
import mg.workflows.query.weather
import mg.workflows.query.express
import mg.workflows.query.stock
import mg.workflows.query.exchange_rate
import mg.workflows.query.news
import mg.workflows.query.ip_whois
import mg.workflows.query.flight
import mg.workflows.query.github_repo
import mg.workflows.resource.wechat_article
import mg.workflows.resource.wechat_mp_list
import mg.workflows.resource.douyin
import mg.workflows.resource.xiaohongshu
import mg.workflows.resource.bilibili_video
import mg.workflows.resource.zhihu
import mg.workflows.resource.douban
import mg.workflows.resource.douyin_hot
import mg.workflows.resource.weibo_hot
import mg.workflows.resource.youtube_subtitle
import mg.workflows.auto.form_fill
import mg.workflows.auto.login
import mg.workflows.auto.web_screenshot
import mg.workflows.auto.batch_rename
import mg.workflows.auto.backup
import mg.workflows.auto.cron
import mg.workflows.auto.desktop_organize
import mg.workflows.auto.email_monitor
import mg.workflows.auto.file_organize
import mg.workflows.auto.image_compress
import mg.workflows.auto.screenshot_translate
import mg.workflows.auto.screen_record_ocr
import mg.workflows.media.watermark
import mg.workflows.media.image_unwatermark
import mg.workflows.media.video_to_audio
import mg.workflows.media.audio_transcribe
import mg.workflows.media.video_trim
import mg.workflows.media.image_ocr
import mg.workflows.media.pdf_tools
import mg.workflows.media.ppt_generate
import mg.workflows.media.text_to_speech
import mg.workflows.data.csv_stats
import mg.workflows.data.data_viz
import mg.workflows.data.csv_merge
import mg.workflows.data.disk_analyzer
import mg.workflows.data.duplicate_finder
import mg.workflows.data.excel_process
import mg.workflows.data.json_to_table
import mg.workflows.data.large_file_scanner
import mg.workflows.data.log_analyzer
import mg.workflows.data.sqlite_query

from mg.workflows.registry import WorkflowRegistry
from mg.workflows.cache import WorkflowCache

reg = WorkflowRegistry()
print(f"Total workflows: {len(reg.list_all())}\n")

# 准备测试数据
os.makedirs("D:/MG_MGX/outputs/qa_r3", exist_ok=True)
# 1. CSV
with open("D:/MG_MGX/outputs/qa_r3/test.csv", "w", encoding="utf-8") as f:
    f.write("a,b,c\n1,2,3\n4,5,6\n7,8,9\n")
# 2. SQLite
import sqlite3
con = sqlite3.connect("D:/MG_MGX/outputs/qa_r3/test.db")
con.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER, name TEXT, age INTEGER)")
con.execute("INSERT INTO users VALUES (1, 'Alice', 30), (2, 'Bob', 25)")
con.commit()
con.close()
# 3. JSON
with open("D:/MG_MGX/outputs/qa_r3/test.json", "w", encoding="utf-8") as f:
    f.write('[{"id":1,"name":"Alice"},{"id":2,"name":"Bob"}]')
# 4. 文本
with open("D:/MG_MGX/outputs/qa_r3/test.txt", "w", encoding="utf-8") as f:
    f.write("line1\nline2 error\nline3 warning\nline4\nline5\nline6\nline7 error\nline8")
# 5. 测试图片
try:
    from PIL import Image
    img = Image.new("RGB", (100, 100), color="red")
    img.save("D:/MG_MGX/outputs/qa_r3/test.png")
except Exception as e:
    print(f"  [warn] PIL: {e}")


# 每个 workflow 构造合理 inputs 真跑
def construct_inputs(name: str, cls) -> dict:
    """根据 schema 构造合理 inputs."""
    inst = cls()
    schema = getattr(inst, "input_schema", None)
    if schema is None:
        return {}
    fields = schema.model_fields if hasattr(schema, "model_fields") else {}
    inputs = {}
    for fname, finfo in fields.items():
        if finfo.default is not None and finfo.default is not ...:
            # 有 default, 不传
            pass
        else:
            # 必填, 给 mock
            if "csv" in fname.lower() or fname == "csv":
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.csv"
            elif "json" in fname.lower() or fname == "json":
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.json"
            elif "db" in fname.lower() or "sqlite" in fname.lower():
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.db"
            elif "input" in fname.lower() or "path" in fname.lower() or "file" in fname.lower() and "input" in str(finfo.annotation).lower():
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.png"
            elif "url" in fname.lower():
                inputs[fname] = "https://example.com"
            elif "text" in fname.lower():
                inputs[fname] = "hello"
            elif "log" in fname.lower() or "pattern" in fname.lower():
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.txt"
            elif "image" in fname.lower() or "src" in fname.lower():
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.png"
            elif "video" in fname.lower() or "audio" in fname.lower():
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.png"
            elif "pdf" in fname.lower() or "ppt" in fname.lower() or "output" in fname.lower():
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/out.png"
            elif "query" in fname.lower() or "sql" in fname.lower():
                inputs[fname] = "SELECT * FROM users LIMIT 5"
            elif "keyword" in fname.lower() or "term" in fname.lower():
                inputs[fname] = "test"
            elif "code" in fname.lower():
                inputs[fname] = "000001"
            elif "owner" in fname.lower() and "repo" not in fname.lower():
                inputs[fname] = "python"
            elif "repo" in fname.lower():
                inputs[fname] = "cpython"
            elif "channel" in fname.lower() or "mp" in fname.lower() or "wechat" in fname.lower():
                inputs[fname] = "test_channel"
            elif "city" in fname.lower():
                inputs[fname] = "北京"
            elif "ip" in fname.lower():
                inputs[fname] = "8.8.8.8"
            elif "domain" in fname.lower():
                inputs[fname] = "example.com"
            elif "category" in fname.lower():
                inputs[fname] = "tech"
            elif "currency" in fname.lower():
                inputs[fname] = "USD"
            elif "from" in fname.lower():
                inputs[fname] = "USD"
            elif "to" in fname.lower() and "amount" not in fields:
                inputs[fname] = "CNY"
            elif "amount" in fname.lower():
                inputs[fname] = 100
            elif "nu" in fname.lower() or "tracking" in fname.lower():
                inputs[fname] = "1234567890"
            elif "destination" in fname.lower():
                inputs[fname] = "SHA"
            elif "origin" in fname.lower():
                inputs[fname] = "BJS"
            elif "date" in fname.lower():
                inputs[fname] = "2026-12-31"
            elif "url" in fname.lower():
                inputs[fname] = "https://example.com"
            elif "sub" in fname.lower() or "lang" in fname.lower():
                inputs[fname] = "zh"
            elif "type" in fname.lower() and "str" in str(finfo.annotation).lower():
                inputs[fname] = "hot"
            elif "limit" in fname.lower():
                inputs[fname] = 5
            elif "dir" in fname.lower() or "output_dir" in fname.lower():
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3"
            elif "page" in fname.lower():
                inputs[fname] = 1
            elif "cookie" in fname.lower():
                inputs[fname] = ""
            elif "aid" in fname.lower() or "vid" in fname.lower():
                inputs[fname] = "BV1xx"
            elif "engine" in fname.lower():
                inputs[fname] = "paddleocr"
            elif "voice" in fname.lower():
                inputs[fname] = "default"
            elif "title" in fname.lower() and "str" in str(finfo.annotation).lower():
                inputs[fname] = "test"
            else:
                # 给个 default 类型 mock
                ann = str(finfo.annotation)
                if "int" in ann:
                    inputs[fname] = 1
                elif "bool" in ann:
                    inputs[fname] = True
                else:
                    inputs[fname] = "test"
    return inputs


# 跑所有 workflow
print("=" * 60)
print("  50 workflow 端到端真跑 (构造合理 inputs)")
print("=" * 60)
ok = []
fail = []
err = []
for name, cls in sorted(reg.list_all().items()):
    try:
        inputs = construct_inputs(name, cls)
        # 禁用 cache 防止误判
        cache = WorkflowCache()
        # 加超时
        t0 = time.time()
        inst = cls()
        result = inst.run(inputs, cache=cache, use_cache=False)
        dt = (time.time() - t0) * 1000
        status = result.status.value if hasattr(result.status, "value") else result.status
        if status == "success":
            ok.append((name, dt))
        else:
            # failed 可能是数据问题
            err_msg = result.error if hasattr(result, "error") and result.error else "?"
            fail.append((name, status, err_msg[:100]))
    except Exception as e:
        err.append((name, f"{type(e).__name__}: {e}"[:200]))

print(f"\n结果统计: success={len(ok)} failed={len(fail)} error={len(err)}")
print(f"\nSUCCESS ({len(ok)}):")
for n, dt in ok:
    print(f"  [OK]   {n:25s} {dt:>6.0f}ms")
print(f"\nFAILED ({len(fail)}):")
for n, s, e in fail[:15]:
    print(f"  [FAIL] {n:25s} {s:10s} {e}")
if len(fail) > 15:
    print(f"  ... and {len(fail) - 15} more")
print(f"\nERROR ({len(err)}):")
for n, e in err[:15]:
    print(f"  [ERR]  {n:25s} {e}")
if len(err) > 15:
    print(f"  ... and {len(err) - 15} more")
