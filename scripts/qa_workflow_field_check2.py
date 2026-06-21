"""QA-R3-2b 严格扫所有 workflow field 使用 + 缺必填校验."""

import ast
import os
import re
import sys

sys.path.insert(0, r"D:\MG_MGX")

# 注册所有 workflow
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
import inspect
import json

reg = WorkflowRegistry()
print(f"Total workflows: {len(reg.list_all())}\n")

# 1. UNUSED 字段: schema 定义但 step 没引用的
print("=" * 60)
print("  UNUSED schema 字段 (定义但 step 里没用)")
print("=" * 60)
unused_by_wf: list[tuple[str, list[str]]] = []
for name, cls in sorted(reg.list_all().items()):
    inst = cls()
    schema = getattr(inst, "input_schema", None)
    if schema is None or not hasattr(schema, "model_fields"):
        continue
    src_file = inspect.getfile(cls)
    with open(src_file, "r", encoding="utf-8") as f:
        src = f.read()
    schema_fields = list(schema.model_fields.keys())
    used = []
    unused = []
    for f_name in schema_fields:
        # 多种引用方式
        if any(p in src for p in [
            f'inputs["{f_name}"]', f"inputs['{f_name}']",
            f'inputs.get("{f_name}")', f"inputs.get('{f_name}')",
            f'.{f_name}=', f'.{f_name} ',  # keyword arg
            f'"{f_name}"', f"'{f_name}'",  # 字符串引用
        ]):
            used.append(f_name)
        else:
            unused.append(f_name)
    if unused:
        unused_by_wf.append((name, unused))
        print(f"  {name}: UNUSED={unused}")

# 2. 缺必填字段校验缺失
print("\n" + "=" * 60)
print("  缺必填字段 跑空 inputs (status=success 表示校验缺失)")
print("=" * 60)
from mg.workflows.cache import WorkflowCache
no_validation: list[str] = []
for name, cls in sorted(reg.list_all().items()):
    try:
        inst = cls()
        cache = WorkflowCache()
        result = inst.run({}, cache=cache, use_cache=False)
        if result.status.value == "success":
            no_validation.append(name)
            print(f"  [!!] {name}: 空 inputs 仍 success")
    except Exception:
        get_logger(__name__).debug("swallowed", exc_info=True)
print(f"\n校验缺失: {len(no_validation)} / {len(reg.list_all())}")
if no_validation:
    print("  workflow:", no_validation)
