"""DuplicateFinderWorkflow - 重复文件查找 (hash)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class DuplicateFinderInput(BaseModel):
    directory: str = Field(description="目标目录")
    recursive: bool = Field(default=True)
    min_size: int = Field(default=1, description="最小文件大小 (bytes)")
    algo: str = Field(default="md5", description="md5/sha1/sha256/blake2b")


class DuplicateGroup(BaseModel):
    hash: str
    size: int
    files: list[str]


class DuplicateFinderOutput(BaseModel):
    directory: str
    total_files: int
    duplicate_groups: int
    wasted_bytes: int
    groups: list[dict[str, Any]]


class DuplicateFinderWorkflow(BaseWorkflow):
    name = "duplicate_finder"
    description = "重复文件查找 (hash 比对)"
    version = "1.0.0"
    category = "data"
    max_duration = 600.0

    def define_steps(self) -> list[WorkflowStep]:
        def hash_func(algo: str):
            return {
                "md5": hashlib.md5,
                "sha1": hashlib.sha1,
                "sha256": hashlib.sha256,
                "blake2b": hashlib.blake2b,
            }.get(algo, hashlib.md5)

        def scan(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            d = Path(inputs["directory"])
            if not d.exists() or not d.is_dir():
                raise OperatorError(
                    f"Directory not found: {d}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            files: list[tuple[Path, int]] = []
            glob = d.rglob("*") if inputs["recursive"] else d.iterdir()
            for f in glob:
                if f.is_file():
                    try:
                        size = f.stat().st_size
                        if size >= inputs["min_size"]:
                            files.append((f, size))
                    except Exception:
                        continue
            return {"files": files, "d": d}

        def compute_hashes(
            ctx: WorkflowContext,
            scan: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            h = hash_func(inputs["algo"])()
            hash_map: dict[str, list[Path]] = {}
            size_map: dict[str, int] = {}
            for f, size in scan["files"]:
                try:
                    h_obj = hash_func(inputs["algo"])()
                    with open(f, "rb") as fp:
                        while True:
                            chunk = fp.read(65536)
                            if not chunk:
                                break
                            h_obj.update(chunk)
                    h_hex = h_obj.hexdigest()
                    hash_map.setdefault(h_hex, []).append(f)
                    size_map[h_hex] = size
                except Exception:
                    continue
            return {"hash_map": hash_map, "size_map": size_map}

        def build_groups(
            ctx: WorkflowContext,
            compute_hashes: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            hash_map = compute_hashes["hash_map"]
            size_map = compute_hashes["size_map"]
            groups: list[dict[str, Any]] = []
            wasted = 0
            for h_hex, files in hash_map.items():
                if len(files) > 1:
                    wasted += size_map[h_hex] * (len(files) - 1)
                    groups.append({
                        "hash": h_hex,
                        "size": size_map[h_hex],
                        "files": [str(f) for f in files],
                        "count": len(files),
                    })
            return {"groups": groups, "wasted": wasted, "total_files": sum(len(v) for v in hash_map.values())}

        def format_output(
            ctx: WorkflowContext,
            scan: dict[str, Any],
            build_groups: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "directory": inputs["directory"],
                "total_files": build_groups["total_files"],
                "duplicate_groups": len(build_groups["groups"]),
                "wasted_bytes": build_groups["wasted"],
                "groups": build_groups["groups"],
            }

        return [
            WorkflowStep(name="scan", action=scan),
            WorkflowStep(name="compute_hashes", action=compute_hashes, depends_on=["scan"]),
            WorkflowStep(name="build_groups", action=build_groups, depends_on=["compute_hashes"]),
            WorkflowStep(name="format_output", action=format_output, depends_on=["scan", "build_groups"]),
        ]


__all__ = ["DuplicateFinderWorkflow", "DuplicateFinderInput", "DuplicateFinderOutput"]
