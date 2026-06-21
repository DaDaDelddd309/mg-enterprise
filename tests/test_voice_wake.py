"""Voice Wake + 端到端语音管道测试 (W6 D4)."""
from __future__ import annotations

import sys

sys.path.insert(0, r"D:\MG_MGX")

from mg.voice_wake import (
    AudioConfig,
    AudioPipeline,
    EdgeTTS,
    EnergyVAD,
    MockSTT,
    MockTTS,
    TTSResult,
    WakeWordDetector,
    generate_silence_pcm,
    generate_tone_pcm,
    pcm_to_db,
)


# ============== 音频工具 ==============

def test_pcm_to_db_silence() -> bool:
    """静音 -> 极低 dB."""
    silence = generate_silence_pcm(100)
    db = pcm_to_db(silence)
    assert db <= -50.0
    print(f"  [PASS] test_pcm_to_db_silence ({db:.1f} dB)")
    return True


def test_pcm_to_db_tone() -> bool:
    """440Hz tone -> 高 dB."""
    tone = generate_tone_pcm(440, 100)
    db = pcm_to_db(tone)
    assert db > -30.0
    print(f"  [PASS] test_pcm_to_db_tone ({db:.1f} dB)")
    return True


def test_generate_silence() -> bool:
    """生成静音."""
    s = generate_silence_pcm(1000)
    assert len(s) == 16000 * 2  # 1s * 16k * 2byte
    print(f"  [PASS] test_generate_silence (32000 bytes)")
    return True


def test_generate_tone() -> bool:
    """生成 tone."""
    t = generate_tone_pcm(440, 500)
    assert len(t) == 16000 * 2 // 2  # 500ms
    print(f"  [PASS] test_generate_tone (16000 bytes)")
    return True


# ============== VAD ==============

def test_vad_silence() -> bool:
    """静音 -> 'silence'."""
    cfg = AudioConfig(silence_threshold_db=-30.0, silence_duration_ms=500)
    vad = EnergyVAD(cfg)
    silence_frame = generate_silence_pcm(30)
    result = vad.feed(silence_frame)
    assert result == "silence"
    print("  [PASS] test_vad_silence")
    return True


def test_vad_speech() -> bool:
    """说话 -> 'speech' (超过 200ms)."""
    cfg = AudioConfig(silence_threshold_db=-30.0, silence_duration_ms=500)
    vad = EnergyVAD(cfg)
    speech_frame = generate_tone_pcm(440, 30)  # 强音
    # 喂 7 帧 (> 200ms)
    for _ in range(7):
        vad.feed(speech_frame)
    assert vad.state.is_speaking
    result = vad.feed(speech_frame)
    assert result in ("speech", "end")
    print("  [PASS] test_vad_speech (triggered)")
    return True


def test_vad_end() -> bool:
    """说话后静音 -> 'end'."""
    cfg = AudioConfig(silence_threshold_db=-30.0, silence_duration_ms=300)
    vad = EnergyVAD(cfg)
    speech_frame = generate_tone_pcm(440, 30)
    silence_frame = generate_silence_pcm(30)
    # 先说话
    for _ in range(10):
        vad.feed(speech_frame)
    assert vad.state.is_speaking
    # 然后静音
    for _ in range(15):  # 450ms 静音
        result = vad.feed(silence_frame)
        if result == "end":
            break
    assert result == "end"
    assert vad.state.finished
    print("  [PASS] test_vad_end (after 450ms silence)")
    return True


def test_vad_reset() -> bool:
    """VAD 重置."""
    cfg = AudioConfig()
    vad = EnergyVAD(cfg)
    vad.feed(generate_tone_pcm(440, 30))
    vad.reset()
    assert vad.state.is_speaking is False
    assert vad.state.finished is False
    print("  [PASS] test_vad_reset")
    return True


# ============== Wake Word ==============

def test_wake_word_detect_tone() -> bool:
    """强音 -> 唤醒."""
    ww = WakeWordDetector(threshold_db=-30.0, cooldown_ms=0)
    cfg = AudioConfig()
    frame = generate_tone_pcm(440, 30)
    triggered = ww.detect(frame, cfg)
    assert triggered
    print("  [PASS] test_wake_word_detect_tone")
    return True


def test_wake_word_silence_no_trigger() -> bool:
    """静音 -> 不唤醒."""
    ww = WakeWordDetector(threshold_db=-30.0, cooldown_ms=0)
    cfg = AudioConfig()
    frame = generate_silence_pcm(30)
    triggered = ww.detect(frame, cfg)
    assert not triggered
    print("  [PASS] test_wake_word_silence_no_trigger")
    return True


def test_wake_word_cooldown() -> bool:
    """唤醒后冷却期内不再触发."""
    ww = WakeWordDetector(threshold_db=-30.0, cooldown_ms=10000)
    cfg = AudioConfig()
    frame = generate_tone_pcm(440, 30)
    assert ww.detect(frame, cfg) is True
    # 立即再触发 -> 冷却
    assert ww.detect(frame, cfg) is False
    print("  [PASS] test_wake_word_cooldown (10s)")
    return True


# ============== Mock STT / TTS ==============

def test_mock_stt() -> bool:
    """Mock STT."""
    import asyncio
    stt = MockSTT(response="打开灯")
    r = asyncio.run(stt.transcribe(b"fake pcm"))
    assert r.text == "打开灯"
    assert r.confidence == 0.95
    print(f"  [PASS] test_mock_stt ({r.text})")
    return True


def test_mock_tts() -> bool:
    """Mock TTS."""
    import asyncio
    tts = MockTTS()
    r = asyncio.run(tts.synthesize("你好世界"))
    assert r.audio_bytes != b""
    assert r.format == "pcm"
    assert r.duration_ms > 0
    print(f"  [PASS] test_mock_tts ({r.duration_ms}ms, {len(r.audio_bytes)}b)")
    return True


# ============== Pipeline ==============

def test_pipeline_run_once() -> bool:
    """Pipeline 整段跑."""
    import asyncio
    p = AudioPipeline(stt=MockSTT("开电脑"), tts=MockTTS())
    pcm = generate_tone_pcm(440, 500)
    r = asyncio.run(p.run_once(pcm))
    assert r.wake_triggered is False
    assert r.user_text == "开电脑"
    assert "开电脑" in r.assistant_text
    assert r.audio_out != b""
    assert any(e.stage == "stt_start" for e in r.events)
    assert any(e.stage == "tts_done" for e in r.events)
    print(f"  [PASS] test_pipeline_run_once ({r.total_ms}ms, {len(r.events)} events)")
    return True


def test_pipeline_run_once_empty() -> bool:
    """Pipeline 空文本."""
    import asyncio
    p = AudioPipeline(stt=MockSTT(""), tts=MockTTS())
    pcm = generate_silence_pcm(100)
    r = asyncio.run(p.run_once(pcm))
    assert r.user_text == ""
    print("  [PASS] test_pipeline_run_once_empty")
    return True


def test_pipeline_event_observer() -> bool:
    """Pipeline event 观察者."""
    import asyncio
    events_received: list[str] = []
    p = AudioPipeline(
        stt=MockSTT("测试"),
        tts=MockTTS(),
        on_event=lambda e: events_received.append(e.stage),
    )
    pcm = generate_tone_pcm(440, 300)
    asyncio.run(p.run_once(pcm))
    assert "stt_start" in events_received
    assert "stt_done" in events_received
    assert "tts_start" in events_received
    assert "tts_done" in events_received
    assert "done" in events_received
    print(f"  [PASS] test_pipeline_event_observer ({len(events_received)} events)")
    return True


def test_pipeline_stream_with_wake() -> bool:
    """Pipeline 流式 (含 wake)."""
    import asyncio

    async def frame_source():
        # 前 10 帧静音 (等唤醒)
        for _ in range(10):
            yield generate_silence_pcm(30)
            await asyncio.sleep(0)
        # 唤醒后 10 帧说话
        for _ in range(10):
            yield generate_tone_pcm(440, 30)
            await asyncio.sleep(0)
        # 静音结束 (超过 800ms)
        for _ in range(30):
            yield generate_silence_pcm(30)
            await asyncio.sleep(0)

    p = AudioPipeline(
        stt=MockSTT("嗨"),
        tts=MockTTS(),
        wake=WakeWordDetector(threshold_db=-30.0),
    )
    r = asyncio.run(p.run_stream(frame_source()))
    assert r.wake_triggered is True
    assert r.user_text == "嗨"
    assert any(e.stage == "wake" for e in r.events)
    assert any(e.stage == "vad_start" for e in r.events)
    assert any(e.stage == "vad_end" for e in r.events)
    assert any(e.stage == "stt_done" for e in r.events)
    print(f"  [PASS] test_pipeline_stream_with_wake ({r.total_ms}ms)")
    return True


def test_pipeline_stream_skip_wake() -> bool:
    """Pipeline 流式 (跳过 wake)."""
    import asyncio

    async def frame_source():
        # 直接说话
        for _ in range(10):
            yield generate_tone_pcm(440, 30)
            await asyncio.sleep(0)
        # 静音结束
        for _ in range(30):
            yield generate_silence_pcm(30)
            await asyncio.sleep(0)

    p = AudioPipeline(stt=MockSTT("直接说"), tts=MockTTS())
    r = asyncio.run(p.run_stream(frame_source(), skip_wake=True))
    assert r.wake_triggered is True
    assert r.user_text == "直接说"
    print("  [PASS] test_pipeline_stream_skip_wake")
    return True


def test_pipeline_stream_empty_stt() -> bool:
    """Pipeline STT 空结果."""
    import asyncio

    async def frame_source():
        # 全静音
        for _ in range(5):
            yield generate_silence_pcm(30)
            await asyncio.sleep(0)

    p = AudioPipeline(stt=MockSTT(""), tts=MockTTS())
    r = asyncio.run(p.run_stream(frame_source(), skip_wake=True))
    assert r.user_text == ""
    assert "请再说一次" in r.assistant_text
    print("  [PASS] test_pipeline_stream_empty_stt")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Voice Wake + 端到端管道测试 (W6 D4)")
    print("=" * 60)
    tests = [
        test_pcm_to_db_silence,
        test_pcm_to_db_tone,
        test_generate_silence,
        test_generate_tone,
        test_vad_silence,
        test_vad_speech,
        test_vad_end,
        test_vad_reset,
        test_wake_word_detect_tone,
        test_wake_word_silence_no_trigger,
        test_wake_word_cooldown,
        test_mock_stt,
        test_mock_tts,
        test_pipeline_run_once,
        test_pipeline_run_once_empty,
        test_pipeline_event_observer,
        test_pipeline_stream_with_wake,
        test_pipeline_stream_skip_wake,
        test_pipeline_stream_empty_stt,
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
        print("[OK] All Voice Wake tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
