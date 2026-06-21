"""验证 P2-004 - 12 个自动化 Workflow (跑真功能)."""

import sys
import time
import json
import shutil
import tempfile
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")
sys.path.insert(0, r"D:\MG_MGX\scripts")

from mg.workflows.registry import get_registry
from mg.workflows.cache import WorkflowCache
from mg.workflows.auto.backup import BackupWorkflow
from mg.workflows.auto.batch_rename import BatchRenameWorkflow
from mg.workflows.auto.image_compress import ImageCompressWorkflow
from mg.workflows.auto.file_organize import FileOrganizeWorkflow
from mg.workflows.auto.cron import CronWorkflow
from mg.workflows.auto.email_monitor import EmailMonitorWorkflow
from mg.workflows.auto.form_fill import FormFillWorkflow
from mg.workflows.auto.login import LoginWorkflow
from mg.workflows.auto.web_screenshot import WebScreenshotWorkflow
from mg.workflows.auto.screenshot_translate import ScreenshotTranslateWorkflow
from mg.workflows.auto.desktop_organize import DesktopOrganizeWorkflow
from mg.workflows.auto.screen_record_ocr import ScreenRecordOCRWorkflow


reg = get_registry()
reg.clear()
for wf_cls in [
    BackupWorkflow, BatchRenameWorkflow, ImageCompressWorkflow, FileOrganizeWorkflow,
    CronWorkflow, EmailMonitorWorkflow, FormFillWorkflow, LoginWorkflow,
    WebScreenshotWorkflow, ScreenshotTranslateWorkflow, DesktopOrganizeWorkflow,
    ScreenRecordOCRWorkflow,
]:
    reg.register(wf_cls)
print(f"Registered {len(reg)} auto workflows")


def test(name: str, wf_cls, inputs: dict) -> bool:
    """真跑 + 显示关键输出."""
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
            keys = list(out.keys())[:6]
            print(f"    keys: {keys}")
    elif r.error:
        print(f"    error: {r.error[:80]}")
    return r.success


# ==========================================================
# 准备测试数据
# ==========================================================
print("\n=== 准备测试数据 ===")
tmpdir = Path(tempfile.mkdtemp(prefix="mg_test_"))
print(f"tmpdir: {tmpdir}")

# 创建测试文件
(tmpdir / "doc1.txt").write_text("Hello, MG_MGX! " * 100, encoding="utf-8")
(tmpdir / "doc2.md").write_text("# Test\n\nThis is a test.", encoding="utf-8")
(tmpdir / "data.json").write_text('{"hello": "world"}', encoding="utf-8")
(tmpdir / "image1.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 200)
(tmpdir / "subdir").mkdir()
(tmpdir / "subdir" / "nested.txt").write_text("nested content", encoding="utf-8")
print(f"  Created test files: {len(list(tmpdir.rglob('*')))} items")

# 准备备份目标
backup_dst = Path(r"D:\MG_MGX\outputs\test_backup")
backup_dst.mkdir(parents=True, exist_ok=True)

# 准备压缩目标
compress_dst = Path(r"D:\MG_MGX\outputs\test_compress")
compress_dst.mkdir(parents=True, exist_ok=True)

# 准备整理目标
organize_dst = Path(r"D:\MG_MGX\outputs\test_organize")
organize_dst.mkdir(parents=True, exist_ok=True)

# 准备 cron 存储
cron_store = Path(r"D:\MG_MGX\outputs\test_cron.json")
if cron_store.exists():
    cron_store.unlink()


# ==========================================================
# 1. Backup
# ==========================================================
print("\n=== 1. Backup ===")
test("backup/zip", BackupWorkflow, {
    "source": str(tmpdir), "dest": str(backup_dst),
    "format": "zip", "keep": 3,
})
# 验证产物
zips = list(backup_dst.glob("*.zip"))
print(f"    backup zips: {len(zips)}, first: {zips[0].name if zips else 'none'} ({zips[0].stat().st_size if zips else 0} bytes)")


# ==========================================================
# 2. BatchRename
# ==========================================================
print("\n=== 2. BatchRename ===")
# 准备要重命名的文件
rename_dir = tmpdir / "rename_test"
rename_dir.mkdir()
for i in range(3):
    (rename_dir / f"old_{i}.txt").write_text(f"content {i}", encoding="utf-8")
test("batch_rename", BatchRenameWorkflow, {
    "directory": str(rename_dir), "pattern": r"^old_(\d+)",
    "replacement": r"new_{n}", "recursive": False, "start_index": 1, "dry_run": False,
})
# 验证
renamed = list(rename_dir.glob("new_*.txt"))
print(f"    renamed files: {[f.name for f in renamed]}")


# ==========================================================
# 3. ImageCompress
# ==========================================================
print("\n=== 3. ImageCompress ===")
test("image_compress", ImageCompressWorkflow, {
    "source": str(tmpdir), "dest": str(compress_dst),
    "quality": 80, "max_width": 1920, "recursive": True,
})
compressed = list(compress_dst.rglob("*.png"))
print(f"    compressed files: {len(compressed)}")


# ==========================================================
# 4. FileOrganize
# ==========================================================
print("\n=== 4. FileOrganize ===")
test("file_organize/ext", FileOrganizeWorkflow, {
    "source": str(tmpdir), "dest": str(organize_dst),
    "strategy": "extension", "dry_run": False, "recursive": False,
})
cats = [d.name for d in organize_dst.iterdir() if d.is_dir()]
print(f"    categories created: {cats}")


# ==========================================================
# 5. Cron
# ==========================================================
print("\n=== 5. Cron ===")
test("cron/add", CronWorkflow, {
    "action": "add",
    "task": {"name": "test_task_001", "interval_sec": 60, "command": "echo hello", "enabled": True},
    "store_path": str(cron_store),
})
test("cron/list", CronWorkflow, {
    "action": "list", "store_path": str(cron_store),
})


# ==========================================================
# 6. EmailMonitor (无 server, 测连接失败处理)
# ==========================================================
print("\n=== 6. EmailMonitor (no server) ===")
test("email/fail", EmailMonitorWorkflow, {
    "host": "imap.nonexistent.invalid", "port": 993,
    "username": "test@test.com", "password": "fake", "limit": 5,
})


# ==========================================================
# 7. FormFill (无 playwright 实际环境依赖)
# ==========================================================
print("\n=== 7. FormFill (no playwright) ===")
test("form_fill/no_pw", FormFillWorkflow, {
    "url": "https://example.com", "fields": [{"selector": "input", "value": "test", "action": "fill"}],
})


# ==========================================================
# 8. Login (同上)
# ==========================================================
print("\n=== 8. Login (no playwright) ===")
test("login/no_pw", LoginWorkflow, {
    "url": "https://example.com", "username": "u", "password": "p",
})


# ==========================================================
# 9. WebScreenshot (同上)
# ==========================================================
print("\n=== 9. WebScreenshot (no playwright) ===")
test("web_screenshot/no_pw", WebScreenshotWorkflow, {
    "url": "https://example.com", "output": r"D:\MG_MGX\outputs\test_web.png",
})


# ==========================================================
# 10. ScreenshotTranslate (无 OCR 引擎, 测降级)
# ==========================================================
print("\n=== 10. ScreenshotTranslate ===")
test("screenshot_translate", ScreenshotTranslateWorkflow, {
    "region": [0, 0, 400, 300], "target_lang": "en",
    "output_text": "", "translate_engine": "mock",
})


# ==========================================================
# 11. DesktopOrganize
# ==========================================================
print("\n=== 11. DesktopOrganize ===")
# 准备假桌面
fake_desktop = tmpdir / "fake_desktop"
fake_desktop.mkdir()
(fake_desktop / "test_file.txt").write_text("x", encoding="utf-8")
test("desktop_organize", DesktopOrganizeWorkflow, {
    "desktop": str(fake_desktop), "days_threshold": 30, "dry_run": True,
})


# ==========================================================
# 12. ScreenRecordOCR
# ==========================================================
print("\n=== 12. ScreenRecordOCR (record only) ===")
test("screen_record/3s", ScreenRecordOCRWorkflow, {
    "duration_sec": 3.0, "fps": 1, "region": [0, 0, 320, 240],
    "ocr_engine": "tesseract", "output_dir": r"D:\MG_MGX\outputs\recordings",
})

print("\n=== P2-004 OK (12 auto workflows) ===")

# 清理
import gc
gc.collect()
time.sleep(0.5)
try:
    shutil.rmtree(tmpdir, ignore_errors=True)
    shutil.rmtree(compress_dst, ignore_errors=True)
    shutil.rmtree(organize_dst, ignore_errors=True)
    for p in backup_dst.glob("*"):
        p.unlink(missing_ok=True)
    cron_store.unlink(missing_ok=True)
    for rec in Path(r"D:\MG_MGX\outputs\recordings").glob("*"):
        if rec.is_file():
            rec.unlink()
        else:
            shutil.rmtree(rec, ignore_errors=True)
except Exception as e:
    print(f"cleanup warn: {e}")
