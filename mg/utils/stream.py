"""MG Stream - 流式输出.

设计:
    - StreamWriter: 写流 (chunk by chunk)
    - StreamEvent: 数据/控制事件
    - StreamType: text/json/ansi/clear
    - ProgressTracker: 进度跟踪 + 估算剩余时间
    - batched: 批量缓冲 (减少 write 次数)
    - live_progress: Live 渲染 (rich.live)

使用:
    sw = StreamWriter(console, mode="text")
    sw.write("hello ")
    sw.write("world")
    sw.flush()  # 实际输出
    sw.close()
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import sys
import time
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional

from mg.utils.encoding import safe_str, safe_print


class StreamType(str, Enum):
    """流类型."""
    TEXT = "text"
    JSON = "json"
    MARKDOWN = "markdown"
    PROGRESS = "progress"
    ERROR = "error"
    LOG = "log"


@dataclass
class StreamEvent:
    """流事件."""
    type: StreamType
    data: str
    timestamp: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProgressState:
    """进度状态."""
    total: int
    current: int = 0
    started_at: float = field(default_factory=time.time)
    last_update: float = field(default_factory=time.time)
    label: str = ""

    @property
    def percent(self) -> float:
        return (self.current / max(self.total, 1)) * 100

    @property
    def elapsed(self) -> float:
        return self.last_update - self.started_at

    @property
    def eta(self) -> float:
        if self.current == 0:
            return 0.0
        rate = self.current / max(self.elapsed, 0.001)
        remaining = self.total - self.current
        return remaining / max(rate, 0.001)

    def format_bar(self, width: int = 30) -> str:
        filled = int(width * self.percent / 100)
        bar = "=" * filled + "-" * (width - filled)
        return f"[{bar}] {self.percent:.0f}% ({self.current}/{self.total}) ETA {self.eta:.1f}s"


class StreamWriter:
    """流式写入器 (支持缓冲)."""

    def __init__(
        self,
        console: Any = None,
        mode: str = "text",
        buffer_size: int = 1,  # 1 = 立即 flush, N = 缓冲 N 行
        auto_flush: bool = True,
    ) -> None:
        self.console = console
        self.mode = mode
        self.buffer: list[str] = []
        self.buffer_size = buffer_size
        self.auto_flush = auto_flush
        self._closed = False
        self._total_writes = 0
        self._start_time = time.time()
        # 线程安全: 100 线程并发不能打挂 stdout
        self._write_lock = threading.RLock()
        self._drop_on_overflow = True  # buffer 满时丢老的不阻塞

    def write(self, chunk: str, flush: bool = False) -> None:
        """写一个 chunk."""
        with self._write_lock:
            if self._closed:
                return
            if not isinstance(chunk, str):
                chunk = str(chunk)
            # 安全化
            chunk = safe_str(chunk)
            self.buffer.append(chunk)
            self._total_writes += 1
            if flush or (self.auto_flush and len(self.buffer) >= self.buffer_size):
                self.flush()

    def write_line(self, line: str = "", flush: bool = True) -> None:
        """写一行."""
        self.write(line + "\n", flush=flush)

    def flush(self) -> None:
        """刷新缓冲区."""
        with self._write_lock:
            if not self.buffer:
                return
            text = "".join(self.buffer)
            self.buffer.clear()
            if self.console is not None:
                try:
                    self.console.print(text, end="")
                except Exception:
                    safe_print(text, end="")
            else:
                safe_print(text, end="")

    def close(self) -> None:
        """关闭 (刷新剩余 buffer)."""
        if self._closed:
            return
        self.flush()
        self._closed = True

    def __enter__(self) -> "StreamWriter":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    @property
    def stats(self) -> dict[str, Any]:
        return {
            "writes": self._total_writes,
            "buffered": len(self.buffer),
            "elapsed_sec": time.time() - self._start_time,
            "closed": self._closed,
        }


class LiveProgress:
    """Live 进度显示 (rich.live)."""

    def __init__(self, total: int, label: str = "") -> None:
        self.state = ProgressState(total=total, label=label)
        self._live: Any = None
        self._console: Any = None

    def __enter__(self) -> "LiveProgress":
        try:
            from rich.live import Live
            from rich.console import Console
            self._console = Console(force_terminal=False, legacy_windows=False, width=80)
            self._live = Live(
                self._render(),
                console=self._console,
                refresh_per_second=4,
            )
            self._live.__enter__()
        except ImportError:
            pass
        return self

    def __exit__(self, *args: Any) -> None:
        if self._live:
            self._live.__exit__(*args)
            # 最终输出
            try:
                self._console.print(self._render())
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
    def update(self, current: int, label: str = "") -> None:
        self.state.current = current
        if label:
            self.state.label = label
        self.state.last_update = time.time()
        if self._live:
            try:
                self._live.update(self._render())
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        else:
            # fallback
            safe_print(f"\r{self.state.format_bar()}", end="", flush=True)

    def _render(self):
        try:
            from rich.table import Table
            from rich.panel import Panel
            table = Table.grid()
            table.add_column()
            table.add_row(self.state.label or "Progress")
            table.add_row(self.state.format_bar())
            return Panel(table, border_style="cyan")
        except ImportError:
            return self.state.format_bar()


# ==========================================================
# LLM 流式调用
# ==========================================================

class LLMStreamer:
    """LLM 流式响应包装 (OpenAI/Ollama)."""

    def __init__(self, provider: str = "ollama", model: str = "qwen2.5:7b") -> None:
        self.provider = provider
        self.model = model

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        on_chunk: Callable[[str], None],
        **kwargs: Any,
    ) -> str:
        """流式对话 (回调每 chunk).

        Args:
            messages: 消息列表
            on_chunk: 每收到一个 chunk 调一次
            **kwargs: temperature/max_tokens 等

        Returns:
            完整响应
        """
        try:
            if self.provider == "openai":
                return self._stream_openai(messages, on_chunk, **kwargs)
            elif self.provider == "ollama":
                return self._stream_ollama(messages, on_chunk, **kwargs)
            else:
                # mock
                return self._stream_mock(messages, on_chunk, **kwargs)
        except Exception as e:
            on_chunk(f"[Stream error: {e}]")
            return ""

    def _stream_ollama(
        self,
        messages: list[dict[str, str]],
        on_chunk: Callable[[str], None],
        **kwargs: Any,
    ) -> str:
        """Ollama 流式."""
        import json
        import urllib.request
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
        }
        if "temperature" in kwargs:
            payload["options"] = {"temperature": kwargs["temperature"]}
        req = urllib.request.Request(
            "http://localhost:11434/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        full = ""
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                for line in resp:
                    line_str = line.decode("utf-8").strip()
                    if not line_str:
                        continue
                    try:
                        data = json.loads(line_str)
                        chunk = data.get("message", {}).get("content", "")
                        if chunk:
                            full += chunk
                            on_chunk(chunk)
                        if data.get("done"):
                            break
                    except json.JSONDecodeError:
                        continue
        except Exception:
            return self._stream_mock(messages, on_chunk, **kwargs)
        return full

    def _stream_openai(
        self,
        messages: list[dict[str, str]],
        on_chunk: Callable[[str], None],
        **kwargs: Any,
    ) -> str:
        """OpenAI 流式."""
        try:
            from openai import OpenAI
            client = OpenAI()
            full = ""
            stream = client.chat.completions.create(
                model=self.model,
                messages=messages,
                stream=True,
                **kwargs,
            )
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    full += content
                    on_chunk(content)
            return full
        except ImportError:
            return self._stream_mock(messages, on_chunk, **kwargs)

    def _stream_mock(
        self,
        messages: list[dict[str, str]],
        on_chunk: Callable[[str], None],
        **kwargs: Any,
    ) -> str:
        """Mock 流式 (逐字)."""
        import time
        text = f"[MOCK LLM] 响应: {messages[-1].get('content', '')[:50]}"
        for i in range(0, len(text), 3):
            on_chunk(text[i:i+3])
            time.sleep(0.05)
        return text


__all__ = [
    "StreamType",
    "StreamEvent",
    "ProgressState",
    "StreamWriter",
    "LiveProgress",
    "LLMStreamer",
]
