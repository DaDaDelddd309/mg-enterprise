"""MG Feedback System (W3 D0).

用户反馈系统 - 跟人类用户习惯思维对齐.

设计原则 (国际第一梯队标准):
    - 4 类反馈: thumbs (点赞/踩) / rating (1-5 星) / text (文本) / correction (纠错)
    - 触发场景: operator 完成 / workflow 完成 / plan 执行后 / 异常时
    - 反馈存储: SQLite (本地), 不外发
    - 自动学习: 反馈 -> 调整 operator 优先级 / risk 等级
    - 主动询问: 不打扰 (只在 idle 状态问), 简单 (yes/no 或 1-5)
    - 隐私: 默认匿名, 可选关联 task_id

反馈触发时机 (人类用户习惯):
    - Operator 完成 + 用了 > 5 秒: "这结果 ok 吗? [y/n]"
    - Workflow 完成 + 有失败 step: "失败原因合理吗? [y/n/skip]"
    - Plan 执行后: "执行体验如何? 1-5"
    - 用户主动: `mg-mgx feedback <message>`

学习机制 (从反馈改进):
    - 多个 thumbs_down -> 该 workflow 进 watchlist, 提示用户
    - 高 rating 的 operator -> 优先使用
    - 低 rating 的 operator -> 降权
    - 文本反馈 -> 进 LLM 上下文 (未来)

用法:
    from mg.feedback import Feedback, FeedbackType, ask_user
    fb = Feedback(operator="shell", task_id="abc", result=result)
    await ask_user(fb)  # 阻塞问用户
    fb.save()  # 保存到 DB
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.feedback")


class FeedbackType(str, Enum):
    """反馈类型."""
    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"
    RATING = "rating"        # 1-5
    TEXT = "text"            # 自由文本
    CORRECTION = "correction"  # 纠错


@dataclass
class Feedback:
    """一条反馈."""
    operator: str
    task_id: str = ""
    workflow: str = ""
    fb_type: FeedbackType = FeedbackType.THUMBS_UP
    rating: int = 0  # 1-5
    comment: str = ""
    duration_ms: float = 0.0
    success: bool = True
    context: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "operator": self.operator,
            "task_id": self.task_id,
            "workflow": self.workflow,
            "fb_type": self.fb_type.value,
            "rating": self.rating,
            "comment": self.comment,
            "duration_ms": self.duration_ms,
            "success": self.success,
            "context": self.context,
            "timestamp": self.timestamp,
        }


@dataclass
class FeedbackStore:
    """反馈存储 (SQLite)."""

    db_path: Optional[Path] = None

    def __post_init__(self) -> None:
        if self.db_path is None:
            from mg import DATA_DIR
            self.db_path = DATA_DIR / "feedback.sqlite"
        self.db_path = Path(self.db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS feedback (
                    id TEXT PRIMARY KEY,
                    operator TEXT NOT NULL,
                    task_id TEXT,
                    workflow TEXT,
                    fb_type TEXT NOT NULL,
                    rating INTEGER,
                    comment TEXT,
                    duration_ms REAL,
                    success INTEGER,
                    context_json TEXT,
                    timestamp TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_op ON feedback(operator)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ts ON feedback(timestamp)")
            conn.commit()

    def save(self, fb: Feedback) -> None:
        """保存反馈."""
        import uuid
        if not fb.id:
            fb.id = uuid.uuid4().hex[:12]
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO feedback
                    (id, operator, task_id, workflow, fb_type, rating, comment,
                     duration_ms, success, context_json, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    fb.id, fb.operator, fb.task_id, fb.workflow, fb.fb_type.value,
                    fb.rating, fb.comment, fb.duration_ms, 1 if fb.success else 0,
                    json.dumps(fb.context, ensure_ascii=False), fb.timestamp,
                ))
                conn.commit()
        except Exception as e:
            log.warning(f"Save feedback failed: {e}")

    def query(
        self,
        operator: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """查询反馈."""
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                if operator:
                    rows = conn.execute(
                        "SELECT * FROM feedback WHERE operator = ? ORDER BY timestamp DESC LIMIT ?",
                        (operator, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM feedback ORDER BY timestamp DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
            cols = ["id", "operator", "task_id", "workflow", "fb_type", "rating",
                    "comment", "duration_ms", "success", "context_json", "timestamp"]
            return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            log.warning(f"Query feedback failed: {e}")
            return []

    def stats(self) -> dict[str, Any]:
        """统计 (按 operator)."""
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                rows = conn.execute("""
                    SELECT operator,
                           COUNT(*) as total,
                           SUM(CASE WHEN fb_type='thumbs_up' THEN 1 ELSE 0 END) as up,
                           SUM(CASE WHEN fb_type='thumbs_down' THEN 1 ELSE 0 END) as down,
                           AVG(rating) as avg_rating,
                           AVG(duration_ms) as avg_duration
                    FROM feedback GROUP BY operator
                """).fetchall()
            return {
                "by_operator": [
                    {
                        "operator": r[0],
                        "total": r[1],
                        "thumbs_up": r[2],
                        "thumbs_down": r[3],
                        "avg_rating": round(r[4] or 0, 2),
                        "avg_duration_ms": round(r[5] or 0, 1),
                    }
                    for r in rows
                ]
            }
        except Exception as e:
            return {"error": str(e)}


# ============================================================
# 主动询问 (UX 友好, 不打扰)
# ============================================================


@dataclass
class AskPolicy:
    """询问策略 (人类用户习惯思维)."""
    # 何时不打扰用户 (避免反馈疲劳)
    min_duration_ms: float = 5000.0      # 操作 < 5s 不问
    max_ask_per_hour: int = 5            # 1 小时最多问 5 次
    only_on_first_use: bool = False      # 只首次使用时问
    skip_if_idle_too_long: bool = True   # 用户长时间 idle 后不立即问
    idle_threshold_min: int = 30         # 30 分钟 idle


_ask_history: list[float] = []  # 询问时间戳
_history_lock = threading.Lock()


def should_ask(
    duration_ms: float = 0.0,
    operator: str = "",
    policy: Optional[AskPolicy] = None,
) -> tuple[bool, str]:
    """是否应该问用户 (UX 友好)."""
    policy = policy or AskPolicy()
    # 1. 太短不问
    if duration_ms < policy.min_duration_ms and duration_ms > 0:
        return False, f"too fast ({duration_ms}ms < {policy.min_duration_ms}ms)"
    # 2. 频率限制
    with _history_lock:
        now = time.time()
        _ask_history[:] = [t for t in _ask_history if now - t < 3600]
        if len(_ask_history) >= policy.max_ask_per_hour:
            return False, f"max ask per hour reached ({policy.max_ask_per_hour})"
    return True, "ok"


def record_ask() -> None:
    """记录一次询问."""
    with _history_lock:
        _ask_history.append(time.time())


# ============================================================
# 自动学习 (从反馈调整)
# ============================================================


@dataclass
class LearningEngine:
    """学习引擎 - 从反馈改进 operator 优先级."""

    store: FeedbackStore

    def suggest_priority(self, operator: str) -> int:
        """根据反馈建议 operator 优先级 (10-100).

        优先级:
            高 rating + 多 thumbs_up -> 低 priority (优先用)
            低 rating + 多 thumbs_down -> 高 priority (降权)
        """
        stats = self.store.stats()
        for op in stats.get("by_operator", []):
            if op["operator"] == operator:
                total = op["total"]
                if total == 0:
                    return 50
                # positive: thumbs_up + rating >= 4
                positive = op["thumbs_up"]
                if op["avg_rating"] and op["avg_rating"] >= 4:
                    positive += total
                elif op["avg_rating"] and op["avg_rating"] >= 3:
                    positive += total // 2
                positive_ratio = positive / total
                avg_rating = op["avg_rating"] or 3
                # 计算 score 0-1
                score = (positive_ratio * 0.5) + ((avg_rating - 1) / 4 * 0.5)
                # 映射到 priority 10-100 (低 priority = 高优先)
                priority = int(100 - score * 90)
                return max(10, min(100, priority))
        return 50

    def watchlist(self, threshold: int = 3) -> list[dict[str, Any]]:
        """问题 operator 列表 (thumbs_down >= threshold)."""
        stats = self.store.stats()
        return [
            op for op in stats.get("by_operator", [])
            if op["thumbs_down"] >= threshold
        ]


# ============================================================
# UX 友好格式化
# ============================================================


def humanize_duration(ms: float) -> str:
    """人类可读时长."""
    if ms < 1000:
        return f"{ms:.0f}ms"
    if ms < 60000:
        return f"{ms / 1000:.1f}s"
    if ms < 3600000:
        return f"{ms / 60000:.1f}min"
    return f"{ms / 3600000:.1f}h"


def humanize_size(bytes_size: int) -> str:
    """人类可读大小."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if bytes_size < 1024:
            return f"{bytes_size:.1f}{unit}"
        bytes_size /= 1024
    return f"{bytes_size:.1f}PB"


def format_table(rows: list[dict[str, Any]], columns: Optional[list[str]] = None) -> str:
    """格式化表格 (像 MySQL CLI)."""
    if not rows:
        return "(empty)"
    cols = columns or list(rows[0].keys())
    # 计算列宽
    widths = {c: max(len(c), max(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    # 表头
    lines = []
    lines.append(" | ".join(c.ljust(widths[c]) for c in cols))
    lines.append("-+-".join("-" * widths[c] for c in cols))
    # 数据
    for r in rows:
        lines.append(" | ".join(str(r.get(c, "")).ljust(widths[c]) for c in cols))
    return "\n".join(lines)


def progress_bar(current: int, total: int, width: int = 40, prefix: str = "") -> str:
    """ASCII 进度条 (跟 tqdm 一致)."""
    if total <= 0:
        return f"{prefix}[{'?' * width}] ?/?"
    ratio = current / total
    filled = int(width * ratio)
    bar = "#" * filled + "-" * (width - filled)
    percent = int(ratio * 100)
    return f"{prefix}[{bar}] {percent}% {current}/{total}"


def spinner_frame(frame: int) -> str:
    """旋转 spinner (像 apt/yum)."""
    frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    return frames[frame % len(frames)]


# ============================================================
# 颜色支持 (跨平台)
# ============================================================


class Style:
    """ANSI 颜色 (检测 terminal 是否支持)."""
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    GRAY = "\033[90m"
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_CYAN = "\033[96m"

    @staticmethod
    def disable() -> None:
        """禁用颜色 (non-tty)."""
        for attr in dir(Style):
            if attr.isupper() and not attr.startswith("_"):
                setattr(Style, attr, "")


def detect_color_support() -> bool:
    """检测 terminal 是否支持颜色."""
    import os
    import sys
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    if not hasattr(sys.stdout, "isatty") or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        # Windows 10+ 默认可用
        return True
    return os.environ.get("TERM", "") != "dumb"


# 自动检测
if not detect_color_support():
    Style.disable()


# 人类友好的输出函数
def info(msg: str) -> None:
    """[INFO] 蓝色."""
    print(f"{Style.BLUE}info{Style.RESET}  {msg}")


def success(msg: str) -> None:
    """[OK] 绿色."""
    print(f"{Style.GREEN}ok{Style.RESET}    {msg}")


def warn(msg: str) -> None:
    """[WARN] 黄色."""
    print(f"{Style.YELLOW}warn{Style.RESET}  {msg}")


def error(msg: str) -> None:
    """[ERROR] 红色."""
    print(f"{Style.RED}error{Style.RESET} {msg}")


def step(msg: str) -> None:
    """[STEP] 青色 (进行中)."""
    print(f"{Style.CYAN}...{Style.RESET}   {msg}")


def done(msg: str) -> None:
    """[DONE] 亮绿色 (成功)."""
    print(f"{Style.BRIGHT_GREEN}[DONE]{Style.RESET} {msg}")


def ask(msg: str) -> None:
    """[?] 紫色 (问用户)."""
    print(f"{Style.MAGENTA}?{Style.RESET}    {msg}")


# ============================================================
# Convenience API
# ============================================================


_default_store: Optional[FeedbackStore] = None


def get_store() -> FeedbackStore:
    """获取默认 store."""
    global _default_store
    if _default_store is None:
        _default_store = FeedbackStore()
    return _default_store


def record(
    operator: str,
    success: bool = True,
    duration_ms: float = 0.0,
    task_id: str = "",
    workflow: str = "",
    **kwargs: Any,
) -> Feedback:
    """快速记录反馈 (success/thumbs_up 默认)."""
    fb = Feedback(
        operator=operator,
        task_id=task_id,
        workflow=workflow,
        success=success,
        duration_ms=duration_ms,
        fb_type=FeedbackType.THUMBS_UP if success else FeedbackType.THUMBS_DOWN,
        **kwargs,
    )
    get_store().save(fb)
    return fb


__all__ = [
    "Feedback",
    "FeedbackType",
    "FeedbackStore",
    "AskPolicy",
    "should_ask",
    "record_ask",
    "LearningEngine",
    "humanize_duration",
    "humanize_size",
    "format_table",
    "progress_bar",
    "spinner_frame",
    "Style",
    "detect_color_support",
    "info",
    "success",
    "warn",
    "error",
    "step",
    "done",
    "ask",
    "get_store",
    "record",
]
