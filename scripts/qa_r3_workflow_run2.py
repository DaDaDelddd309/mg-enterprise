"""QA-R3 真跑所有 workflow - 严格按 schema 必填字段.

对每个 workflow:
1. 拿 schema model_fields
2. 对每个必填字段 (没 default) 构造合理 mock
3. 跑 - 必须 success
"""

import os
import sys
import time
sys.path.insert(0, r"D:\MG_MGX")

# 注册全部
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

# 准备真测试数据
os.makedirs("D:/MG_MGX/outputs/qa_r3", exist_ok=True)
# CSV
with open("D:/MG_MGX/outputs/qa_r3/data.csv", "w", encoding="utf-8") as f:
    f.write("name,value,date\nA,10,2024-01-01\nB,20,2024-01-02\nC,15,2024-01-03\nA,12,2024-01-04\nB,25,2024-01-05\n")
# SQLite
import sqlite3
con = sqlite3.connect("D:/MG_MGX/outputs/qa_r3/test.db")
con.execute("DROP TABLE IF EXISTS users")
con.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, age INTEGER)")
con.execute("INSERT INTO users VALUES (1, 'Alice', 30), (2, 'Bob', 25), (3, 'Charlie', 35)")
con.commit()
con.close()
# JSON
with open("D:/MG_MGX/outputs/qa_r3/data.json", "w", encoding="utf-8") as f:
    f.write('[{"name":"Alice","age":30},{"name":"Bob","age":25},{"name":"Charlie","age":35}]')
# 文本 log
with open("D:/MG_MGX/outputs/qa_r3/app.log", "w", encoding="utf-8") as f:
    f.write("2024-01-01 INFO startup\n2024-01-01 ERROR db fail\n2024-01-01 WARN slow\n2024-01-02 INFO ok\n" * 20)
# Excel
try:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["name", "value"])
    ws.append(["A", 10])
    ws.append(["B", 20])
    wb.save("D:/MG_MGX/outputs/qa_r3/data.xlsx")
except Exception as e:
    print(f"  [warn] openpyxl: {e}")
# 图片
try:
    from PIL import Image
    img = Image.new("RGB", (200, 200), color="blue")
    img.save("D:/MG_MGX/outputs/qa_r3/test.png")
    img2 = Image.new("RGB", (200, 200), color="red")
    img2.save("D:/MG_MGX/outputs/qa_r3/test2.png")
except Exception as e:
    print(f"  [warn] PIL: {e}")
# 视频 (空 mp4)
try:
    import subprocess
    with open("D:/MG_MGX/outputs/qa_r3/test.mp4", "wb") as f:
        # minimal mp4 header
        f.write(b'\x00\x00\x00\x20ftypmp42\x00\x00\x00\x00mp42isom')
    with open("D:/MG_MGX/outputs/qa_r3/test.mp3", "wb") as f:
        f.write(b'ID3\x04\x00\x00\x00\x00\x00\x00')
except Exception as e:
    get_logger(__name__).debug("swallowed", exc_info=True)
# 音频 wav
try:
    import wave
    import struct
    with wave.open("D:/MG_MGX/outputs/qa_r3/test.wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        for i in range(100):
            w.writeframes(struct.pack("<h", 0))
except Exception as e:
    get_logger(__name__).debug("swallowed", exc_info=True)
# 按 schema 构造必填字段 - 严格按字段名
def construct_required_inputs(name: str, cls) -> dict:
    """根据 schema 必填字段构造 inputs (按字段名精确给 mock)."""
    inst = cls()
    schema = getattr(inst, "input_schema", None)
    if schema is None or not hasattr(schema, "model_fields"):
        return {}
    inputs = {}
    for fname, finfo in schema.model_fields.items():
        # 已有 default 不传
        if finfo.default is not None and finfo.default is not ...:
            continue
        # 必填 - 按字段名 + 文件名模式给
        f_lower = fname.lower()
        if f_lower in ("csv", "csv_path", "input_csv", "file_csv", "source_csv"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/data.csv"
        elif f_lower in ("json", "json_path", "input_json", "file_json", "json_file", "input", "input_file"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/data.json"
        elif f_lower in ("db", "db_path", "database", "sqlite", "sqlite_path"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.db"
        elif f_lower in ("excel", "xlsx", "xlsx_path"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/data.xlsx"
        elif f_lower in ("log", "log_path", "log_file"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/app.log"
        elif f_lower in ("video", "video_path", "input_video", "video_file"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.mp4"
        elif f_lower in ("audio", "audio_path", "input_audio", "audio_file"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.wav"
        elif f_lower in ("image", "image_path", "input_image", "source", "source_image", "input_img", "img"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.png"
        elif f_lower in ("image2", "image_path2", "watermark"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test2.png"
        elif f_lower in ("output", "output_path", "output_file", "output_dir", "output_csv", "output_json", "output_table", "result_path"):
            ext = ".png" if "image" in name or "watermark" in name or "viz" in name else ".txt"
            inputs[fname] = f"D:/MG_MGX/outputs/qa_r3/out{ext}"
        elif f_lower in ("pdf", "pdf_path", "input_pdf"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.pdf"
        elif f_lower in ("ppt", "ppt_path", "output_ppt", "output_pptx"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/out.pptx"
        elif f_lower in ("source_path", "path", "target_path"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3"
        elif f_lower in ("directory", "dir", "folder", "root_dir"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3"
        elif f_lower in ("file_path", "filepath"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/data.csv"
        elif f_lower in ("url", "target_url", "page_url", "start_url"):
            inputs[fname] = "https://example.com"
        elif f_lower in ("query", "sql", "sql_query", "search_query"):
            inputs[fname] = "SELECT * FROM users LIMIT 5"
        elif f_lower in ("keyword", "term", "search_term"):
            inputs[fname] = "test"
        elif f_lower in ("code", "stock_code"):
            inputs[fname] = "000001"
        elif f_lower in ("owner", "username"):
            inputs[fname] = "python"
        elif f_lower in ("repo",):
            inputs[fname] = "cpython"
        elif f_lower in ("bvid", "aid", "video_id", "note_id", "id"):
            inputs[fname] = "1"
        elif f_lower in ("from_currency", "from"):
            inputs[fname] = "USD"
        elif f_lower in ("to_currency", "to"):
            inputs[fname] = "CNY"
        elif f_lower in ("amount",):
            inputs[fname] = 100
        elif f_lower in ("city",):
            inputs[fname] = "北京"
        elif f_lower in ("ip",):
            inputs[fname] = "8.8.8.8"
        elif f_lower in ("domain",):
            inputs[fname] = "example.com"
        elif f_lower in ("category",):
            inputs[fname] = "tech"
        elif f_lower in ("currency",):
            inputs[fname] = "USD"
        elif f_lower in ("nu", "tracking", "tracking_no", "tracking_number"):
            inputs[fname] = "1234567890"
        elif f_lower in ("destination", "dst", "dest"):
            inputs[fname] = "SHA"
        elif f_lower in ("origin", "src", "from_city", "from_airport"):
            inputs[fname] = "BJS"
        elif f_lower in ("date", "departure_date", "flight_date"):
            inputs[fname] = "2026-12-31"
        elif f_lower in ("text", "content", "message", "body"):
            inputs[fname] = "hello world"
        elif f_lower in ("sub", "lang", "language"):
            inputs[fname] = "zh"
        elif f_lower in ("type", "mp_type", "feed_type"):
            inputs[fname] = "hot"
        elif f_lower in ("engine", "ocr_engine", "translate_engine"):
            inputs[fname] = "paddleocr"
        elif f_lower in ("voice",):
            inputs[fname] = "default"
        elif f_lower in ("cookie",):
            inputs[fname] = ""
        elif f_lower in ("title",):
            inputs[fname] = "test"
        elif f_lower in ("playwright",):
            inputs[fname] = False
        elif f_lower in ("headless",):
            inputs[fname] = True
        elif f_lower in ("actions",):
            inputs[fname] = []
        elif f_lower in ("fields",):
            inputs[fname] = [{"name": "user", "selector": "#user", "value": "test"}]
        elif f_lower in ("selectors",):
            inputs[fname] = {"#user": "test"}
        else:
            # 给个 mock, 让 Pydantic 校验至少过
            ann = str(finfo.annotation)
            if "int" in ann.lower():
                inputs[fname] = 1
            elif "bool" in ann.lower():
                inputs[fname] = True
            elif "list" in ann.lower() or "List" in ann or "Dict" in ann or "dict" in ann.lower():
                inputs[fname] = []
            else:
                inputs[fname] = "test"
    return inputs


# 跑
print("=" * 60)
print("  50 workflow 端到端 (按 schema 必填精确 mock)")
print("=" * 60)
ok: list[tuple[str, float]] = []
fail: list[tuple[str, str, str]] = []
for name, cls in sorted(reg.list_all().items()):
    try:
        inputs = construct_required_inputs(name, cls)
        cache = WorkflowCache()
        t0 = time.time()
        inst = cls()
        result = inst.run(inputs, cache=cache, use_cache=False)
        dt = (time.time() - t0) * 1000
        status = result.status.value if hasattr(result.status, "value") else result.status
        if status == "success":
            ok.append((name, dt))
        else:
            err_msg = result.error if hasattr(result, "error") and result.error else "?"
            fail.append((name, status, err_msg[:120]))
    except Exception as e:
        fail.append((name, "EXC", f"{type(e).__name__}: {e}"[:200]))

print(f"\n=== 统计: success={len(ok)} failed={len(fail)} ===\n")
print(f"SUCCESS ({len(ok)}):")
for n, dt in ok:
    print(f"  [OK]   {n:25s} {dt:>6.0f}ms")
print(f"\nFAILED ({len(fail)}):")
for n, s, e in fail:
    print(f"  [FAIL] {n:25s} {s:10s} {e}")
