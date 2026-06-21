"""AudioOperator - 语音/音频操作员.

特性:
    - TTS (Text-to-Speech) - 调用 matrix MCP 工具
    - 录音 (sounddevice / pyaudio)
    - 转写 (ASR) - 调用 matrix MCP 工具
    - 音频信息 (时长/采样率)
    - 音频文件格式转换 (ffmpeg)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


class AudioOperator(BaseOperator):
    """音频操作员.

    能力:
        - TTS: text_to_speech
        - 录音: record
        - 转写: transcribe
        - 信息: info
        - 转换: convert (ffmpeg)
    """

    name = "audio"
    description = "语音/音频 (TTS/录音/转写/转换)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._has_ffmpeg = shutil.which("ffmpeg") is not None
        self._matrix_available: Optional[bool] = None

    def _check_matrix(self) -> bool:
        """检查 matrix MCP 是否可用 (TTS/ASR 走 MCP)."""
        if self._matrix_available is not None:
            return self._matrix_available
        # 不实际 call, 假设可用 (TTS/ASR 走外部 MCP 工具)
        # 真实部署时可通过 mavis mcp tools matrix 验证
        self._matrix_available = True
        return True

    # ==========================================================
    # 信息
    # ==========================================================

    def info(self, audio_path: str | Path) -> OperatorResult:
        """获取音频信息 (时长/采样率/声道)."""
        if not Path(audio_path).exists():
            raise OperatorError(
                f"Audio file not found: {audio_path}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        if not self._has_ffmpeg:
            return OperatorResult(
                success=True,
                data={
                    "path": str(audio_path),
                    "size": Path(audio_path).stat().st_size,
                    "note": "ffmpeg not installed, only file size available",
                },
                operator=self.name,
            )
        # 用 ffprobe
        try:
            cp = subprocess.run(
                ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", str(audio_path)],
                capture_output=True, text=True, timeout=10,
            )
            data = json.loads(cp.stdout)
            streams = data.get("streams", [])
            info: dict[str, Any] = {
                "path": str(audio_path),
                "size": Path(audio_path).stat().st_size,
                "format": Path(audio_path).suffix,
            }
            for s in streams:
                if s.get("codec_type") == "audio":
                    info["codec"] = s.get("codec_name")
                    info["sample_rate"] = int(s.get("sample_rate", 0))
                    info["channels"] = s.get("channels")
                    info["duration_sec"] = float(s.get("duration", 0))
                    break
            return OperatorResult(success=True, data=info, operator=self.name)
        except Exception as e:
            raise OperatorError(
                f"ffprobe failed: {e}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    # ==========================================================
    # TTS
    # ==========================================================

    def text_to_speech(
        self,
        text: str,
        output_path: str | Path,
        voice: str = "default",
        speed: float = 1.0,
    ) -> OperatorResult:
        """TTS (Text-to-Speech) - 走 matrix MCP 工具.

        Args:
            text: 要合成的文本
            output_path: 输出文件路径 (.mp3 / .wav)
            voice: 声音 ID (default / 具体 voice_id)
            speed: 语速倍数 (0.5-2.0)
        """
        if not text or not text.strip():
            raise OperatorError("text cannot be empty", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if not self._check_matrix():
            raise OperatorError(
                "matrix MCP not available. TTS requires matrix MCP server",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )
        # 这里应该调用 matrix_synthesize_speech / matrix_batch_text_to_audio
        # 但 TTS 涉及外部服务调用, 实现留给上层 workflow
        # 返回调用指令, 由调用方执行 matrix CLI
        return OperatorResult(
            success=True,
            data={
                "method": "matrix_mcp",
                "tool": "matrix_synthesize_speech",
                "args": {
                    "text": text,
                    "output": str(output_path),
                    "voice": voice,
                    "speed": speed,
                },
                "command": (
                    f"mavis mcp call matrix matrix_synthesize_speech "
                    f"'{{\"text\": {json.dumps(text)}, "
                    f"\"output\": {json.dumps(str(output_path))}, "
                    f"\"voice\": {json.dumps(voice)}, "
                    f"\"speed\": {speed}}}'"
                ),
                "note": "execute the command above to actually generate audio",
            },
            operator=self.name,
        )

    def get_voice_list(self) -> OperatorResult:
        """获取可用声音列表."""
        if not self._check_matrix():
            raise OperatorError("matrix MCP not available", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)
        return OperatorResult(
            success=True,
            data={
                "method": "matrix_mcp",
                "tool": "matrix_get_voice_list",
                "command": "mavis mcp call matrix matrix_get_voice_list '{}'",
            },
            operator=self.name,
        )

    # ==========================================================
    # 转写
    # ==========================================================

    def transcribe(
        self,
        audio_path: str | Path,
        language: str = "zh",
    ) -> OperatorResult:
        """ASR (自动语音识别) - 走 matrix MCP 工具.

        Args:
            audio_path: 音频文件路径
            language: 语言代码 (zh / en)
        """
        if not Path(audio_path).exists():
            raise OperatorError(
                f"Audio file not found: {audio_path}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        if not self._check_matrix():
            raise OperatorError("matrix MCP not available", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)
        return OperatorResult(
            success=True,
            data={
                "method": "matrix_mcp",
                "tool": "matrix_transcribe_audio",
                "args": {"audio": str(audio_path), "language": language},
                "command": (
                    f"mavis mcp call matrix matrix_transcribe_audio "
                    f"'{{\"file\": {json.dumps(str(audio_path))}, "
                    f"\"language\": {json.dumps(language)}}}'"
                ),
                "note": "execute the command above to actually transcribe",
            },
            operator=self.name,
        )

    # ==========================================================
    # 录音 (基础版, 需要 sounddevice)
    # ==========================================================

    def record(
        self,
        output_path: str | Path,
        duration_sec: float = 5.0,
        sample_rate: int = 16000,
        channels: int = 1,
    ) -> OperatorResult:
        """录音 (从麦克风)."""
        if duration_sec <= 0:
            raise OperatorError("duration_sec must be > 0", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        try:
            import sounddevice as sd  # type: ignore
            import soundfile as sf  # type: ignore
        except ImportError as e:
            raise OperatorError(
                "sounddevice / soundfile not installed. Run: pip install sounddevice soundfile",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                cause=e,
            )
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            data = sd.rec(
                int(duration_sec * sample_rate),
                samplerate=sample_rate,
                channels=channels,
                dtype="int16",
            )
            sd.wait()
            sf.write(str(output), data, sample_rate)
            return OperatorResult(
                success=True,
                data={
                    "path": str(output),
                    "duration_sec": duration_sec,
                    "sample_rate": sample_rate,
                    "channels": channels,
                    "size": output.stat().st_size,
                },
                operator=self.name,
            )
        except Exception as e:
            raise OperatorError(
                f"Recording failed: {e}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    # ==========================================================
    # 转换
    # ==========================================================

    def convert(
        self,
        input_path: str | Path,
        output_path: str | Path,
        format: Optional[str] = None,
        sample_rate: Optional[int] = None,
    ) -> OperatorResult:
        """音频格式转换 (ffmpeg)."""
        if not self._has_ffmpeg:
            raise OperatorError(
                "ffmpeg not installed. Install from https://ffmpeg.org",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )
        cmd = ["ffmpeg", "-y", "-i", str(input_path)]
        if sample_rate:
            cmd.extend(["-ar", str(sample_rate)])
        if format:
            cmd.extend(["-f", format])
        cmd.append(str(output_path))
        try:
            cp = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if cp.returncode != 0:
                raise OperatorError(
                    f"ffmpeg failed: {cp.stderr[-500:]}",
                    code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                )
            return OperatorResult(
                success=True,
                data={
                    "input": str(input_path),
                    "output": str(output_path),
                    "size": Path(output_path).stat().st_size,
                },
                operator=self.name,
            )
        except subprocess.TimeoutExpired as e:
            raise OperatorError(
                "ffmpeg convert timeout",
                code=ErrorCode.OPERATOR_TIMEOUT,
                cause=e,
            )

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: 错误."""
        raise OperatorError(
            "AudioOperator.execute() requires explicit action",
            code=ErrorCode.OPERATOR_UNSAFE_ACTION,
        )


__all__ = ["AudioOperator"]
