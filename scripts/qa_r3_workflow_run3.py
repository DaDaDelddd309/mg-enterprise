"""QA-R3 改进版: 严格按 schema 给 mock + 分类统计失败根因."""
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

os.makedirs("D:/MG_MGX/outputs/qa_r3", exist_ok=True)

# 真测试数据
with open("D:/MG_MGX/outputs/qa_r3/data.csv", "w", encoding="utf-8") as f:
    f.write("name,value,date\nA,10,2024-01-01\nB,20,2024-01-02\nC,15,2024-01-03\nA,12,2024-01-04\nB,25,2024-01-05\n")
import sqlite3
con = sqlite3.connect("D:/MG_MGX/outputs/qa_r3/test.db")
con.execute("DROP TABLE IF EXISTS users")
con.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, age INTEGER)")
con.execute("INSERT INTO users VALUES (1, 'Alice', 30), (2, 'Bob', 25), (3, 'Charlie', 35)")
con.commit()
con.close()
with open("D:/MG_MGX/outputs/qa_r3/data.json", "w", encoding="utf-8") as f:
    f.write('[{"name":"Alice","age":30},{"name":"Bob","age":25},{"name":"Charlie","age":35}]')
with open("D:/MG_MGX/outputs/qa_r3/app.log", "w", encoding="utf-8") as f:
    f.write("2024-01-01 INFO startup\n2024-01-01 ERROR db fail\n2024-01-01 WARN slow\n2024-01-02 INFO ok\n" * 20)
try:
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active
    ws.append(["name", "value"]); ws.append(["A", 10]); ws.append(["B", 20])
    wb.save("D:/MG_MGX/outputs/qa_r3/data.xlsx")
except Exception:
    get_logger(__name__).debug("swallowed", exc_info=True)
try:
    from PIL import Image
    Image.new("RGB", (200, 200), color="blue").save("D:/MG_MGX/outputs/qa_r3/test.png")
    Image.new("RGB", (200, 200), color="red").save("D:/MG_MGX/outputs/qa_r3/test2.png")
    Image.new("RGB", (300, 100), color="white").save("D:/MG_MGX/outputs/qa_r3/watermark.png")
except Exception:
    get_logger(__name__).debug("swallowed", exc_info=True)
try:
    from reportlab.pdfgen import canvas
    c = canvas.Canvas("D:/MG_MGX/outputs/qa_r3/test.pdf")
    c.drawString(100, 750, "Hello PDF")
    c.save()
    c2 = canvas.Canvas("D:/MG_MGX/outputs/qa_r3/test2.pdf")
    c2.drawString(100, 750, "PDF 2")
    c2.save()
except Exception:
    get_logger(__name__).debug("swallowed", exc_info=True)
# PPT 源 - 用 CSV 代替
import shutil
shutil.copy("D:/MG_MGX/outputs/qa_r3/data.csv", "D:/MG_MGX/outputs/qa_r3/ppt_data.csv")
# wav
import wave, struct
with wave.open("D:/MG_MGX/outputs/qa_r3/test.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
    for i in range(100):
        w.writeframes(struct.pack("<h", 0))
# mp4
with open("D:/MG_MGX/outputs/qa_r3/test.mp4", "wb") as f:
    f.write(b'\x00\x00\x00\x20ftypmp42\x00\x00\x00\x00mp42isom')

# 一些 PDF
try:
    from reportlab.pdfgen import canvas as _c
    for i in range(3):
        cc = _c.Canvas(f"D:/MG_MGX/outputs/qa_r3/doc{i+1}.pdf")
        cc.drawString(50, 700, f"Doc {i+1}")
        cc.save()
except Exception:
    get_logger(__name__).debug("swallowed", exc_info=True)
# 一些 PNG
try:
    from PIL import Image
    for i in range(3):
        Image.new("RGB", (400, 300), color=(i*80, 100, 150)).save(f"D:/MG_MGX/outputs/qa_r3/img{i+1}.png")
except Exception:
    get_logger(__name__).debug("swallowed", exc_info=True)
# backup 源目录 + 文件
os.makedirs("D:/MG_MGX/outputs/qa_r3/backup_src/sub1", exist_ok=True)
os.makedirs("D:/MG_MGX/outputs/qa_r3/backup_src/sub2", exist_ok=True)
with open("D:/MG_MGX/outputs/qa_r3/backup_src/a.txt", "w") as f:
    f.write("a" * 100)
with open("D:/MG_MGX/outputs/qa_r3/backup_src/b.txt", "w") as f:
    f.write("b" * 100)
with open("D:/MG_MGX/outputs/qa_r3/backup_src/sub1/c.txt", "w") as f:
    f.write("c" * 100)

# duplicate finder 测试
os.makedirs("D:/MG_MGX/outputs/qa_r3/dup_src", exist_ok=True)
content = "duplicate content " * 50
for name in ["f1.txt", "f2.txt", "f3.txt"]:
    with open(f"D:/MG_MGX/outputs/qa_r3/dup_src/{name}", "w") as f:
        f.write(content)

# large file scanner
with open("D:/MG_MGX/outputs/qa_r3/large.bin", "wb") as f:
    f.write(b"\x00" * (10 * 1024 * 1024))  # 10MB

# cron task spec
with open("D:/MG_MGX/outputs/qa_r3/cron.json", "w") as f:
    f.write('{"name": "test_task", "command": "echo hello", "schedule": "0 9 * * *"}')


def construct_required_inputs(name: str, cls) -> dict:
    inst = cls()
    schema = getattr(inst, "input_schema", None)
    if schema is None or not hasattr(schema, "model_fields"):
        return {}
    inputs = {}
    for fname, finfo in schema.model_fields.items():
        # PydanticUndefined = 必填
        # Ellipsis (...) = 必填 (Pydantic 旧式)
        # None = 字段允许 None (通常表示可选)
        # 其它 = 有默认值
        is_required = finfo.default is ... or str(type(finfo.default).__name__) == "PydanticUndefinedType"
        if not is_required:
            continue
        f_lower = fname.lower()
        # 字段名特化
        if f_lower in ("csv", "csv_path", "input_csv", "file_csv", "source_csv"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/data.csv"
        elif f_lower in ("csv_files", "csv_list", "files", "input_files", "file_list", "source_files", "inputs"):
            # inputs 是关键字, 按 workflow 名分流 (pdf_merge 给 pdf, csv_merge 给 csv)
            if "pdf" in name:
                inputs[fname] = ["D:/MG_MGX/outputs/qa_r3/test.pdf", "D:/MG_MGX/outputs/qa_r3/test2.pdf"]
            else:
                inputs[fname] = ["D:/MG_MGX/outputs/qa_r3/data.csv", "D:/MG_MGX/outputs/qa_r3/data.csv"]
        elif f_lower in ("json", "json_path", "input_json", "file_json", "json_file"):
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
        elif f_lower in ("image", "image_path", "input_image", "source_image", "input_img", "img"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.png"
        elif f_lower == "source":
            # source 含义按 workflow 分类 (backup 源目录 vs image 源文件)
            if "backup" in name or "organize" in name or "desktop" in name or "rename" in name:
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/backup_src"
            else:
                inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.png"
        elif f_lower in ("image2", "image_path2", "watermark_image"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test2.png"
        elif f_lower in ("output", "output_path", "output_file", "output_dir", "output_csv", "output_json", "output_table", "result_path"):
            if any(k in name for k in ("image", "watermark", "viz", "screenshot")):
                inputs[fname] = f"D:/MG_MGX/outputs/qa_r3/out_{name}.png"
            elif "pdf" in name:
                inputs[fname] = f"D:/MG_MGX/outputs/qa_r3/out_{name}.pdf"
            elif "ppt" in name:
                inputs[fname] = f"D:/MG_MGX/outputs/qa_r3/out_{name}.pptx"
            elif "json" in name or "table" in name:
                inputs[fname] = f"D:/MG_MGX/outputs/qa_r3/out_{name}.json"
            elif "csv" in name:
                inputs[fname] = f"D:/MG_MGX/outputs/qa_r3/out_{name}.csv"
            else:
                inputs[fname] = f"D:/MG_MGX/outputs/qa_r3/out_{name}.txt"
        elif f_lower in ("pdf", "pdf_path", "input_pdf"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/test.pdf"
        elif f_lower in ("pdfs", "pdf_list", "input_pdfs"):
            inputs[fname] = ["D:/MG_MGX/outputs/qa_r3/test.pdf", "D:/MG_MGX/outputs/qa_r3/test2.pdf"]
        # pdf_list 之前会接到 csv 路径 (在 csv_files 链), 单独 fix
        elif f_lower == "pdfs_list":
            inputs[fname] = ["D:/MG_MGX/outputs/qa_r3/test.pdf", "D:/MG_MGX/outputs/qa_r3/test2.pdf"]
        elif f_lower in ("ppt", "ppt_path", "output_ppt", "output_pptx", "output_ppt_path"):
            inputs[fname] = f"D:/MG_MGX/outputs/qa_r3/out_{name}.pptx"
        elif f_lower in ("source_path", "path", "target_path"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/backup_src"
        elif f_lower in ("dest_path", "destination_path", "backup_path", "target_dir"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/backup_dst"
        elif f_lower in ("source_dir", "source", "directory", "dir", "folder", "root_dir", "scan_dir", "target_dir_2"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/backup_src"
        elif f_lower in ("file_path", "filepath"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/data.csv"
        elif f_lower in ("input_dir", "input_directory", "watch_dir"):
            inputs[fname] = "D:/MG_MGX/outputs/qa_r3/backup_src"
        elif f_lower in ("url", "target_url", "page_url", "start_url", "image_url"):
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
        elif f_lower in ("bvid", "aid", "video_id", "note_id"):
            inputs[fname] = "1"
        elif f_lower in ("from_currency",):
            inputs[fname] = "USD"
        elif f_lower in ("to_currency",):
            inputs[fname] = "CNY"
        elif f_lower in ("amount",):
            inputs[fname] = 100.0
        elif f_lower in ("city",):
            inputs[fname] = "北京"
        elif f_lower in ("ip",):
            inputs[fname] = "8.8.8.8"
        elif f_lower in ("domain",):
            inputs[fname] = "example.com"
        elif f_lower in ("category",):
            inputs[fname] = "tech"
        elif f_lower in ("currency",):
            inputs[fname] = "CNY"  # 走 base 货币
        elif f_lower in ("target_currency", "target"):
            inputs[fname] = "USD"
        elif f_lower in ("nu", "tracking", "tracking_no", "tracking_number"):
            inputs[fname] = "1234567890"
        elif f_lower in ("destination", "dst", "dest", "to_city", "to_airport", "arrival"):
            inputs[fname] = "SHA"
        elif f_lower in ("origin", "src", "from_city", "from_airport"):
            inputs[fname] = "BJS"
        elif f_lower in ("date", "departure_date", "flight_date", "schedule_date"):
            inputs[fname] = "2026-12-31"
        elif f_lower in ("text", "content", "message", "body"):
            inputs[fname] = "Hello world 这是一段测试文本 用于生成语音和图像"
        elif f_lower in ("sub", "lang", "language"):
            inputs[fname] = "zh"
        elif f_lower in ("type", "mp_type", "feed_type", "list_type"):
            inputs[fname] = "hot"
        elif f_lower in ("engine", "ocr_engine", "translate_engine"):
            inputs[fname] = "paddleocr"
        elif f_lower in ("voice", "voice_id"):
            inputs[fname] = "default"
        elif f_lower in ("cookie", "cookies"):
            inputs[fname] = ""
        elif f_lower in ("title",):
            inputs[fname] = "test"
        elif f_lower in ("playwright",):
            inputs[fname] = False
        elif f_lower in ("headless",):
            inputs[fname] = True
        elif f_lower in ("actions",):
            inputs[fname] = [{"action": "click", "selector": "#submit"}]
        elif f_lower in ("fields",):
            inputs[fname] = [{"name": "user", "selector": "#user", "value": "test"}]
        elif f_lower in ("selectors",):
            inputs[fname] = {"#user": "test"}
        elif f_lower in ("credentials", "login_data"):
            inputs[fname] = {"username": "test", "password": "test"}
        elif f_lower in ("account", "email_account"):
            inputs[fname] = "test@example.com"
        elif f_lower in ("password",):
            inputs[fname] = "test"
        elif f_lower in ("site", "site_name", "site_key", "target_site"):
            inputs[fname] = "example"
        elif f_lower in ("max_size", "size", "max_depth", "limit", "max_results", "min_size"):
            inputs[fname] = 10
        elif f_lower in ("start", "offset", "page", "page_num", "start_index"):
            inputs[fname] = 0
        elif f_lower in ("count", "num", "top_n", "n", "num_files"):
            inputs[fname] = 5
        elif f_lower in ("rule", "rules", "match_pattern", "pattern"):
            inputs[fname] = ".*"
        elif f_lower in ("rename_pattern", "new_name", "prefix", "suffix", "new_pattern", "replacement"):
            inputs[fname] = "renamed_{n}{ext}"
        elif f_lower in ("cron", "cron_expr", "cron_expression", "schedule"):
            inputs[fname] = "0 9 * * *"
        elif f_lower in ("command", "cmd", "shell_command", "script"):
            inputs[fname] = "echo hello"
        elif f_lower in ("data", "rows", "records", "table_data", "csv_data"):
            inputs[fname] = [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
        elif f_lower in ("format", "output_format", "file_format"):
            inputs[fname] = "json"
        elif f_lower in ("threshold",):
            inputs[fname] = 5
        elif f_lower in ("text_color", "color"):
            inputs[fname] = "white"
        elif f_lower in ("position",):
            inputs[fname] = "bottom-right"
        elif f_lower in ("font_size",):
            inputs[fname] = 24
        elif f_lower in ("opacity",):
            inputs[fname] = 0.5
        elif f_lower in ("start_time", "from_time"):
            inputs[fname] = 0
        elif f_lower in ("end_time", "to_t", "duration"):
            inputs[fname] = 5
        elif f_lower in ("mode", "output_mode"):
            inputs[fname] = "default"
        elif f_lower in ("recursive", "recursively"):
            inputs[fname] = False
        elif f_lower in ("dry_run",):
            inputs[fname] = True
        elif f_lower in ("include_hidden",):
            inputs[fname] = False
        elif f_lower in ("charset", "encoding"):
            inputs[fname] = "utf-8"
        elif f_lower in ("output_columns", "columns", "selected_columns"):
            inputs[fname] = ["name", "value"]
        elif f_lower in ("group_by", "group", "group_column"):
            inputs[fname] = "name"
        elif f_lower in ("agg", "aggregation", "agg_func"):
            inputs[fname] = "sum"
        elif f_lower in ("chart_type", "viz_type", "plot_type"):
            inputs[fname] = "bar"
        elif f_lower in ("x_column", "x_field"):
            inputs[fname] = "name"
        elif f_lower in ("y_column", "y_field", "value_column"):
            inputs[fname] = "value"
        elif f_lower in ("title_field",):
            inputs[fname] = "name"
        elif f_lower in ("operations", "ops", "transforms"):
            inputs[fname] = ["sum"]
        elif f_lower in ("options", "extra_options"):
            inputs[fname] = {}
        elif f_lower in ("subject",):
            inputs[fname] = "test subject"
        elif f_lower in ("to", "recipients", "to_addrs"):
            inputs[fname] = ["test@example.com"]
        elif f_lower in ("from_addr", "from_email"):
            inputs[fname] = "sender@example.com"
        elif f_lower in ("folder", "mailbox", "imap_folder"):
            inputs[fname] = "INBOX"
        elif f_lower in ("port",):
            inputs[fname] = 993
        elif f_lower in ("server", "host", "imap_host", "smtp_host"):
            inputs[fname] = "imap.example.com"
        elif f_lower in ("method", "http_method"):
            inputs[fname] = "GET"
        elif f_lower in ("headers", "http_headers"):
            inputs[fname] = {}
        elif f_lower in ("payload", "data_payload", "request_body"):
            inputs[fname] = {}
        elif f_lower in ("template", "tmpl"):
            inputs[fname] = "default"
        elif f_lower in ("style", "theme", "template_style"):
            inputs[fname] = "default"
        elif f_lower in ("slides", "pages"):
            inputs[fname] = [{"title": "Slide 1", "content": "Hello", "bullet_points": ["点 1", "点 2"]}, {"title": "Slide 2", "content": "World", "bullet_points": []}]
        elif f_lower in ("slide_count",):
            inputs[fname] = 3
        elif f_lower in ("author",):
            inputs[fname] = "test"
        elif f_lower in ("session_id",):
            inputs[fname] = "test_session"
        elif f_lower in ("token", "api_key", "auth_token"):
            inputs[fname] = "test_token"
        elif f_lower in ("retry", "max_retries"):
            inputs[fname] = 0
        elif f_lower in ("timeout", "timeout_ms", "wait"):
            inputs[fname] = 30
        elif f_lower in ("platform",):
            inputs[fname] = "wechat"
        elif f_lower in ("mp_id", "mp_name", "account_name"):
            inputs[fname] = "test_mp"
        elif f_lower in ("article_url", "url_article"):
            inputs[fname] = "https://example.com"
        elif f_lower in ("user_agent", "ua"):
            inputs[fname] = "Mozilla/5.0"
        elif f_lower in ("proxy",):
            inputs[fname] = None
        elif f_lower in ("region", "area", "country"):
            inputs[fname] = "CN"
        else:
            ann = str(finfo.annotation)
            if "int" in ann.lower() and "str" not in ann.lower():
                inputs[fname] = 1
            elif "bool" in ann.lower():
                inputs[fname] = True
            elif "float" in ann.lower():
                inputs[fname] = 1.0
            elif "list" in ann.lower() or "List[" in ann or "Dict" in ann or "dict" in ann.lower():
                inputs[fname] = []
            else:
                inputs[fname] = "test_value"
    return inputs


print("=" * 60)
print("  50 workflow 端到端 (改进 mock)")
print("=" * 60)
ok: list[tuple[str, float]] = []
fail_by_type: dict[str, list] = {}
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
            # 分类
            if "validation error" in err_msg.lower() or "Input validation" in err_msg:
                key = "schema_validation"
            elif "Invalid IP" in err_msg or "not found" in err_msg.lower() or "Currency not found" in err_msg:
                key = "step_business"
            elif "fetch" in err_msg.lower() or "Failed to fetch" in err_msg:
                key = "network"
            elif "Critical step" in err_msg:
                key = "critical_step"
            else:
                key = "other"
            fail_by_type.setdefault(key, []).append((name, err_msg[:150]))
    except Exception as e:
        fail_by_type.setdefault("exception", []).append((name, f"{type(e).__name__}: {e}"[:200]))

print(f"\n=== 统计: success={len(ok)} failed={sum(len(v) for v in fail_by_type.values())} ===\n")
print(f"SUCCESS ({len(ok)}):")
for n, dt in ok:
    print(f"  [OK]   {n:25s} {dt:>6.0f}ms")
for k, items in fail_by_type.items():
    print(f"\nFAILED [{k}] ({len(items)}):")
    for n, e in items:
        print(f"  [FAIL] {n:25s} {e}")
