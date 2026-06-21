"""WorkflowCache - SQLite 缓存层.

特性:
    - 持久化 (SQLite 文件, 默认 mg_data/cache/workflows.db)
    - TTL 过期 (创建/访问时间)
    - 线程安全
    - 上下文管理 (with)
    - 统计: hit / miss / size
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


class WorkflowCache:
    """SQLite 工作流缓存.

    用法:
        cache = WorkflowCache("outputs/cache.db", default_ttl=3600)
        cache.set("weather_query", "hash123", {"temp": 25}, ttl=3600)
        cached = cache.get("weather_query", "hash123")
        with cache:
            ...
    """

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS workflow_cache (
        workflow_name TEXT NOT NULL,
        cache_key     TEXT NOT NULL,
        outputs       TEXT NOT NULL,  -- JSON
        created_at    REAL NOT NULL,
        expires_at    REAL NOT NULL,
        hit_count     INTEGER DEFAULT 0,
        PRIMARY KEY (workflow_name, cache_key)
    );
    CREATE INDEX IF NOT EXISTS idx_expires ON workflow_cache(expires_at);
    """

    def __init__(
        self,
        db_path: str | Path = "outputs/cache/workflows.db",
        default_ttl: int = 3600,  # 1 小时
        cleanup_interval: int = 100,  # 每 N 次操作清理过期
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.default_ttl = default_ttl
        self.cleanup_interval = cleanup_interval
        self._lock = threading.Lock()
        self._op_count = 0
        self.stats = {"hit": 0, "miss": 0, "set": 0, "delete": 0}
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript(self.SCHEMA)
            conn.commit()

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=10.0)

    # ==========================================================
    # CRUD
    # ==========================================================

    def get(
        self,
        workflow_name: str,
        cache_key: str,
    ) -> Optional[dict[str, Any]]:
        """获取缓存 (None=miss / 过期)."""
        with self._lock:
            self._maybe_cleanup()
            with self._conn() as conn:
                row = conn.execute(
                    """
                    SELECT outputs, expires_at FROM workflow_cache
                    WHERE workflow_name = ? AND cache_key = ?
                    """,
                    (workflow_name, cache_key),
                ).fetchone()
                if row is None:
                    self.stats["miss"] += 1
                    return None
                outputs_json, expires_at = row
                if expires_at < time.time():
                    # 过期
                    conn.execute(
                        "DELETE FROM workflow_cache WHERE workflow_name = ? AND cache_key = ?",
                        (workflow_name, cache_key),
                    )
                    conn.commit()
                    self.stats["miss"] += 1
                    return None
                # 命中
                conn.execute(
                    """
                    UPDATE workflow_cache SET hit_count = hit_count + 1
                    WHERE workflow_name = ? AND cache_key = ?
                    """,
                    (workflow_name, cache_key),
                )
                conn.commit()
                self.stats["hit"] += 1
                return json.loads(outputs_json)

    def set(
        self,
        workflow_name: str,
        cache_key: str,
        outputs: dict[str, Any],
        ttl: Optional[int] = None,
    ) -> None:
        """设置缓存."""
        ttl = ttl or self.default_ttl
        now = time.time()
        expires = now + ttl
        outputs_json = json.dumps(outputs, default=str, ensure_ascii=False)
        with self._lock:
            with self._conn() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO workflow_cache
                    (workflow_name, cache_key, outputs, created_at, expires_at, hit_count)
                    VALUES (?, ?, ?, ?, ?, 0)
                    """,
                    (workflow_name, cache_key, outputs_json, now, expires),
                )
                conn.commit()
                self.stats["set"] += 1
        _log.debug(f"Cache set: {workflow_name}/{cache_key[:16]}... (ttl={ttl}s)")

    def delete(
        self,
        workflow_name: str,
        cache_key: Optional[str] = None,
    ) -> int:
        """删除 (workflow_name + 可选 cache_key)."""
        with self._lock:
            with self._conn() as conn:
                if cache_key:
                    cur = conn.execute(
                        "DELETE FROM workflow_cache WHERE workflow_name = ? AND cache_key = ?",
                        (workflow_name, cache_key),
                    )
                else:
                    cur = conn.execute(
                        "DELETE FROM workflow_cache WHERE workflow_name = ?",
                        (workflow_name,),
                    )
                conn.commit()
                self.stats["delete"] += cur.rowcount
                return cur.rowcount

    def clear(self, workflow_name: Optional[str] = None) -> int:
        """清空缓存 (None=全部)."""
        with self._lock:
            with self._conn() as conn:
                if workflow_name:
                    cur = conn.execute(
                        "DELETE FROM workflow_cache WHERE workflow_name = ?",
                        (workflow_name,),
                    )
                else:
                    cur = conn.execute("DELETE FROM workflow_cache")
                conn.commit()
                return cur.rowcount

    def cleanup(self) -> int:
        """清理过期项."""
        with self._lock:
            with self._conn() as conn:
                cur = conn.execute(
                    "DELETE FROM workflow_cache WHERE expires_at < ?",
                    (time.time(),),
                )
                conn.commit()
                deleted = cur.rowcount
                if deleted:
                    _log.info(f"Cache cleanup: removed {deleted} expired entries")
                return deleted

    def _maybe_cleanup(self) -> None:
        """每 N 次操作触发一次 cleanup."""
        self._op_count += 1
        if self._op_count >= self.cleanup_interval:
            self._op_count = 0
            self.cleanup()

    # ==========================================================
    # 统计
    # ==========================================================

    def size(self, workflow_name: Optional[str] = None) -> int:
        """当前缓存条目数."""
        with self._conn() as conn:
            if workflow_name:
                cur = conn.execute(
                    "SELECT COUNT(*) FROM workflow_cache WHERE workflow_name = ?",
                    (workflow_name,),
                )
            else:
                cur = conn.execute("SELECT COUNT(*) FROM workflow_cache")
            return cur.fetchone()[0]

    def get_stats(self) -> dict[str, Any]:
        """统计."""
        return {
            **self.stats,
            "size": self.size(),
            "hit_rate": (
                self.stats["hit"] / (self.stats["hit"] + self.stats["miss"])
                if (self.stats["hit"] + self.stats["miss"]) > 0
                else 0
            ),
        }

    def __enter__(self) -> "WorkflowCache":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        # context manager 退出: 不自动 close, 保留多步复用
        # 但如果 with 块抛错, 这里可以记录 (暂不实现)
        return None


__all__ = ["WorkflowCache"]
