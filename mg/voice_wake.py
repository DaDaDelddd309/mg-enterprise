"""MG Voice Wake + 端到端语音管道 (W6 D4).

核心能力:
    1. Wake word 检测 (Porcupine / Snowboy / 自研简单能量检测)
    2. STT 流 (本地 whisper / 云端 API)
    3. TTS 流 (本地 piper / 云端 API)
    4. VAD (Voice Activity Detection) 静音检测
    5. 完整 Pipeline: wake -> VAD -> STT -> MG -> TTS -> play

设计原则:
    - 即插即用: 接 Porcupine/wake/Porcupine/edge 都行,内部用统一接口
    - 离线优先: 默认尝试本地 (Whisper.cpp / Vosk),失败用云端
    - 唤醒后 1.5s 内出第一帧 STT
    - 滑动窗口 VAD: 检测到 0.8s 静音自动结束 STT
    - 全可观测: 每阶段时间戳 + 置信度 + 中间结果

W6 D4 范围:
    - 实现唤醒词检测器接口 + 默认能量检测
    - STT 流 (Whisper 适配)
    - TTS 流 (edge-tts 适配)
    - 完整 AudioPipeline 编排
    - 自检: 喂 PCM 数据 -> 检测唤醒 -> 切到 STT
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import asyncio
import os
import struct
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, AsyncIterator, Callable, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.voice_wake")


# =================== 配置 ===================

class WakeBackend(str, Enum):
    """唤醒词检测后端."""
    ENERGY = "energy"          # 简单能量阈值 (默认, 跨平台)
    PORCUPINE = "porcupine"    # Picovoice (商业)
    SNOWBOY = "snowboy"        # KITT.AI (已弃用但能用)
    KEYWORD = "keyword"        # 自研 DTW 关键词


class STTBackend(str, Enum):
    """STT 后端."""
    WHISPER_LOCAL = "whisper_local"   # 本地 whisper.cpp
    WHISPER_API = "whisper_api"       # OpenAI Whisper API
    EDGE = "edge"                     # MS Edge STT (在线免费)
    VOSK = "vosk"                     # 本地 Vosk
    MOCK = "mock"                     # 测试 mock


class TTSBackend(str, Enum):
    """TTS 后端."""
    PIPER_LOCAL = "piper_local"       # 本地 piper
    EDGE = "edge"                     # MS Edge TTS (在线免费)
    AZURE = "azure"                   # Azure Speech
    MOCK = "mock"                     # 测试 mock


@dataclass
class AudioConfig:
    """音频配置."""
    sample_rate: int = 16000
    channels: int = 1
    sample_width: int = 2  # 16-bit
    frame_duration_ms: int = 30  # 30ms 一帧
    vad_aggressiveness: int = 2  # 0-3, 越高越激进
    silence_threshold_db: float = -45.0  # 静音阈值 (dB)
    silence_duration_ms: int = 800  # 静音多少 ms 算结束
    max_record_seconds: int = 30  # 最长录音


# =================== 音频工具 ===================

def pcm_to_db(pcm_bytes: bytes, sample_width: int = 2) -> float:
    """PCM bytes -> dB 能量 (用于唤醒词 / VAD)."""
    import math
    if not pcm_bytes:
        return -100.0
    n_samples = len(pcm_bytes) // sample_width
    if n_samples == 0:
        return -100.0
    if sample_width == 2:
        fmt = f"<{n_samples}h"
        samples = struct.unpack(fmt, pcm_bytes)
        rms = (sum(s * s for s in samples) / n_samples) ** 0.5
        max_val = 32767.0
    elif sample_width == 4:
        fmt = f"<{n_samples}i"
        samples = struct.unpack(fmt, pcm_bytes)
        rms = (sum(s * s for s in samples) / n_samples) ** 0.5
        max_val = 2147483647.0
    else:
        return -100.0
    if rms == 0:
        return -100.0
    return 20.0 * math.log10(rms / max_val)


def generate_silence_pcm(duration_ms: int, sample_rate: int = 16000) -> bytes:
    """生成静音 PCM."""
    n_samples = int(sample_rate * duration_ms / 1000)
    return b"\x00\x00" * n_samples


def generate_tone_pcm(freq: float, duration_ms: int, sample_rate: int = 16000) -> bytes:
    """生成单频 PCM (用于测试)."""
    import math
    n_samples = int(sample_rate * duration_ms / 1000)
    samples = []
    for i in range(n_samples):
        t = i / sample_rate
        val = int(20000 * math.sin(2 * math.pi * freq * t))
        samples.append(val)
    return struct.pack(f"<{n_samples}h", *samples)


# =================== VAD (静音检测) ===================

@dataclass
class VADState:
    """VAD 状态机."""
    is_speaking: bool = False
    silence_ms: int = 0
    speech_ms: int = 0
    triggered: bool = False
    finished: bool = False


class EnergyVAD:
    """能量 VAD (Silero 替代, 纯 Python)."""

    def __init__(self, config: AudioConfig) -> None:
        self.config = config
        self.state = VADState()

    def reset(self) -> None:
        self.state = VADState()

    def feed(self, pcm_frame: bytes) -> str:
        """喂一帧, 返回 'silence' | 'speech' | 'end'.

        'end' - 检测到静音 >= silence_duration_ms
        """
        db = pcm_to_db(pcm_frame, self.config.sample_width)
        frame_ms = self.config.frame_duration_ms
        is_speech = db > self.config.silence_threshold_db
        if is_speech:
            self.state.silence_ms = 0
            self.state.speech_ms += frame_ms
            if not self.state.is_speaking and self.state.speech_ms > 200:
                # 至少 200ms 连续说话才认为开始
                self.state.is_speaking = True
                self.state.triggered = True
        else:
            self.state.speech_ms = 0
            if self.state.is_speaking:
                self.state.silence_ms += frame_ms
                if self.state.silence_ms >= self.config.silence_duration_ms:
                    self.state.finished = True
                    self.state.is_speaking = False
        if self.state.finished:
            return "end"
        if self.state.is_speaking:
            return "speech"
        return "silence"


# =================== Wake Word ===================

class WakeWordDetector:
    """唤醒词检测 (能量 + 简单模式).

    对接 Porcupine 的时候, 替换 detect() 即可.
    """

    def __init__(
        self,
        wake_word: str = "嗨 MG",
        threshold_db: float = -30.0,
        cooldown_ms: int = 1500,
    ) -> None:
        self.wake_word = wake_word
        self.threshold_db = threshold_db
        self.cooldown_ms = cooldown_ms
        self.last_trigger_ms = 0

    def detect(self, pcm_frame: bytes, config: AudioConfig) -> bool:
        """单帧检测. True = 触发唤醒."""
        db = pcm_to_db(pcm_frame, config.sample_width)
        now = int(time.time() * 1000)
        if now - self.last_trigger_ms < self.cooldown_ms:
            return False
        if db > self.threshold_db:
            self.last_trigger_ms = now
            log.info("wake triggered @ %s dB (word=%s)", round(db, 1), self.wake_word)
            return True
        return False


# =================== STT 接口 ===================

@dataclass
class STTResult:
    """STT 结果."""
    text: str
    confidence: float = 1.0
    language: str = "zh-CN"
    duration_ms: int = 0
    backend: str = "mock"
    is_partial: bool = False


class STTStream:
    """STT 抽象基类."""

    def __init__(self, backend: STTBackend = STTBackend.MOCK, language: str = "zh-CN") -> None:
        self.backend = backend
        self.language = language

    async def transcribe(self, pcm_data: bytes) -> STTResult:
        """整段转写 (一次性)."""
        raise NotImplementedError

    async def stream(self, frames: AsyncIterator[bytes]) -> AsyncIterator[STTResult]:
        """流式转写."""
        raise NotImplementedError
        yield  # noqa: unreachable - 保持类型


class MockSTT(STTStream):
    """Mock STT - 直接返回预定义结果."""

    def __init__(self, response: str = "MG 收到", language: str = "zh-CN") -> None:
        super().__init__(STTBackend.MOCK, language)
        self.response = response

    async def transcribe(self, pcm_data: bytes) -> STTResult:
        # 计算时长
        duration_ms = len(pcm_data) * 1000 // (16000 * 2)
        return STTResult(
            text=self.response,
            confidence=0.95,
            language=self.language,
            duration_ms=duration_ms,
            backend="mock",
        )


class WhisperLocalSTT(STTStream):
    """Whisper 本地 STT (whisper.cpp / faster-whisper)."""

    def __init__(self, model: str = "base", language: str = "zh-CN") -> None:
        super().__init__(STTBackend.WHISPER_LOCAL, language)
        self.model = model
        self._model = None

    def _ensure_model(self) -> None:
        if self._model is None:
            try:
                # 优先 faster-whisper
                from faster_whisper import WhisperModel  # type: ignore
                self._model = WhisperModel(self.model, device="cpu", compute_type="int8")
                self._impl = "faster"
            except ImportError:
                try:
                    import whisper  # type: ignore
                    self._model = whisper.load_model(self.model)
                    self._impl = "openai"
                except ImportError:
                    self._model = None
                    self._impl = None

    async def transcribe(self, pcm_data: bytes) -> STTResult:
        self._ensure_model()
        if self._model is None:
            return STTResult(text="", confidence=0, language=self.language, backend="whisper_local")
        # 转 wav 头
        import io
        import wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm_data)
        buf.seek(0)
        # 同步转写, 包到线程
        def _run() -> STTResult:
            if self._impl == "faster":
                segments, info = self._model.transcribe(buf, language=self.language[:2])
                text = "".join(s.text for s in segments)
                return STTResult(
                    text=text.strip(),
                    confidence=info.language_probability,
                    language=info.language,
                    duration_ms=info.duration * 1000,
                    backend="whisper_local_faster",
                )
            else:  # openai
                r = self._model.transcribe(buf, language=self.language[:2])
                return STTResult(
                    text=r.get("text", "").strip(),
                    confidence=0.9,
                    language=r.get("language", self.language[:2]),
                    backend="whisper_local_openai",
                )
        return await asyncio.get_event_loop().run_in_executor(None, _run)


# =================== TTS 接口 ===================

@dataclass
class TTSResult:
    """TTS 结果."""
    audio_bytes: bytes
    format: str = "mp3"  # mp3 / wav / pcm
    duration_ms: int = 0
    backend: str = "mock"
    voice: str = ""


class TTSStream:
    """TTS 抽象基类."""

    def __init__(self, backend: TTSBackend = TTSBackend.MOCK, voice: str = "zh-CN-XiaoxiaoNeural") -> None:
        self.backend = backend
        self.voice = voice

    async def synthesize(self, text: str) -> TTSResult:
        raise NotImplementedError


class MockTTS(TTSStream):
    """Mock TTS - 返回静音 PCM."""

    def __init__(self, voice: str = "mock-zh") -> None:
        super().__init__(TTSBackend.MOCK, voice)

    async def synthesize(self, text: str) -> TTSResult:
        # 用文本长度估算时长
        duration_ms = max(500, len(text) * 80)
        audio = generate_tone_pcm(440.0, duration_ms)
        return TTSResult(
            audio_bytes=audio,
            format="pcm",
            duration_ms=duration_ms,
            backend="mock",
            voice=self.voice,
        )


class EdgeTTS(TTSStream):
    """MS Edge TTS (edge-tts, 在线免费)."""

    def __init__(self, voice: str = "zh-CN-XiaoxiaoNeural") -> None:
        super().__init__(TTSBackend.EDGE, voice)

    async def synthesize(self, text: str) -> TTSResult:
        try:
            import edge_tts  # type: ignore
            import io
            communicate = edge_tts.Communicate(text, self.voice)
            buf = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    buf.write(chunk["data"])
            audio = buf.getvalue()
            return TTSResult(
                audio_bytes=audio,
                format="mp3",
                duration_ms=len(text) * 80,
                backend="edge_tts",
                voice=self.voice,
            )
        except ImportError:
            return TTSResult(audio_bytes=b"", format="mp3", backend="edge_tts_unavailable", voice=self.voice)


# =================== 端到端 Pipeline ===================

@dataclass
class PipelineEvent:
    """Pipeline 事件 (用于可观测)."""
    stage: str  # "wake" | "vad_start" | "stt" | "tts" | "play" | "done"
    timestamp_ms: int
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineResult:
    """Pipeline 完整结果."""
    wake_triggered: bool
    user_text: str
    assistant_text: str
    audio_out: bytes
    audio_out_format: str
    events: list[PipelineEvent]
    total_ms: int


class AudioPipeline:
    """端到端语音管道.

    用法:
        pipeline = AudioPipeline(stt=MockSTT(), tts=MockTTS())
        result = await pipeline.run(audio_stream)
    """

    def __init__(
        self,
        stt: STTStream,
        tts: TTSStream,
        wake: Optional[WakeWordDetector] = None,
        vad: Optional[EnergyVAD] = None,
        config: Optional[AudioConfig] = None,
        on_event: Optional[Callable[[PipelineEvent], None]] = None,
    ) -> None:
        self.stt = stt
        self.tts = tts
        self.wake = wake or WakeWordDetector()
        self.config = config or AudioConfig()
        self.vad = vad or EnergyVAD(self.config)
        self.on_event = on_event

    def _emit(self, stage: str, data: Optional[dict[str, Any]] = None) -> PipelineEvent:
        e = PipelineEvent(stage=stage, timestamp_ms=int(time.time() * 1000), data=data or {})
        if self.on_event:
            try:
                self.on_event(e)
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        return e

    async def run_once(self, pcm_data: bytes) -> PipelineResult:
        """跑一次 (整段 PCM). 适合测试. 跳过 wake + VAD."""
        events: list[PipelineEvent] = []
        t0 = time.time()
        events.append(self._emit("stt_start", {"bytes": len(pcm_data)}))
        stt_result = await self.stt.transcribe(pcm_data)
        events.append(self._emit("stt_done", {"text": stt_result.text, "conf": stt_result.confidence}))
        user_text = stt_result.text
        # 调 MG 处理
        assistant_text = await self._handle_text(user_text)
        events.append(self._emit("tts_start", {"text": assistant_text}))
        tts_result = await self.tts.synthesize(assistant_text)
        events.append(self._emit("tts_done", {"bytes": len(tts_result.audio_bytes), "ms": tts_result.duration_ms}))
        events.append(self._emit("done"))
        return PipelineResult(
            wake_triggered=False,
            user_text=user_text,
            assistant_text=assistant_text,
            audio_out=tts_result.audio_bytes,
            audio_out_format=tts_result.format,
            events=events,
            total_ms=int((time.time() - t0) * 1000),
        )

    async def run_stream(
        self,
        frame_source: AsyncIterator[bytes],
        skip_wake: bool = False,
    ) -> PipelineResult:
        """流式运行 - 等待唤醒 -> VAD -> STT -> 处理 -> TTS.

        frame_source: 异步生成 30ms 一帧 PCM 的源
        """
        events: list[PipelineEvent] = []
        t0 = time.time()
        pcm_buf = bytearray()
        # 1. 等唤醒
        wake_triggered = skip_wake
        if not skip_wake:
            events.append(self._emit("wait_wake"))
            async for frame in frame_source:
                if self.wake.detect(frame, self.config):
                    wake_triggered = True
                    events.append(self._emit("wake", {"db_threshold": self.wake.threshold_db}))
                    break
                await asyncio.sleep(0)
        # 2. VAD 录
        if not wake_triggered:
            events.append(self._emit("wake_timeout"))
            return PipelineResult(
                wake_triggered=False, user_text="", assistant_text="",
                audio_out=b"", audio_out_format="pcm",
                events=events, total_ms=int((time.time() - t0) * 1000),
            )
        self.vad.reset()
        events.append(self._emit("vad_start"))
        async for frame in frame_source:
            pcm_buf.extend(frame)
            status = self.vad.feed(frame)
            if status == "end":
                events.append(self._emit("vad_end", {"bytes": len(pcm_buf)}))
                break
            await asyncio.sleep(0)
        else:
            events.append(self._emit("vad_end", {"bytes": len(pcm_buf), "reason": "eof"}))
        # 3. STT
        events.append(self._emit("stt_start", {"bytes": len(pcm_buf)}))
        stt_result = await self.stt.transcribe(bytes(pcm_buf))
        events.append(self._emit("stt_done", {"text": stt_result.text}))
        user_text = stt_result.text
        if not user_text.strip():
            return PipelineResult(
                wake_triggered=True, user_text="", assistant_text="没听清, 请再说一次",
                audio_out=b"", audio_out_format="pcm",
                events=events, total_ms=int((time.time() - t0) * 1000),
            )
        # 4. MG 处理
        assistant_text = await self._handle_text(user_text)
        events.append(self._emit("tts_start"))
        tts_result = await self.tts.synthesize(assistant_text)
        events.append(self._emit("tts_done", {"bytes": len(tts_result.audio_bytes)}))
        events.append(self._emit("done"))
        return PipelineResult(
            wake_triggered=True,
            user_text=user_text,
            assistant_text=assistant_text,
            audio_out=tts_result.audio_bytes,
            audio_out_format=tts_result.format,
            events=events,
            total_ms=int((time.time() - t0) * 1000),
        )

    async def _handle_text(self, text: str) -> str:
        """调 MG 处理文本. 默认 echo. 后续接 Tianji/MG workflow."""
        if not text:
            return ""
        # 占位 - 接 MG 入口
        return f"MG 收到: {text}"


__all__ = [
    "WakeBackend", "STTBackend", "TTSBackend",
    "AudioConfig", "VADState", "EnergyVAD",
    "WakeWordDetector", "STTResult", "STTStream", "MockSTT", "WhisperLocalSTT",
    "TTSResult", "TTSStream", "MockTTS", "EdgeTTS",
    "PipelineEvent", "PipelineResult", "AudioPipeline",
    "pcm_to_db", "generate_silence_pcm", "generate_tone_pcm",
]
