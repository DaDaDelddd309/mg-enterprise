"""MG utils module - 工具 (logger / encoding / stream / context / helpers)."""

# noqa: A-G01 (god module by design)


from mg.utils.logger import (
    clear_task_context, get_logger, log_debug, log_error, log_info,
    log_warning, set_task_context, setup_logging,
)
from mg.utils.encoding import (
    safe_char, safe_str, safe_repr, safe_print,
    MGConsole, default_console, set_console_utf8,
)
from mg.utils.stream import (
    LLMStreamer, LiveProgress, ProgressState, StreamEvent,
    StreamType, StreamWriter,
)
from mg.utils.performance import (
    TTLCache, lazy_property, batched, parallel_map,
    ProfileRecord, Profiler, profile_timer, profile_block, get_profiler,
    Pipeline, Coalescer, memoize_ttl,
)

__all__ = [
    # logger
    "clear_task_context", "get_logger", "log_debug", "log_error", "log_info",
    "log_warning", "set_task_context", "setup_logging",
    # encoding
    "safe_char", "safe_str", "safe_repr", "safe_print",
    "MGConsole", "default_console", "set_console_utf8",
    # stream
    "LLMStreamer", "LiveProgress", "ProgressState", "StreamEvent",
    "StreamType", "StreamWriter",
    # performance
    "TTLCache", "lazy_property", "batched", "parallel_map",
    "ProfileRecord", "Profiler", "profile_timer", "profile_block", "get_profiler",
    "Pipeline", "Coalescer", "memoize_ttl",
]
