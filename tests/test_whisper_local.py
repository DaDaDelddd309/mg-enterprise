"""Whisper 本地部署测试 (W8 D2)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.whisper_local import (
    MODEL_INFO,
    ModelInfo,
    TranscribeResult,
    TranscribeSegment,
    WhisperConfig,
    WhisperImpl,
    WhisperModel,
    WhisperTranscriber,
    check_model_exists,
    get_recommended_model,
)
from mg.voice_wake import generate_silence_pcm, generate_tone_pcm


# ============== Config ==============

def test_config_defaults() -> bool:
    """默认 config."""
    cfg = WhisperConfig()
    assert cfg.model == WhisperModel.BASE
    assert cfg.impl == WhisperImpl.FASTER
    assert cfg.device == "cpu"
    assert cfg.compute_type == "int8"
    assert cfg.beam_size == 5
    print("  [PASS] test_config_defaults (base+int8)")
    return True


def test_config_env_cache() -> bool:
    """cache_dir 从 env 读."""
    import os
    os.environ["MG_WHISPER_CACHE"] = "/tmp/mg-whisper"
    cfg = WhisperConfig()
    assert cfg.cache_dir == "/tmp/mg-whisper"
    del os.environ["MG_WHISPER_CACHE"]
    print("  [PASS] test_config_env_cache")
    return True


# ============== Transcriber ==============

def test_transcriber_unloaded() -> bool:
    """未加载."""
    t = WhisperTranscriber()
    assert t.is_loaded is False
    print("  [PASS] test_transcriber_unloaded")
    return True


def test_transcriber_load_mock() -> bool:
    """加载 (无模型时 fallback mock)."""
    t = WhisperTranscriber(WhisperConfig(cache_dir="/nonexistent/cache"))
    t.load()
    # 无 faster/openai 时会 mock
    assert t.is_loaded is True
    assert t.impl == WhisperImpl.MOCK
    print(f"  [PASS] test_transcriber_load_mock (impl={t.impl.value})")
    return True


def test_transcriber_unload() -> bool:
    """卸载."""
    t = WhisperTranscriber()
    t.load()
    t.unload()
    assert t.is_loaded is False
    print("  [PASS] test_transcriber_unload")
    return True


def test_transcriber_pcm() -> bool:
    """转写 PCM (mock 返回 dummy)."""
    t = WhisperTranscriber(WhisperConfig(cache_dir="/nonexistent/cache"))
    t.load()
    pcm = generate_tone_pcm(440, 1000)
    r = t.transcribe_pcm(pcm)
    assert isinstance(r, TranscribeResult)
    assert r.text != "" or r.backend == "mock"
    assert r.duration >= 0
    assert r.elapsed_ms >= 0
    print(f"  [PASS] test_transcriber_pcm (text='{r.text[:30]}', {r.elapsed_ms}ms)")
    return True


def test_transcriber_silence() -> bool:
    """转写静音."""
    t = WhisperTranscriber(WhisperConfig(cache_dir="/nonexistent/cache"))
    t.load()
    pcm = generate_silence_pcm(500)
    r = t.transcribe_pcm(pcm)
    assert r.duration >= 0
    print(f"  [PASS] test_transcriber_silence (dur={r.duration:.1f}s)")
    return True


def test_transcriber_progress() -> bool:
    """转写 + 进度回调."""
    t = WhisperTranscriber(WhisperConfig(cache_dir="/nonexistent/cache"))
    t.load()
    progress_calls: list[float] = []
    pcm = generate_tone_pcm(440, 1000)
    r = t.transcribe_pcm(pcm, progress=lambda p: progress_calls.append(p))
    # progress 可能 0~1 次 (mock 立即完成)
    assert r is not None
    print(f"  [PASS] test_transcriber_progress ({len(progress_calls)} calls)")
    return True


def test_transcriber_singleton_load() -> bool:
    """多次 load 不重复加载."""
    t = WhisperTranscriber(WhisperConfig(cache_dir="/nonexistent/cache"))
    t.load()
    first_impl = t.impl
    t.load()  # 第二次 no-op
    assert t.impl == first_impl
    print(f"  [PASS] test_transcriber_singleton_load (no reload)")
    return True


# ============== 批量 ==============

def test_transcriber_batch() -> bool:
    """批量转写."""
    import tempfile
    import os
    t = WhisperTranscriber(WhisperConfig(cache_dir="/nonexistent/cache"))
    t.load()
    paths: list[str] = []
    for i in range(3):
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            import wave
            with wave.open(f, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(generate_tone_pcm(440, 500))
            paths.append(f.name)
    try:
        results = t.transcribe_batch(paths)
        assert len(results) == 3
        for r in results:
            assert isinstance(r, TranscribeResult)
    finally:
        for p in paths:
            os.unlink(p)
    print(f"  [PASS] test_transcriber_batch (3 files)")
    return True


# ============== Model Info ==============

def test_model_info_all() -> bool:
    """所有模型元信息."""
    assert len(MODEL_INFO) == 7
    for m in WhisperModel:
        assert m in MODEL_INFO
        info = MODEL_INFO[m]
        assert info.size_mb > 0
        assert info.required_ram_mb > 0
    print(f"  [PASS] test_model_info_all (7 models)")
    return True


def test_get_recommended_low_ram() -> bool:
    """低 RAM -> tiny."""
    m = get_recommended_model(ram_gb=1.0, lang_count=1)
    assert m == WhisperModel.TINY
    print(f"  [PASS] test_get_recommended_low_ram (1GB -> {m.value})")
    return True


def test_get_recommended_mid_ram() -> bool:
    """中 RAM -> small/medium."""
    m = get_recommended_model(ram_gb=4.0, lang_count=1)
    assert m in (WhisperModel.SMALL, WhisperModel.MEDIUM)
    m2 = get_recommended_model(ram_gb=8.0, lang_count=1)
    assert m2 in (WhisperModel.MEDIUM, WhisperModel.LARGE_V1)
    print(f"  [PASS] test_get_recommended_mid_ram (4GB->{m.value}, 8GB->{m2.value})")
    return True


def test_get_recommended_high_ram() -> bool:
    """高 RAM 多语种 -> large-v3."""
    m = get_recommended_model(ram_gb=16.0, lang_count=10)
    assert m == WhisperModel.LARGE_V3
    print(f"  [PASS] test_get_recommended_high_ram (16GB+10lang -> {m.value})")
    return True


def test_check_model_exists_no() -> bool:
    """检查不存在的模型."""
    exists = check_model_exists(WhisperModel.TINY, cache_dir="/nonexistent/cache")
    assert exists is False
    print("  [PASS] test_check_model_exists_no")
    return True


# ============== TranscribeSegment ==============

def test_segment_words() -> bool:
    """TranscribeSegment + words."""
    s = TranscribeSegment(
        id=0, start=0.0, end=1.5, text="hello",
        confidence=-0.2, no_speech_prob=0.01,
        words=[
            {"word": "hello", "start": 0.0, "end": 0.5, "prob": 0.99},
            {"word": "world", "start": 0.5, "end": 1.0, "prob": 0.95},
        ],
    )
    assert s.id == 0
    assert len(s.words) == 2
    print("  [PASS] test_segment_words (2 words)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Whisper 本地部署测试 (W8 D2)")
    print("=" * 60)
    tests = [
        test_config_defaults,
        test_config_env_cache,
        test_transcriber_unloaded,
        test_transcriber_load_mock,
        test_transcriber_unload,
        test_transcriber_pcm,
        test_transcriber_silence,
        test_transcriber_progress,
        test_transcriber_singleton_load,
        test_transcriber_batch,
        test_model_info_all,
        test_get_recommended_low_ram,
        test_get_recommended_mid_ram,
        test_get_recommended_high_ram,
        test_check_model_exists_no,
        test_segment_words,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All Whisper tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
