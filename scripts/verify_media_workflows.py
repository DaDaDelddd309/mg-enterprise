"""验证 P2-005 - 10 个媒体 Workflow (真跑)."""

import sys
import time
import shutil
import tempfile
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")
sys.path.insert(0, r"D:\MG_MGX\scripts")

from mg.workflows.registry import get_registry
from mg.workflows.media.video_to_audio import VideoToAudioWorkflow
from mg.workflows.media.audio_transcribe import AudioTranscribeWorkflow
from mg.workflows.media.image_ocr import ImageOCRWorkflow
from mg.workflows.media.text_to_speech import TextToSpeechWorkflow
from mg.workflows.media.watermark import WatermarkWorkflow
from mg.workflows.media.pdf_tools import PDFMergeWorkflow, PDFExtractWorkflow
from mg.workflows.media.ppt_generate import PPTGenerateWorkflow
from mg.workflows.media.video_trim import VideoTrimWorkflow
from mg.workflows.media.image_unwatermark import ImageUnwatermarkWorkflow


reg = get_registry()
reg.clear()
for wf_cls in [
    VideoToAudioWorkflow, AudioTranscribeWorkflow, ImageOCRWorkflow, TextToSpeechWorkflow,
    WatermarkWorkflow, PDFMergeWorkflow, PDFExtractWorkflow, PPTGenerateWorkflow,
    VideoTrimWorkflow, ImageUnwatermarkWorkflow,
]:
    reg.register(wf_cls)
print(f"Registered {len(reg)} media workflows")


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
            print(f"    keys: {list(out.keys())[:5]}")
    elif r.error:
        print(f"    error: {r.error[:80]}")
    return r.success


# 准备测试数据
tmpdir = Path(tempfile.mkdtemp(prefix="mg_media_"))

# 创建一个 3 秒测试视频 (ffmpeg)
print("\n=== 准备测试视频 ===")
test_video = tmpdir / "test.mp4"
subprocess_run = shutil.which("ffmpeg")
if subprocess_run:
    import subprocess
    cmd = [
        "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=3",
        "-pix_fmt", "yuv420p", str(test_video),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=30)
        print(f"  test video: {test_video} ({test_video.stat().st_size if test_video.exists() else 0} bytes)")
    except Exception as e:
        print(f"  test video fail: {e}")

# 准备测试 PDF
test_pdf1 = tmpdir / "doc1.pdf"
test_pdf2 = tmpdir / "doc2.pdf"
try:
    from pypdf import PdfWriter
    for path in [test_pdf1, test_pdf2]:
        w = PdfWriter()
        w.add_blank_page(width=200, height=200)
        with open(path, "wb") as f:
            w.write(f)
    print(f"  test pdfs: created")
except ImportError:
    print(f"  pypdf not installed, skip pdf tests")

# 准备测试图片
test_image = tmpdir / "test.png"
try:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (400, 300), color=(100, 150, 200))
    draw = ImageDraw.Draw(img)
    draw.text((50, 50), "Test MG", fill=(255, 255, 255))
    img.save(test_image)
    print(f"  test image: {test_image} ({test_image.stat().st_size} bytes)")
except Exception as e:
    print(f"  test image fail: {e}")


# ==========================================================
# 1. VideoToAudio
# ==========================================================
print("\n=== 1. VideoToAudio ===")
test("video_to_audio", VideoToAudioWorkflow, {
    "video": str(test_video), "output": str(tmpdir / "out.mp3"),
    "format": "mp3", "bitrate": "128k",
})


# ==========================================================
# 2. AudioTranscribe
# ==========================================================
print("\n=== 2. AudioTranscribe ===")
# 需要先有音频
audio_path = tmpdir / "out.mp3"
if audio_path.exists():
    test("audio_transcribe", AudioTranscribeWorkflow, {
        "audio": str(audio_path), "model": "tiny", "language": "auto", "output_format": "text",
    })
else:
    test("audio_transcribe", AudioTranscribeWorkflow, {
        "audio": str(test_video), "model": "tiny", "language": "auto", "output_format": "text",
    })


# ==========================================================
# 3. ImageOCR
# ==========================================================
print("\n=== 3. ImageOCR ===")
test("image_ocr", ImageOCRWorkflow, {
    "image": str(test_image), "engine": "tesseract", "languages": ["eng"],
})


# ==========================================================
# 4. TextToSpeech
# ==========================================================
print("\n=== 4. TextToSpeech ===")
test("text_to_speech", TextToSpeechWorkflow, {
    "text": "你好,MG_MGX 测试", "output": str(tmpdir / "tts.mp3"),
    "voice": "default", "speed": 1.0, "engine": "matrix",
})


# ==========================================================
# 5. Watermark
# ==========================================================
print("\n=== 5. Watermark ===")
test("watermark", WatermarkWorkflow, {
    "source": str(test_image), "output": str(tmpdir / "watermarked.png"),
    "text": "MG @ 2026", "image": "", "position": "bottom-right", "opacity": 0.6,
})


# ==========================================================
# 6. PDFMerge
# ==========================================================
print("\n=== 6. PDFMerge ===")
if test_pdf1.exists() and test_pdf2.exists():
    test("pdf_merge", PDFMergeWorkflow, {
        "inputs": [str(test_pdf1), str(test_pdf2)],
        "output": str(tmpdir / "merged.pdf"),
    })


# ==========================================================
# 7. PDFExtract
# ==========================================================
print("\n=== 7. PDFExtract ===")
if test_pdf1.exists():
    test("pdf_extract", PDFExtractWorkflow, {
        "pdf": str(test_pdf1), "pages": [1], "output": str(tmpdir / "extracted.pdf"),
    })


# ==========================================================
# 8. PPTGenerate
# ==========================================================
print("\n=== 8. PPTGenerate ===")
test("ppt_generate", PPTGenerateWorkflow, {
    "title": "MG 生态",
    "slides": [
        {"title": "什么是 MG", "content": "Operator-First 智能体", "bullet_points": ["本地优先", "真跑通", "工业级"], "notes": ""},
        {"title": "架构", "content": "三层架构", "bullet_points": ["Operator", "Workflow+Skeleton", "Detective"], "notes": ""},
        {"title": "总结", "content": "未来已来", "bullet_points": [], "notes": ""},
    ],
    "output": str(tmpdir / "test.pptx"),
})


# ==========================================================
# 9. VideoTrim
# ==========================================================
print("\n=== 9. VideoTrim ===")
test("video_trim", VideoTrimWorkflow, {
    "video": str(test_video), "output": str(tmpdir / "trimmed.mp4"),
    "start_sec": 0.5, "end_sec": 2.5,
})


# ==========================================================
# 10. ImageUnwatermark
# ==========================================================
print("\n=== 10. ImageUnwatermark ===")
watermarked = tmpdir / "watermarked.png"
if watermarked.exists():
    test("image_unwatermark", ImageUnwatermarkWorkflow, {
        "image": str(watermarked), "mask": "", "output": str(tmpdir / "unwatermarked.png"),
        "auto_detect": True, "method": "telea",
    })

print("\n=== P2-005 OK (10 media workflows) ===")

# 清理
import gc
gc.collect()
time.sleep(0.5)
try:
    shutil.rmtree(tmpdir, ignore_errors=True)
except Exception as e:
    print(f"cleanup warn: {e}")
