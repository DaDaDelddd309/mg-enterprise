"""
W21: 跨项目 Hook 链.
- Repo Registry: project_name -> path mapping
- Dependency Graph: project A -> [B, C] (被依赖)
- Cross-Hook: A commit -> 触发 B/C CI
- 跨项目 dashboard 升级 (含依赖关系)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class EdgeKind(str, Enum):
    """依赖边类型."""
    IMPORT = "import"      # A 依赖 B (B 是 lib)
    API = "api"            # A 调 B 的 API
    DATA = "data"          # A 读 B 的数据
    DEPLOY = "deploy"      # A 部署后触发 B


@dataclass
class Repo:
    """单个 repo."""
    name: str
    path: Path
    tags: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)  # 该 repo 依赖的
    reverse_deps: list[str] = field(default_factory=list)  # 反向 (谁依赖该 repo)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": str(self.path),
            "tags": self.tags,
            "depends_on": self.depends_on,
            "reverse_deps": self.reverse_deps,
        }


@dataclass
class HookEvent:
    """Hook 事件."""
    source: str  # 触发的 repo
    edge_kind: EdgeKind
    targets: list[str]  # 受影响的 repo
    timestamp_ms: int = 0
    reason: str = ""
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "edge_kind": self.edge_kind.value,
            "targets": self.targets,
            "timestamp_ms": self.timestamp_ms,
            "reason": self.reason,
            "payload": self.payload,
        }


class RepoRegistry:
    """Repo 注册表 - project_name -> Repo."""

    def __init__(self) -> None:
        self.repos: dict[str, Repo] = {}

    def register(
        self, name: str, path: Path | str, tags: list[str] | None = None,
        depends_on: list[str] | None = None,
    ) -> Repo:
        r = Repo(
            name=name, path=Path(path),
            tags=tags or [],
            depends_on=depends_on or [],
        )
        self.repos[name] = r
        # 同步 reverse_deps
        for dep in r.depends_on:
            if dep in self.repos:
                if name not in self.repos[dep].reverse_deps:
                    self.repos[dep].reverse_deps.append(name)
        return r

    def get(self, name: str) -> Repo | None:
        return self.repos.get(name)

    def all(self) -> list[Repo]:
        return list(self.repos.values())

    def remove(self, name: str) -> bool:
        if name not in self.repos:
            return False
        r = self.repos[name]
        # 清理 reverse_deps
        for dep in r.depends_on:
            if dep in self.repos and name in self.repos[dep].reverse_deps:
                self.repos[dep].reverse_deps.remove(name)
        del self.repos[name]
        return True

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {n: r.to_dict() for n, r in self.repos.items()}
        path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def load(self, path: Path) -> bool:
        if not path.exists():
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return False
        self.repos.clear()
        for n, d in data.items():
            self.repos[n] = Repo(
                name=d["name"],
                path=Path(d["path"]),
                tags=d.get("tags", []),
                depends_on=d.get("depends_on", []),
                reverse_deps=d.get("reverse_deps", []),
            )
        return True


class DepGraph:
    """依赖图 - 拓扑排序 + 环检测."""

    def __init__(self, registry: RepoRegistry) -> None:
        self.reg = registry

    def topo_sort(self) -> list[str]:
        """拓扑排序 (依赖在前)."""
        visited: set[str] = set()
        order: list[str] = []
        temp_mark: set[str] = set()

        def visit(n: str) -> bool:
            if n in temp_mark:
                return False  # 环
            if n in visited:
                return True
            temp_mark.add(n)
            r = self.reg.get(n)
            if r:
                for dep in r.depends_on:
                    if dep in self.reg.repos:
                        if not visit(dep):
                            return False
            temp_mark.remove(n)
            visited.add(n)
            order.append(n)
            return True

        for name in self.reg.repos:
            if not visit(name):
                return []  # 环
        return order

    def has_cycle(self) -> bool:
        return not self.topo_sort()

    def find_cycle(self) -> list[str]:
        """找环路径."""
        white = set(self.reg.repos.keys())
        gray: set[str] = set()
        black: set[str] = set()
        path: list[str] = []

        def dfs(n: str) -> list[str] | None:
            white.discard(n)
            gray.add(n)
            path.append(n)
            r = self.reg.get(n)
            if r:
                for dep in r.depends_on:
                    if dep in gray:
                        # 环: 从 dep 到 n
                        idx = path.index(dep)
                        return path[idx:] + [dep]
                    if dep in white:
                        res = dfs(dep)
                        if res:
                            return res
            path.pop()
            gray.discard(n)
            black.add(n)
            return None

        for n in list(self.reg.repos):
            if n in white:
                res = dfs(n)
                if res:
                    return res
        return []

    def affected(self, source: str, edge_kind: EdgeKind | None = None) -> list[str]:
        """BFS 找所有受影响 (reverse_deps)."""
        if source not in self.reg.repos:
            return []
        seen: set[str] = {source}
        queue: list[str] = [source]
        out: list[str] = []
        while queue:
            cur = queue.pop(0)
            r = self.reg.get(cur)
            if not r:
                continue
            for rev in r.reverse_deps:
                if rev not in seen:
                    seen.add(rev)
                    out.append(rev)
                    queue.append(rev)
        return out


class CrossHook:
    """跨项目 hook 引擎."""

    def __init__(self, registry: RepoRegistry) -> None:
        self.reg = registry
        self.graph = DepGraph(registry)
        self.history: list[HookEvent] = []

    def on_commit(self, source: str, reason: str = "commit", payload: dict | None = None) -> HookEvent:
        """A commit -> 触发 reverse_deps CI."""
        targets = self.graph.affected(source)
        evt = HookEvent(
            source=source,
            edge_kind=EdgeKind.IMPORT,
            targets=targets,
            timestamp_ms=int(time.time() * 1000),
            reason=reason,
            payload=payload or {},
        )
        self.history.append(evt)
        return evt

    def on_deploy(self, source: str, reason: str = "deploy") -> HookEvent:
        """A 部署 -> 触发 deploy 边."""
        targets = self.graph.affected(source)
        evt = HookEvent(
            source=source,
            edge_kind=EdgeKind.DEPLOY,
            targets=targets,
            timestamp_ms=int(time.time() * 1000),
            reason=reason,
        )
        self.history.append(evt)
        return evt

    def recent_events(self, n: int = 10) -> list[HookEvent]:
        return self.history[-n:]

    def events_for(self, repo: str) -> list[HookEvent]:
        return [e for e in self.history if e.source == repo or repo in e.targets]
