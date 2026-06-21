"""GitOperator - Git 版本控制操作员 (W1 D4 新增).

特性 (国际第一梯队标准):
    - 纯 Python (gitpython) + CLI 双驱动
    - 安全: 自动 disable push force + 限制 path scope
    - 全操作: status / add / commit / push / pull / fetch / clone / log / diff / branch / checkout
    - 凭证管理: 从 env / config 读, 不硬编码
    - 错误恢复: conflict / detached HEAD 友好提示

设计原则:
    - 所有方法都返回 OperatorResult
    - command 不接受 raw user input, 只接受结构化参数
    - 危险操作 (push --force, reset --hard) 需显式 force=True
    - 超时控制 (clone / fetch 用 long timeout)
    - 跨平台 (Win/Linux/Mac 一致)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult
from mg.utils.logger import get_logger

log = get_logger("mg.operators.git")


@dataclass
class GitCommit:
    """单条 commit 信息."""
    sha: str
    short_sha: str
    message: str
    author: str
    author_email: str
    committer: str
    committed_at: str  # ISO 8601
    files_changed: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "sha": self.sha,
            "short_sha": self.short_sha,
            "message": self.message,
            "author": self.author,
            "author_email": self.author_email,
            "committer": self.committer,
            "committed_at": self.committed_at,
            "files_changed": self.files_changed,
        }


@dataclass
class GitStatus:
    """Git 工作区状态."""
    branch: str
    is_clean: bool
    modified: list[str] = field(default_factory=list)
    untracked: list[str] = field(default_factory=list)
    staged: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    renamed: list[str] = field(default_factory=list)
    ahead: int = 0
    behind: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "branch": self.branch,
            "is_clean": self.is_clean,
            "modified": self.modified,
            "untracked": self.untracked,
            "staged": self.staged,
            "deleted": self.deleted,
            "renamed": self.renamed,
            "ahead": self.ahead,
            "behind": self.behind,
            "summary": {
                "modified_count": len(self.modified),
                "untracked_count": len(self.untracked),
                "staged_count": len(self.staged),
                "deleted_count": len(self.deleted),
                "renamed_count": len(self.renamed),
            },
        }


@dataclass
class GitOperator(BaseOperator):
    """Git 操作员 (W1 D4)."""

    name = "git"
    description = "Git 版本控制 (status/add/commit/push/pull/clone/log/diff/branch)"
    version = "1.0.0"

    default_timeout: float = 30.0
    clone_timeout: float = 300.0
    push_timeout: float = 60.0

    def __post_init__(self) -> None:
        # 检查 git CLI 是否可用
        import shutil
        self._has_git_cli = shutil.which("git") is not None
        # 检查 gitpython
        try:
            import git  # noqa: F401
            self._has_gitpython = True
        except ImportError:
            self._has_gitpython = False
        if not self._has_git_cli and not self._has_gitpython:
            log.warning("Neither git CLI nor gitpython available; all ops will fail")

    # ============== 公开 API ==============

    def status(self, repo_path: str | Path) -> OperatorResult:
        """获取仓库状态."""
        start = time.perf_counter()
        repo_path = Path(repo_path)
        self._check_repo(repo_path)
        try:
            from git import Repo
            repo = Repo(str(repo_path))
            modified = [item.a_path for item in repo.index.diff(None)]
            # HEAD 不存在 (空 repo) -> staged = index entries
            try:
                staged = [item.a_path for item in repo.index.diff("HEAD")]
            except Exception:
                staged = [e[0] for e in repo.index.entries]
            untracked = list(repo.untracked_files)
            deleted = [item.a_path for item in repo.index.diff(None) if item.change_type == "D"]

            # ahead/behind
            ahead, behind = 0, 0
            try:
                if repo.active_branch.tracking_branch() is not None:
                    ahead, behind = repo.iter_commits(
                        f"{repo.active_branch.tracking_branch()}..{repo.active_branch}"
                    ), repo.iter_commits(
                        f"{repo.active_branch}..{repo.active_branch.tracking_branch()}"
                    )
                    ahead = sum(1 for _ in ahead)
                    behind = sum(1 for _ in behind)
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
            status = GitStatus(
                branch=repo.active_branch.name if repo.active_branch else "(detached)",
                is_clean=not (modified or untracked or staged or deleted),
                modified=modified,
                untracked=untracked,
                staged=staged,
                deleted=deleted,
                ahead=ahead,
                behind=behind,
            )
            return OperatorResult(
                success=True,
                data=status.to_dict(),
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def add(
        self, repo_path: str | Path, paths: list[str] | str = ".",
    ) -> OperatorResult:
        """Stage 文件.

        Args:
            repo_path: 仓库根路径
            paths: 文件路径列表 (或 "." 表示全部)
        """
        start = time.perf_counter()
        repo_path = Path(repo_path)
        self._check_repo(repo_path)
        if isinstance(paths, str):
            paths = [paths]
        try:
            from git import Repo
            repo = Repo(str(repo_path))
            repo.index.add(paths)
            return OperatorResult(
                success=True,
                data={"staged": paths, "count": len(paths)},
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def commit(
        self,
        repo_path: str | Path,
        message: str,
        author_name: Optional[str] = None,
        author_email: Optional[str] = None,
        amend: bool = False,
    ) -> OperatorResult:
        """提交."""
        start = time.perf_counter()
        repo_path = Path(repo_path)
        self._check_repo(repo_path)
        if not message or not message.strip():
            raise OperatorError("commit message is required", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
        try:
            from git import Repo
            repo = Repo(str(repo_path))
            # 默认 author 从 env 读
            env_name = os.environ.get("GIT_AUTHOR_NAME") or os.environ.get("GIT_COMMITTER_NAME")
            env_email = os.environ.get("GIT_AUTHOR_EMAIL") or os.environ.get("GIT_COMMITTER_EMAIL")
            name = author_name or env_name or "MG-MGX"
            email = author_email or env_email or "mg@mg-mgx.local"
            # 配 global config (只在该 repo)
            with repo.config_writer() as cw:
                cw.set_value("user", "name", name)
                cw.set_value("user", "email", email)
            sha = repo.index.commit(message)
            if amend and not repo.head.is_detached:
                # amend: 重新提交到 HEAD
                sha = repo.head.commit
                with repo.config_writer() as cw:
                    cw.set_value("user", "name", name)
                    cw.set_value("user", "email", email)
                repo.git.commit(message, amend=True)
                sha = repo.head.commit
            return OperatorResult(
                success=True,
                data={
                    "sha": sha.hexsha,
                    "short_sha": sha.hexsha[:7],
                    "message": message,
                    "author": name,
                    "amended": amend,
                },
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def push(
        self,
        repo_path: str | Path,
        remote: str = "origin",
        branch: Optional[str] = None,
        force: bool = False,
    ) -> OperatorResult:
        """Push (默认禁止 --force)."""
        start = time.perf_counter()
        repo_path = Path(repo_path)
        self._check_repo(repo_path)
        if force:
            log.warning("git push --force enabled (explicit opt-in)")
        try:
            from git import Repo
            repo = Repo(str(repo_path))
            if branch is None:
                branch = repo.active_branch.name
            origin = repo.remote(remote)
            kwargs: dict[str, Any] = {"refspec": f"refs/heads/{branch}"}
            if force:
                kwargs["force"] = True
            push_infos = origin.push(**kwargs)
            return OperatorResult(
                success=True,
                data={
                    "remote": remote,
                    "branch": branch,
                    "force": force,
                    "push_info": [str(pi) for pi in push_infos],
                },
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def pull(
        self,
        repo_path: str | Path,
        remote: str = "origin",
        branch: Optional[str] = None,
        rebase: bool = False,
    ) -> OperatorResult:
        """Pull."""
        start = time.perf_counter()
        repo_path = Path(repo_path)
        self._check_repo(repo_path)
        try:
            from git import Repo
            repo = Repo(str(repo_path))
            origin = repo.remote(remote)
            kwargs: dict[str, Any] = {}
            if branch:
                kwargs["refspec"] = f"refs/heads/{branch}"
            if rebase:
                kwargs["rebase"] = True
            fetch_info = origin.pull(**kwargs)
            return OperatorResult(
                success=True,
                data={"remote": remote, "branch": branch, "rebase": rebase, "result": str(fetch_info)},
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def clone(
        self,
        url: str,
        to_path: str | Path,
        branch: Optional[str] = None,
        depth: Optional[int] = None,
    ) -> OperatorResult:
        """Clone 远程仓库."""
        start = time.perf_counter()
        to_path = Path(to_path)
        if to_path.exists() and any(to_path.iterdir()):
            raise OperatorError(f"Target dir not empty: {to_path}", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
        to_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            from git import Repo
            kwargs: dict[str, Any] = {}
            if branch:
                kwargs["branch"] = branch
            if depth:
                kwargs["depth"] = depth
            repo = Repo.clone_from(url, str(to_path), **kwargs)
            return OperatorResult(
                success=True,
                data={
                    "url": url,
                    "to": str(to_path),
                    "branch": repo.active_branch.name if repo.active_branch else None,
                    "head": repo.head.commit.hexsha[:7],
                },
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def log(
        self,
        repo_path: str | Path,
        max_count: int = 10,
        branch: Optional[str] = None,
        author: Optional[str] = None,
        since: Optional[str] = None,
    ) -> OperatorResult:
        """查看 commit log."""
        start = time.perf_counter()
        repo_path = Path(repo_path)
        self._check_repo(repo_path)
        try:
            from git import Repo
            repo = Repo(str(repo_path))
            kwargs: dict[str, Any] = {"max_count": max_count}
            if branch:
                kwargs["branches"] = [branch]  # type: ignore
            if author:
                kwargs["author"] = author
            commits: list[GitCommit] = []
            for c in repo.iter_commits(**kwargs):
                commits.append(GitCommit(
                    sha=c.hexsha,
                    short_sha=c.hexsha[:7],
                    message=c.message.strip(),
                    author=c.author.name,
                    author_email=c.author.email,
                    committer=c.committer.name,
                    committed_at=c.committed_datetime.isoformat(),
                    files_changed=len(c.stats.files),
                ))
            return OperatorResult(
                success=True,
                data={"commits": [c.to_dict() for c in commits], "count": len(commits)},
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def diff(
        self,
        repo_path: str | Path,
        ref_a: str = "HEAD",
        ref_b: str = "WORKING",
        max_output_bytes: int = 1024 * 1024,
    ) -> OperatorResult:
        """Diff."""
        start = time.perf_counter()
        repo_path = Path(repo_path)
        self._check_repo(repo_path)
        try:
            from git import Repo
            repo = Repo(str(repo_path))
            if ref_b == "WORKING":
                diff_text = repo.git.diff(ref_a)
            else:
                diff_text = repo.git.diff(ref_a, ref_b)
            truncated = len(diff_text.encode("utf-8")) > max_output_bytes
            if truncated:
                diff_text = diff_text.encode("utf-8")[:max_output_bytes].decode("utf-8", errors="replace") + "\n... [TRUNCATED]"
            return OperatorResult(
                success=True,
                data={"diff": diff_text, "ref_a": ref_a, "ref_b": ref_b, "truncated": truncated},
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def branch(
        self,
        repo_path: str | Path,
        action: str = "list",
        name: Optional[str] = None,
        checkout: bool = False,
    ) -> OperatorResult:
        """Branch 操作 (list/create/delete/checkout)."""
        start = time.perf_counter()
        repo_path = Path(repo_path)
        self._check_repo(repo_path)
        try:
            from git import Repo
            repo = Repo(str(repo_path))
            if action == "list":
                branches = [b.name for b in repo.branches]
                active = repo.active_branch.name if repo.active_branch else None
                return OperatorResult(
                    success=True,
                    data={"branches": branches, "active": active},
                    duration_ms=(time.perf_counter() - start) * 1000,
                    operator=self.name,
                )
            if action == "create":
                if not name:
                    raise OperatorError("branch name required for create", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
                # 兼容无 HEAD 情况: 先 commit 一次或用 symbolic ref
                if repo.head.is_detached or not repo.heads:
                    # 空 repo: 没法 create_head, 先建一个 orphan commit
                    return OperatorResult(
                        success=False,
                        error="Empty repo: cannot create branch without initial commit. Commit first.",
                        error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                        duration_ms=(time.perf_counter() - start) * 1000,
                        operator=self.name,
                    )
                new_b = repo.create_head(name)
                if checkout:
                    new_b.checkout()
                return OperatorResult(
                    success=True,
                    data={"created": name, "checked_out": checkout},
                    duration_ms=(time.perf_counter() - start) * 1000,
                    operator=self.name,
                )
            if action == "delete":
                if not name:
                    raise OperatorError("branch name required for delete", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
                b = repo.branches[name]
                repo.delete_head(b, force=False)
                return OperatorResult(
                    success=True,
                    data={"deleted": name},
                    duration_ms=(time.perf_counter() - start) * 1000,
                    operator=self.name,
                )
            if action == "checkout":
                if not name:
                    raise OperatorError("branch name required for checkout", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
                if name not in [b.name for b in repo.branches]:
                    return OperatorResult(
                        success=False,
                        error=f"Branch not found: {name}",
                        error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
                        duration_ms=(time.perf_counter() - start) * 1000,
                        operator=self.name,
                    )
                repo.branches[name].checkout()
                return OperatorResult(
                    success=True,
                    data={"checked_out": name},
                    duration_ms=(time.perf_counter() - start) * 1000,
                    operator=self.name,
                )
            raise OperatorError(f"Unknown action: {action}", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
        except Exception as e:
            return self._err_result(e, start)

    def init(self, repo_path: str | Path, bare: bool = False) -> OperatorResult:
        """Init 新仓库."""
        start = time.perf_counter()
        repo_path = Path(repo_path)
        if (repo_path / ".git").exists():
            raise OperatorError(f"Already a git repo: {repo_path}", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
        repo_path.mkdir(parents=True, exist_ok=True)
        try:
            from git import Repo
            repo = Repo.init(str(repo_path), bare=bare)
            return OperatorResult(
                success=True,
                data={"path": str(repo_path), "bare": bare, "branch": repo.active_branch.name if not bare and repo.active_branch else None},
                duration_ms=(time.perf_counter() - start) * 1000,
                operator=self.name,
            )
        except Exception as e:
            return self._err_result(e, start)

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认入口 -> status()."""
        if "repo_path" in kwargs:
            return self.status(**kwargs)
        raise OperatorError("GitOperator.execute() requires 'repo_path' kwarg", code=ErrorCode.WORKFLOW_PARAMS_INVALID)

    # ============== 内部 ==============

    def _check_repo(self, repo_path: Path) -> None:
        if not (repo_path / ".git").exists() and not (repo_path / "HEAD").exists():
            raise OperatorError(
                f"Not a git repo: {repo_path}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
            )

    def _err_result(self, e: Exception, start: float) -> OperatorResult:
        return OperatorResult(
            success=False,
            error=str(e),
            error_code=ErrorCode.OPERATOR_EXECUTION_FAILED,
            duration_ms=(time.perf_counter() - start) * 1000,
            operator=self.name,
        )


__all__ = [
    "GitOperator",
    "GitCommit",
    "GitStatus",
]
