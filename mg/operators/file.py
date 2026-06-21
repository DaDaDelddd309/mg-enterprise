"""FileOperator - 文件系统操作员.

平台: win32 / darwin / linux
依赖: pathlib (标准库), watchdog (可选), mavis-trash (可选)

特性:
    - read / write / append (含原子写, 防止半写)
    - copy / move / delete_to_trash (mavis-trash 优先, 没有则 send2trash)
    - search (glob / 关键词)
    - watch (文件变化监听, watchdog)
    - exists / size / hash (信息查询)

设计:
    - 所有路径操作强类型 (Path)
    - 软删除优先 (回收站)
    - 写文件用临时文件 + rename 原子操作
    - 自动创建父目录
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Iterator, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


class FileOperator(BaseOperator):
    """文件系统操作员.

    能力:
        - 读写: read_text / write_text / read_bytes / write_bytes / append
        - 移动: copy / move (rename)
        - 删除: delete_to_trash (软删) / delete_permanent
        - 查询: exists / size / hash / search / list_dir
        - 监控: watch (返回观察者, 需手动 stop)
    """

    name = "file"
    description = "文件系统操作 (读写/移动/删除/查询/监控)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._send2trash: Any = None
        self._Observer: Any = None
        self._try_load_extras()

    def _try_load_extras(self) -> None:
        """懒加载可选依赖 (send2trash / watchdog)."""
        if self._send2trash is None:
            try:
                from send2trash import send2trash
                self._send2trash = send2trash
            except ImportError:
                self._send2trash = False  # 用 mavis-trash CLI fallback
        if self._Observer is None:
            try:
                from watchdog.observers import Observer
                self._Observer = Observer
            except ImportError:
                self._Observer = False  # 文件监控不可用

    # ==========================================================
    # 基础检查
    # ==========================================================

    def exists(self, path: str | Path) -> OperatorResult:
        """检查文件/目录是否存在."""
        p = Path(path)
        return OperatorResult(
            success=True,
            data={"exists": p.exists(), "is_file": p.is_file() if p.exists() else False,
                  "is_dir": p.is_dir() if p.exists() else False, "path": p},
            operator=self.name,
        )

    def size(self, path: str | Path) -> OperatorResult:
        """获取文件大小 (bytes)."""
        p = Path(path)
        if not p.exists():
            raise OperatorError(f"Path not found: {p}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if not p.is_file():
            raise OperatorError(f"Not a file: {p}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        return OperatorResult(
            success=True,
            data={"size": p.stat().st_size, "path": p},
            operator=self.name,
        )

    def hash(self, path: str | Path, algo: str = "sha256") -> OperatorResult:
        """计算文件 hash."""
        p = Path(path)
        if not p.exists() or not p.is_file():
            raise OperatorError(f"File not found: {p}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if algo not in hashlib.algorithms_available:
            raise OperatorError(
                f"Hash algo not available: {algo}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
                context={"available": list(hashlib.algorithms_available)},
            )

        h = hashlib.new(algo)
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)

        return OperatorResult(
            success=True,
            data={"hash": h.hexdigest(), "algo": algo, "path": p, "size": p.stat().st_size},
            operator=self.name,
        )

    # ==========================================================
    # 读
    # ==========================================================

    def read_text(self, path: str | Path, encoding: str = "utf-8") -> OperatorResult:
        """读文本文件."""
        p = Path(path)
        if not p.exists() or not p.is_file():
            raise OperatorError(f"File not found: {p}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        text = p.read_text(encoding=encoding)
        return OperatorResult(
            success=True,
            data={"text": text, "path": p, "encoding": encoding, "size": len(text.encode(encoding))},
            operator=self.name,
        )

    def read_bytes(self, path: str | Path) -> OperatorResult:
        """读二进制文件."""
        p = Path(path)
        if not p.exists() or not p.is_file():
            raise OperatorError(f"File not found: {p}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        return OperatorResult(
            success=True,
            data={"bytes": p.read_bytes(), "path": p, "size": len(p.read_bytes())},
            operator=self.name,
        )

    def list_dir(
        self,
        path: str | Path,
        pattern: str = "*",
        recursive: bool = False,
    ) -> OperatorResult:
        """列目录."""
        p = Path(path)
        if not p.exists() or not p.is_dir():
            raise OperatorError(f"Dir not found: {p}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if recursive:
            files = list(p.rglob(pattern))
        else:
            files = list(p.glob(pattern))
        return OperatorResult(
            success=True,
            data={
                "files": files,
                "count": len(files),
                "dir": p,
                "pattern": pattern,
                "recursive": recursive,
            },
            operator=self.name,
        )

    # ==========================================================
    # 写 (原子操作, 防止半写)
    # ==========================================================

    def _atomic_write(self, path: Path, content: bytes, mode: str = "wb") -> None:
        """原子写: 临时文件 + rename, 防止半写导致文件损坏."""
        path.parent.mkdir(parents=True, exist_ok=True)
        # 临时文件放同目录 (保证同 filesystem 才能 atomic rename)
        fd, tmp_path = tempfile.mkstemp(
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, mode) as f:
                f.write(content)
            os.replace(tmp_path, path)
        except Exception:
            # 清理临时文件
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    def write_text(
        self,
        path: str | Path,
        text: str,
        encoding: str = "utf-8",
        atomic: bool = True,
    ) -> OperatorResult:
        """写文本 (默认原子)."""
        p = Path(path)
        data = text.encode(encoding)
        if atomic:
            self._atomic_write(p, data, mode="wb")
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        return OperatorResult(
            success=True,
            data={"path": p, "size": len(data), "encoding": encoding, "atomic": atomic},
            operator=self.name,
        )

    def write_bytes(
        self,
        path: str | Path,
        data: bytes,
        atomic: bool = True,
    ) -> OperatorResult:
        """写二进制 (默认原子)."""
        p = Path(path)
        if atomic:
            self._atomic_write(p, data, mode="wb")
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        return OperatorResult(
            success=True,
            data={"path": p, "size": len(data), "atomic": atomic},
            operator=self.name,
        )

    def append_text(
        self,
        path: str | Path,
        text: str,
        encoding: str = "utf-8",
    ) -> OperatorResult:
        """追加文本."""
        p = Path(path)
        if not p.exists():
            return self.write_text(p, text, encoding)
        with open(p, "a", encoding=encoding) as f:
            written = f.write(text)
        return OperatorResult(
            success=True,
            data={"path": p, "written": written, "encoding": encoding},
            operator=self.name,
        )

    # ==========================================================
    # 移动 / 删除
    # ==========================================================

    def copy(
        self,
        src: str | Path,
        dst: str | Path,
        overwrite: bool = False,
    ) -> OperatorResult:
        """复制文件或目录."""
        s, d = Path(src), Path(dst)
        if not s.exists():
            raise OperatorError(f"Source not found: {s}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if d.exists() and not overwrite:
            raise OperatorError(
                f"Destination exists: {d} (use overwrite=True to force)",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )

        if s.is_dir():
            shutil.copytree(s, d, dirs_exist_ok=overwrite)
        else:
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)

        return OperatorResult(
            success=True,
            data={"src": s, "dst": d, "is_dir": s.is_dir()},
            operator=self.name,
        )

    def move(
        self,
        src: str | Path,
        dst: str | Path,
        overwrite: bool = False,
    ) -> OperatorResult:
        """移动文件或目录 (rename)."""
        s, d = Path(src), Path(dst)
        if not s.exists():
            raise OperatorError(f"Source not found: {s}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if d.exists() and not overwrite:
            raise OperatorError(
                f"Destination exists: {d}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(s), str(d))
        return OperatorResult(
            success=True,
            data={"src": s, "dst": d},
            operator=self.name,
        )

    def delete_to_trash(self, path: str | Path) -> OperatorResult:
        """软删除 (移到回收站, 可恢复)."""
        p = Path(path)
        if not p.exists():
            raise OperatorError(f"Path not found: {p}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if self._send2trash:
            self._send2trash(str(p))
        else:
            # Fallback: mavis-trash CLI (MG 自带)
            import subprocess
            result = subprocess.run(
                ["mavis-trash", str(p)],
                capture_output=True, text=True, shell=False,
            )
            if result.returncode != 0:
                raise OperatorError(
                    f"Failed to trash {p}: {result.stderr}",
                    code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                )
        return OperatorResult(
            success=True,
            data={"path": p, "to_trash": True, "recoverable": True},
            operator=self.name,
        )

    def delete_permanent(self, path: str | Path) -> OperatorResult:
        """硬删除 (不可恢复). ⚠ 慎用."""
        p = Path(path)
        if not p.exists():
            raise OperatorError(f"Path not found: {p}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
        return OperatorResult(
            success=True,
            data={"path": p, "permanent": True, "recoverable": False},
            operator=self.name,
        )

    # ==========================================================
    # 搜索
    # ==========================================================

    def search(
        self,
        root: str | Path,
        name_pattern: str = "*",
        content_pattern: Optional[str] = None,
        max_results: int = 1000,
    ) -> OperatorResult:
        """搜索文件 (按名字 + 可选内容).

        Args:
            root: 搜索根目录
            name_pattern: glob 模式 (e.g. "*.py")
            content_pattern: 文件内容正则 (可选, 慢)
            max_results: 最大结果数
        """
        root_path = Path(root)
        if not root_path.exists():
            raise OperatorError(f"Root not found: {root_path}", code=ErrorCode.OPERATOR_UNSAFE_ACTION)

        results: list[Path] = []
        for p in root_path.rglob(name_pattern):
            if not p.is_file():
                continue
            if content_pattern is None:
                results.append(p)
            else:
                try:
                    text = p.read_text(encoding="utf-8", errors="ignore")
                    import re
                    if re.search(content_pattern, text):
                        results.append(p)
                except Exception:
                    get_logger(__name__).debug("swallowed", exc_info=True)
            if len(results) >= max_results:
                break

        return OperatorResult(
            success=True,
            data={
                "results": results,
                "count": len(results),
                "truncated": len(results) >= max_results,
                "root": root_path,
                "name_pattern": name_pattern,
                "content_pattern": content_pattern,
            },
            operator=self.name,
        )

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: exists 检查."""
        if not args and not kwargs:
            return OperatorResult(success=False, error="No path provided", operator=self.name)
        path = args[0] if args else kwargs.get("path")
        return self.exists(path)


__all__ = ["FileOperator"]
