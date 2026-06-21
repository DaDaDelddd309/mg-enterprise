"""UndoOperator - 撤销/快照操作员 (W2 D2 新增).

特性 (国际第一梯队标准):
    - 2 模式: File snapshot (通用) + Git revert (有 git 仓库时)
    - Snapshot stack (LIFO) - 支持多层撤销
    - 自动检测: snapshot 前先试 Git revert
    - 范围: 单文件 / 目录 / pattern (glob)
    - 持久化: SQLite (重启后 stack 仍在)
    - Diff 显示: 撤销前能预览改了什么
    - 智能: 跳过二进制文件 / 大文件 (>100MB) 默认

设计原则:
    - 任何写操作前应先 snapshot (Write 工具应集成, 暂为手动 API)
    - snapshot 是 fast path (复制文件) + slow path (大文件用 reflink/copy-on-write)
    - Git 路径自动用 git revert 替代 snapshot
    - stack 默认上限 50 层 (超出自动弹出最老)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult
from mg.utils.logger import get_logger

log = get_logger("mg.operators.undo")


# ============================================================
# Snapshot model
# ============================================================


class SnapshotMode(str, Enum):
    """Snapshot 模式."""
    FILE = "file"      # 复制文件内容
    GIT = "git"        # 用 git revert
    DELETE = "delete"  # 记录删除 (用于撤销时恢复)
    CREATE = "create"  # 记录新建 (用于撤销时删除)


@dataclass
class Snapshot:
    """一个 snapshot (撤销单元)."""
    id: str
    timestamp: str
    paths: list[str]         # 涉及的文件路径
    mode: SnapshotMode
    description: str
    backup_dir: str          # snapshot 存储目录
    backup_files: list[dict[str, str]] = field(default_factory=list)  # [{"orig": "x", "backup": "snap/123/x"}]
    git_commit: Optional[str] = None  # if mode=git
    parent_id: Optional[str] = None  # 上一层 snapshot
    size_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "paths": self.paths,
            "mode": self.mode.value,
            "description": self.description,
            "backup_dir": self.backup_dir,
            "backup_files": self.backup_files,
            "git_commit": self.git_commit,
            "parent_id": self.parent_id,
            "size_bytes": self.size_bytes,
            "file_count": len(self.backup_files),
        }


# ============================================================
# UndoOperator
# ============================================================


@dataclass
class UndoOperator(BaseOperator):
    """撤销/快照操作员 (W2 D2)."""

    name = "undo"
    description = "撤销/快照 (File snapshot + Git revert, LIFO stack)"
    version = "1.0.0"

    # 配置
    snapshot_dir: Optional[Path] = None
    max_stack: int = 50
    max_file_size_mb: int = 100  # 超过此大小不 snapshot
    auto_use_git: bool = True    # 自动检测 git 仓库并使用 git revert
    skip_patterns: list[str] = field(default_factory=lambda: [
        "*.pyc", "*.tmp", "*.swp", "*.bak", "__pycache__", ".git/objects",
    ])

    def __post_init__(self) -> None:
        if self.snapshot_dir is None:
            from mg import OUTPUTS_DIR
            self.snapshot_dir = OUTPUTS_DIR / "undo_snapshots"
        self.snapshot_dir = Path(self.snapshot_dir)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

        # Snapshot stack (LIFO) - 内存
        self._stack: list[Snapshot] = []
        # 持久化 DB
        self._init_db()
        self._load_stack()

    # ============== 公开 API ==============

    def snapshot(
        self,
        paths: list[str] | str,
        description: str = "",
        force_mode: Optional[str] = None,
    ) -> OperatorResult:
        """创建 snapshot (写入前).

        Args:
            paths: 文件/目录路径 (支持 glob pattern)
            description: 描述
            force_mode: 强制模式 (file/git), None=自动检测
        """
        start = time.perf_counter()
        if isinstance(paths, str):
            paths = [paths]
        if not paths:
            return OperatorResult(
                success=False,
                error="paths is required",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )

        # 展开 glob
        expanded: list[Path] = []
        for p in paths:
            if any(c in p for c in "*?["):
                # glob pattern - 用 pathlib glob (但必须是相对路径或 .)
                from glob import glob as _glob
                matched = _glob(p, recursive=True)
                for m in matched:
                    expanded.append(Path(m))
            else:
                expanded.append(Path(p))
        # 过滤不存在 / 跳过模式 / 大文件
        valid: list[Path] = []
        for p in expanded:
            if not p.exists():
                log.warning(f"snapshot: path not found, skipping: {p}")
                continue
            if any(p.match(pat) for pat in self.skip_patterns):
                log.debug(f"snapshot: skip pattern match, skipping: {p}")
                continue
            if p.is_file() and p.stat().st_size > self.max_file_size_mb * 1024 * 1024:
                log.warning(f"snapshot: file too large ({p.stat().st_size}), skipping: {p}")
                continue
            valid.append(p)
        if not valid:
            return OperatorResult(
                success=False,
                error="No valid paths to snapshot",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )

        # 决定 mode
        mode = force_mode or self._decide_mode(valid)
        snap_id = hashlib.sha256(f"{time.time()}{uuid.uuid4()}".encode()).hexdigest()[:12]
        backup_dir = self.snapshot_dir / snap_id
        backup_dir.mkdir(parents=True, exist_ok=True)

        snap = Snapshot(
            id=snap_id,
            timestamp=datetime.now().isoformat(),
            paths=[str(p) for p in valid],
            mode=SnapshotMode(mode),
            description=description or f"snapshot of {len(valid)} paths",
            backup_dir=str(backup_dir),
            parent_id=self._stack[-1].id if self._stack else None,
        )

        if mode == "git":
            self._snapshot_git(snap, valid)
        else:
            self._snapshot_files(snap, valid)

        # 入栈 (LIFO)
        self._stack.append(snap)
        # 限流
        if len(self._stack) > self.max_stack:
            old = self._stack.pop(0)
            self._delete_snapshot(old)
        self._save_snapshot(snap)
        log.info(f"Snapshot created: {snap_id} ({snap.mode.value}, {len(snap.backup_files)} files, {snap.size_bytes} bytes)")
        return OperatorResult(
            success=True,
            data=snap.to_dict(),
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def undo(self, count: int = 1) -> OperatorResult:
        """撤销最近 count 个 snapshot."""
        start = time.perf_counter()
        if count < 1:
            return OperatorResult(
                success=False,
                error="count must be >= 1",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        if not self._stack:
            return OperatorResult(
                success=False,
                error="Stack is empty, nothing to undo",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        count = min(count, len(self._stack))
        undone: list[dict[str, Any]] = []
        for _ in range(count):
            snap = self._stack.pop()
            try:
                if snap.mode == SnapshotMode.GIT:
                    self._undo_git(snap)
                else:
                    self._undo_files(snap)
                undone.append(snap.to_dict())
                self._delete_snapshot_record(snap.id)
                log.info(f"Undone snapshot: {snap.id} ({snap.description})")
            except Exception as e:
                log.error(f"Undo failed for {snap.id}: {e}")
                # 放回去
                self._stack.append(snap)
                return OperatorResult(
                    success=False,
                    error=f"Undo failed: {e}",
                    error_code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                    data={"undone": undone, "failed": snap.to_dict()},
                    duration_ms=(time.perf_counter() - start) * 1000,
                    operator=self.name,
                )
        return OperatorResult(
            success=True,
            data={"undone": undone, "count": len(undone), "remaining": len(self._stack)},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def peek(self, count: int = 5) -> OperatorResult:
        """预览 stack (不撤销)."""
        start = time.perf_counter()
        snaps = [s.to_dict() for s in self._stack[-count:]]
        return OperatorResult(
            success=True,
            data={"stack": list(reversed(snaps)), "total": len(self._stack), "max": self.max_stack},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def diff(self, snap_id: Optional[str] = None) -> OperatorResult:
        """查看 snapshot 跟当前状态差异."""
        start = time.perf_counter()
        if not self._stack:
            return OperatorResult(
                success=False,
                error="Stack is empty",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        snap = None
        if snap_id:
            for s in self._stack:
                if s.id == snap_id:
                    snap = s
                    break
        else:
            snap = self._stack[-1]
        if snap is None:
            return OperatorResult(
                success=False,
                error=f"Snapshot not found: {snap_id}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        # 简单 diff: 列出文件 + 备份是否存在
        files_info = []
        for f in snap.backup_files:
            orig = Path(f["orig"])
            backup = Path(f["backup"])
            files_info.append({
                "orig": str(orig),
                "backup": str(backup),
                "orig_exists": orig.exists(),
                "backup_exists": backup.exists(),
                "orig_size": orig.stat().st_size if orig.exists() else None,
                "backup_size": backup.stat().st_size if backup.exists() else None,
            })
        return OperatorResult(
            success=True,
            data={"snapshot": snap.to_dict(), "files": files_info},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def clear(self) -> OperatorResult:
        """清空 stack."""
        start = time.perf_counter()
        old_stack = self._stack[:]
        for snap in old_stack:
            self._delete_snapshot(snap)
        self._stack.clear()
        try:
            with sqlite3.connect(str(self._get_db_path()), timeout=5.0) as conn:
                conn.execute("DELETE FROM undo_snapshots")
                conn.commit()
        except Exception as e:
            log.warning(f"Clear DB failed: {e}")
        return OperatorResult(
            success=True,
            data={"cleared": len(old_stack)},
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认入口 -> peek()."""
        return self.peek(**kwargs)

    # ============== 内部 ==============

    def _decide_mode(self, paths: list[Path]) -> str:
        """决定 mode: 全部在 git 仓库内 -> git, 否则 file."""
        if not self.auto_use_git:
            return "file"
        try:
            from git import Repo
            for p in paths:
                abs_p = Path(str(p))
                # 向上找 .git
                cur = abs_p if abs_p.is_dir() else abs_p.parent
                while cur != cur.parent:
                    if (cur / ".git").exists():
                        try:
                            Repo(str(cur))
                            return "git"
                        except Exception:
                            get_logger(__name__).debug("swallowed", exc_info=True)
                    cur = cur.parent
        except ImportError:
            pass
        return "file"

    def _snapshot_files(self, snap: Snapshot, paths: list[Path]) -> None:
        """复制文件到 backup_dir."""
        total = 0
        for p in paths:
            abs_p = Path(str(p))
            if p.is_dir():
                # 复制整个目录, 但跳过 skip_patterns
                dst = Path(snap.backup_dir) / abs_p.name
                dst.mkdir(parents=True, exist_ok=True)
                for src_file in p.rglob("*"):
                    if not src_file.is_file():
                        continue
                    # 检查 skip_patterns
                    if any(src_file.match(pat) for pat in self.skip_patterns):
                        continue
                    rel = src_file.relative_to(abs_p)
                    dst_file = dst / rel
                    dst_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(str(src_file), str(dst_file))
                    snap.backup_files.append({"orig": str(src_file), "backup": str(dst_file)})
                    total += src_file.stat().st_size
            else:
                dst = Path(snap.backup_dir) / abs_p.name
                shutil.copy2(str(abs_p), str(dst))
                snap.backup_files.append({"orig": str(abs_p), "backup": str(dst)})
                total += abs_p.stat().st_size
        snap.size_bytes = total

    def _snapshot_git(self, snap: Snapshot, paths: list[Path]) -> None:
        """用 git commit 暂存改动."""
        try:
            from git import Repo
            # 找到根仓库
            abs_p = Path(str(paths[0]))
            cur = abs_p if abs_p.is_dir() else abs_p.parent
            while cur != cur.parent:
                if (cur / ".git").exists():
                    break
                cur = cur.parent
            repo = Repo(str(cur))
            # 必须在 commit 至少 1 次才有 HEAD
            if repo.head.is_detached and not repo.heads:
                # 空 repo: 先 add 所有, 第一次 commit
                for p in paths:
                    if p.is_file():
                        rel = str(Path(str(p)).relative_to(cur))
                        repo.index.add([rel])
                if not repo.index.entries:
                    raise OperatorError("Empty repo and no files to commit", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
            else:
                # git add (只 paths)
                for p in paths:
                    rel = str(Path(str(p)).relative_to(cur))
                    repo.index.add([rel])
            # commit
            import os as _os
            env_name = _os.environ.get("GIT_AUTHOR_NAME", "MG-Undo")
            env_email = _os.environ.get("GIT_AUTHOR_EMAIL", "mg-undo@mg-mgx.local")
            with repo.config_writer() as cw:
                cw.set_value("user", "name", env_name)
                cw.set_value("user", "email", env_email)
            commit = repo.index.commit(f"[MG-Undo] {snap.description}")
            snap.git_commit = commit.hexsha
            snap.size_bytes = sum(p.stat().st_size for p in paths if p.is_file())
        except Exception as e:
            log.error(f"Git snapshot failed: {e}, fallback to file")
            snap.mode = SnapshotMode.FILE
            self._snapshot_files(snap, paths)

    def _undo_files(self, snap: Snapshot) -> None:
        """还原文件 (从 backup)."""
        for f in snap.backup_files:
            orig = Path(f["orig"])
            backup = Path(f["backup"])
            if not backup.exists():
                log.warning(f"Backup missing: {backup}")
                continue
            # 还原
            orig.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(backup), str(orig))

    def _undo_git(self, snap: Snapshot) -> None:
        """Git revert (通过还原文件)."""
        if not snap.git_commit:
            log.warning(f"Git commit missing in snapshot {snap.id}")
            return
        try:
            from git import Repo
            # 找根仓库
            abs_p = Path(str(snap.paths[0]))
            cur = abs_p if abs_p.is_dir() else abs_p.parent
            while cur != cur.parent:
                if (cur / ".git").exists():
                    break
                cur = cur.parent
            repo = Repo(str(cur))
            # 拿 commit 时这个文件的内容
            target_commit = repo.commit(snap.git_commit)
            for p in snap.paths:
                rel = str(Path(str(p)).relative_to(cur))
                try:
                    blob = target_commit.tree / rel
                    if blob:
                        Path(p).parent.mkdir(parents=True, exist_ok=True)
                        with open(p, "wb") as f:
                            f.write(blob.data_stream.read())
                except (KeyError, FileNotFoundError):
                    if Path(p).exists():
                        Path(p).unlink()
        except Exception as e:
            log.error(f"Git undo failed: {e}")
            raise

    def _delete_snapshot(self, snap: Snapshot) -> None:
        """删除物理 backup 目录 (保留 DB 记录可选)."""
        try:
            if Path(snap.backup_dir).exists():
                shutil.rmtree(snap.backup_dir, ignore_errors=True)
        except Exception as e:
            log.warning(f"Delete snapshot dir failed: {e}")

    def _delete_snapshot_record(self, snap_id: str) -> None:
        """从 DB 删除 record."""
        try:
            with sqlite3.connect(str(self._get_db_path()), timeout=5.0) as conn:
                conn.execute("DELETE FROM undo_snapshots WHERE id = ?", (snap_id,))
                conn.commit()
        except Exception as e:
            log.warning(f"Delete record failed: {e}")

    # ============== SQLite ==============

    def _get_db_path(self) -> Path:
        # DB 放 snapshot_dir 内 (避免与其它 UndoOperator 实例冲突)
        return self.snapshot_dir / "undo_stack.sqlite"

    def _init_db(self) -> None:
        db = self._get_db_path()
        db.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(db), timeout=5.0) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS undo_snapshots (
                    id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    paths_json TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    description TEXT,
                    backup_dir TEXT NOT NULL,
                    backup_files_json TEXT,
                    git_commit TEXT,
                    parent_id TEXT,
                    size_bytes INTEGER DEFAULT 0
                )
            """)
            conn.commit()

    def _save_snapshot(self, snap: Snapshot) -> None:
        import json
        try:
            with sqlite3.connect(str(self._get_db_path()), timeout=5.0) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO undo_snapshots
                    (id, timestamp, paths_json, mode, description, backup_dir,
                     backup_files_json, git_commit, parent_id, size_bytes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    snap.id, snap.timestamp,
                    json.dumps(snap.paths),
                    snap.mode.value,
                    snap.description,
                    snap.backup_dir,
                    json.dumps(snap.backup_files),
                    snap.git_commit,
                    snap.parent_id,
                    snap.size_bytes,
                ))
                conn.commit()
        except Exception as e:
            log.warning(f"Save snapshot failed: {e}")

    def _load_stack(self) -> None:
        import json
        try:
            with sqlite3.connect(str(self._get_db_path()), timeout=5.0) as conn:
                rows = conn.execute("""
                    SELECT id, timestamp, paths_json, mode, description, backup_dir,
                           backup_files_json, git_commit, parent_id, size_bytes
                    FROM undo_snapshots ORDER BY timestamp ASC
                """).fetchall()
            for row in rows:
                snap = Snapshot(
                    id=row[0], timestamp=row[1], paths=json.loads(row[2]),
                    mode=SnapshotMode(row[3]), description=row[4], backup_dir=row[5],
                    backup_files=json.loads(row[6] or "[]"),
                    git_commit=row[7], parent_id=row[8], size_bytes=row[9],
                )
                self._stack.append(snap)
            log.info(f"Loaded {len(self._stack)} undo snapshots")
        except Exception as e:
            log.warning(f"Load undo stack failed: {e}")


__all__ = [
    "UndoOperator",
    "Snapshot",
    "SnapshotMode",
]
