"""QA-R3-2 检查 workflow input_schema 字段是否真被用上."""

import ast
import os
import sys
sys.path.insert(0, r"D:\MG_MGX")

import mg.workflows.query.weather
import mg.workflows.query.express
import mg.workflows.query.stock
import mg.workflows.query.exchange_rate
import mg.workflows.query.news
import mg.workflows.query.ip_whois
import mg.workflows.query.flight
import mg.workflows.query.github_repo
import mg.workflows.resource.wechat_article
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
from mg.workflows.base import BaseWorkflow
import inspect

reg = WorkflowRegistry()
print(f"Total workflows: {len(reg.list_all())}\n")

# 检查每个 workflow: input_schema 字段 vs step 函数真正使用的字段
print("=" * 60)
print("  workflow input_schema 字段 vs step 使用")
print("=" * 60)

unused_fields_total = 0
real_workflows = 0
for name, cls in sorted(reg.list_all().items()):
    inst = cls()
    schema = getattr(inst, "input_schema", None)
    if schema is None or not hasattr(schema, "model_fields"):
        continue
    real_workflows += 1
    # 收集 schema 字段名
    schema_fields = set(schema.model_fields.keys())
    # 收集 step 函数里实际访问的字段 (从 ctx.outputs 引用 + step 的 dict)
    src_file = inspect.getfile(cls)
    with open(src_file, "r", encoding="utf-8") as f:
        src = f.read()
    # 简单: 看 inputs[...] 引用
    used_fields = set()
    for f_name in schema_fields:
        # 看 inputs["xxx"] 或 inputs.get("xxx") 或 schema 引用
        if f'inputs["{f_name}"]' in src or f"inputs['{f_name}']" in src or f'inputs.get("{f_name}")' in src or f"inputs.get('{f_name}')" in src:
            used_fields.add(f_name)
    unused = schema_fields - used_fields
    if unused:
        print(f"  {name}: schema={list(schema_fields)}, used={list(used_fields)}, UNUSED={list(unused)}")
        unused_fields_total += len(unused)
    # else:
    #     print(f"  {name}: schema={list(schema_fields)} all used OK")

print(f"\n真 workflow: {real_workflows}, 共 unused fields: {unused_fields_total}")

# 关键: 跑每个 workflow, 看缺必填字段时是否真报
print("\n" + "=" * 60)
print("  50 workflow 跑 {缺所有必填}, 应该全部 FAIL")
print("=" * 60)

from mg.workflows.cache import WorkflowCache
# 跑 N 次避免 cache 干扰
ok_run = 0
fail_run = 0
err_run = 0
for name, cls in sorted(reg.list_all().items()):
    try:
        inst = cls()
        # 故意空 inputs
        cache = WorkflowCache()
        result = inst.run({}, cache=cache, use_cache=False)
        if result.status.value == "success":
            ok_run += 1
            print(f"  [??空也成功??] {name}")
        else:
            fail_run += 1
    except Exception as e:
        err_run += 1
print(f"\n空 inputs 结果: success={ok_run}, failed={fail_run}, err={err_run}")
print("(注: 空 inputs 全部 failed 说明 workflow 校验正常, 有 success 说明缺必填没校验)")
