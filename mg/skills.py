"""MG Skill System (W3 D2).

跟 Claude Skills / Cursor Rules / MiniMax Skills 概念一致.

Skill = 用户可定义的"可复用工作流单元"
    - 名字 (自然语言触发, e.g. "review-pr")
    - 描述 (给 LLM 看, 决定何时触发)
    - 触发条件 (自动匹配 query 关键词)
    - 执行体 (operator 序列 或 Python 代码)
    - 输入/输出 schema

存储:
    - JSON 格式 (人类可读 + 可分享)
    - 内置 skills: mg/skills/builtin/
    - 用户 skills: data/skills/
    - 项目 skills: .mg/skills/

加载顺序: builtin -> project -> user (后覆盖前)

人类用户习惯:
    - "review-pr" -> 自动跑 git 提 PR 前的代码审查
    - "weekly-report" -> 周报生成
    - "fix-imports" -> 自动修 import
    - "test-coverage" -> 跑测试 + 报告覆盖率
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import importlib.util
import json
import re
import sqlite3
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

log = get_logger("mg.skills")


class SkillType(str, Enum):
    """Skill 类型."""
    WORKFLOW = "workflow"   # operator 序列
    PYTHON = "python"       # 嵌入式 Python 函数
    SHELL = "shell"         # shell 脚本
    LLM = "llm"             # LLM prompt 模板


@dataclass
class Skill:
    """一个 Skill."""
    id: str
    name: str
    description: str
    skill_type: SkillType
    triggers: list[str] = field(default_factory=list)  # 关键词
    body: str = ""  # workflow JSON / python code / shell / prompt
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_schema: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    source: str = "builtin"  # builtin / user / project
    author: str = ""
    version: str = "1.0.0"
    tags: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    run_count: int = 0
    last_run: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "skill_type": self.skill_type.value,
            "triggers": self.triggers,
            "enabled": self.enabled,
            "source": self.source,
            "author": self.author,
            "version": self.version,
            "tags": self.tags,
            "created_at": self.created_at,
            "run_count": self.run_count,
            "last_run": self.last_run,
        }

    def matches(self, query: str) -> bool:
        """检查 query 是否触发这个 skill."""
        if not self.enabled or not self.triggers:
            return False
        query_lower = query.lower()
        for trigger in self.triggers:
            if trigger.lower() in query_lower:
                return True
        return False


# ============================================================
# SkillRegistry
# ============================================================


@dataclass
class SkillRegistry:
    """Skill 注册表."""

    skills_dir: Optional[Path] = None
    _skills: dict[str, Skill] = field(default_factory=dict)
    _builtin_loaded: bool = False

    def __post_init__(self) -> None:
        if self.skills_dir is None:
            from mg import DATA_DIR
            self.skills_dir = DATA_DIR / "skills"
        self.skills_dir = Path(self.skills_dir)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        # 加载内置 skills
        self._load_builtin()
        # 加载用户 skills
        self._load_user()

    def _load_builtin(self) -> None:
        """加载内置 skills (mg/skills/builtin/*.json)."""
        builtin_dir = Path(__file__).parent / "skills" / "builtin"
        if not builtin_dir.exists():
            return
        for f in builtin_dir.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                skill = self._from_dict(data, source="builtin")
                self._skills[skill.id] = skill
                log.debug(f"Loaded builtin skill: {skill.name}")
            except Exception as e:
                log.warning(f"Failed to load builtin skill {f}: {e}")
        self._builtin_loaded = True

    def _load_user(self) -> None:
        """加载用户 skills (data/skills/*.json)."""
        for f in self.skills_dir.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                skill = self._from_dict(data, source="user")
                # 用户覆盖内置
                self._skills[skill.id] = skill
            except Exception as e:
                log.warning(f"Failed to load user skill {f}: {e}")

    def _from_dict(self, data: dict[str, Any], source: str = "user") -> Skill:
        return Skill(
            id=data.get("id") or str(uuid.uuid4())[:8],
            name=data["name"],
            description=data.get("description", ""),
            skill_type=SkillType(data.get("skill_type", "workflow")),
            triggers=data.get("triggers", []),
            body=data.get("body", ""),
            input_schema=data.get("input_schema", {}),
            output_schema=data.get("output_schema", {}),
            enabled=data.get("enabled", True),
            source=source,
            author=data.get("author", ""),
            version=data.get("version", "1.0.0"),
            tags=data.get("tags", []),
        )

    # ============== 公开 API ==============

    def register(self, skill: Skill) -> None:
        """注册 skill."""
        self._skills[skill.id] = skill
        if skill.source == "user":
            self._save(skill)

    def add(
        self,
        name: str,
        description: str,
        skill_type: str = "workflow",
        triggers: Optional[list[str]] = None,
        body: str = "",
        input_schema: Optional[dict[str, Any]] = None,
        output_schema: Optional[dict[str, Any]] = None,
        tags: Optional[list[str]] = None,
        author: str = "user",
    ) -> Skill:
        """添加新 skill."""
        if any(s.name == name for s in self._skills.values()):
            raise OperatorError(f"Skill name already exists: {name}", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
        skill = Skill(
            id=str(uuid.uuid4())[:8],
            name=name,
            description=description,
            skill_type=SkillType(skill_type),
            triggers=triggers or [],
            body=body,
            input_schema=input_schema or {},
            output_schema=output_schema or {},
            tags=tags or [],
            author=author,
            source="user",
        )
        self.register(skill)
        log.info(f"Added skill: {name} (id={skill.id}, type={skill_type})")
        return skill

    def remove(self, skill_id_or_name: str) -> bool:
        """删除 skill."""
        skill = self._find(skill_id_or_name)
        if skill is None:
            return False
        if skill.source == "builtin":
            log.warning(f"Cannot remove builtin skill: {skill.name}")
            return False
        del self._skills[skill.id]
        # 删文件
        path = self.skills_dir / f"{skill.id}.json"
        if path.exists():
            path.unlink()
        return True

    def get(self, skill_id_or_name: str) -> Optional[Skill]:
        return self._find(skill_id_or_name)

    def list(
        self,
        skill_type: Optional[str] = None,
        tag: Optional[str] = None,
        enabled_only: bool = True,
    ) -> list[Skill]:
        """列出 skills."""
        out = list(self._skills.values())
        if skill_type:
            out = [s for s in out if s.skill_type.value == skill_type]
        if tag:
            out = [s for s in out if tag in s.tags]
        if enabled_only:
            out = [s for s in out if s.enabled]
        return out

    def find_matching(self, query: str, limit: int = 5) -> list[Skill]:
        """按 query 找匹配 skill (用于 LLM 自动选择)."""
        scored: list[tuple[float, Skill]] = []
        for s in self._skills.values():
            if not s.enabled:
                continue
            score = 0.0
            query_lower = query.lower()
            for trigger in s.triggers:
                if trigger.lower() in query_lower:
                    score += 1.0
            if s.name.lower() in query_lower:
                score += 0.5
            if s.tags:
                for tag in s.tags:
                    if tag.lower() in query_lower:
                        score += 0.3
            if score > 0:
                scored.append((score, s))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [s for _, s in scored[:limit]]

    def record_run(self, skill_id: str) -> None:
        """记录一次运行."""
        if skill_id in self._skills:
            self._skills[skill_id].run_count += 1
            self._skills[skill_id].last_run = datetime.now().isoformat()
            if self._skills[skill_id].source == "user":
                self._save(self._skills[skill_id])

    def save(self, skill: Skill) -> None:
        """保存到文件."""
        self._save(skill)

    def _save(self, skill: Skill) -> None:
        path = self.skills_dir / f"{skill.id}.json"
        data = skill.to_dict()
        data["body"] = skill.body
        data["input_schema"] = skill.input_schema
        data["output_schema"] = skill.output_schema
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _find(self, skill_id_or_name: str) -> Optional[Skill]:
        if skill_id_or_name in self._skills:
            return self._skills[skill_id_or_name]
        for s in self._skills.values():
            if s.name == skill_id_or_name:
                return s
        return None


# ============================================================
# SkillRunner
# ============================================================


@dataclass
class SkillRunner:
    """Skill 执行器."""

    registry: SkillRegistry

    def run(
        self,
        skill_id_or_name: str,
        input_data: Optional[dict[str, Any]] = None,
        context: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """执行一个 skill."""
        skill = self.registry.get(skill_id_or_name)
        if skill is None:
            return {"success": False, "error": f"Skill not found: {skill_id_or_name}"}
        if not skill.enabled:
            return {"success": False, "error": f"Skill disabled: {skill.name}"}
        input_data = input_data or {}
        context = context or {}
        start = time.perf_counter()
        try:
            if skill.skill_type == SkillType.WORKFLOW:
                result = self._run_workflow(skill, input_data, context)
            elif skill.skill_type == SkillType.PYTHON:
                result = self._run_python(skill, input_data, context)
            elif skill.skill_type == SkillType.SHELL:
                result = self._run_shell(skill, input_data, context)
            elif skill.skill_type == SkillType.LLM:
                result = self._run_llm(skill, input_data, context)
            else:
                return {"success": False, "error": f"Unknown skill type: {skill.skill_type}"}
            self.registry.record_run(skill.id)
            result["duration_ms"] = (time.perf_counter() - start) * 1000
            return result
        except Exception as e:
            return {
                "success": False,
                "error": f"{type(e).__name__}: {e}",
                "duration_ms": (time.perf_counter() - start) * 1000,
            }

    def _run_workflow(
        self, skill: Skill, input_data: dict[str, Any], context: dict[str, Any]
    ) -> dict[str, Any]:
        """执行 workflow skill (body 是 operator 序列 JSON)."""
        try:
            steps = json.loads(skill.body) if isinstance(skill.body, str) else skill.body
        except json.JSONDecodeError as e:
            return {"success": False, "error": f"Invalid workflow JSON: {e}"}
        from mg.operators import register_all
        ops = register_all()
        results = []
        for i, step in enumerate(steps):
            op_name = step.get("operator", "")
            args = step.get("args", {})
            if op_name not in ops:
                results.append({"step": i, "success": False, "error": f"Operator not found: {op_name}"})
                continue
            try:
                op = ops[op_name]()
                method = getattr(op, "execute", None)
                r = method(**args) if method else None
                if r is not None:
                    results.append({
                        "step": i,
                        "operator": op_name,
                        "success": r.success,
                        "data": r.data if hasattr(r, "data") else None,
                        "error": r.error if not r.success else None,
                    })
            except Exception as e:
                results.append({"step": i, "operator": op_name, "success": False, "error": str(e)})
        success = all(r.get("success", False) for r in results)
        return {"success": success, "data": {"results": results}}

    def _run_python(
        self, skill: Skill, input_data: dict[str, Any], context: dict[str, Any]
    ) -> dict[str, Any]:
        """执行 python skill (body 是 Python code)."""
        # 简化: 把 input_data + context + 'output' 暴露, 执行 body, 读 output
        scope: dict[str, Any] = {"input": input_data, "context": context, "output": None}
        # skill body 是用户定义的本地 Python 代码, 故意用 exec 执行
        # 安全: 仅在本地受信任环境运行, 不暴露网络
        exec(skill.body, scope)  # nosec - B102
        return {"success": True, "data": scope.get("output")}

    def _run_shell(
        self, skill: Skill, input_data: dict[str, Any], context: dict[str, Any]
    ) -> dict[str, Any]:
        """执行 shell skill (body 是 shell 命令)."""
        from mg.operators import ShellOperator
        op = ShellOperator()
        r = op.run(command=skill.body.split() if isinstance(skill.body, str) else skill.body)
        return {
            "success": r.success,
            "data": {"stdout": r.data.get("stdout", "") if r.data else "", "stderr": r.data.get("stderr", "") if r.data else ""},
            "error": r.error if not r.success else None,
        }

    def _run_llm(
        self, skill: Skill, input_data: dict[str, Any], context: dict[str, Any]
    ) -> dict[str, Any]:
        """执行 LLM skill (body 是 prompt 模板)."""
        # 简化: 用 prompt 模板填充 input_data
        try:
            prompt = skill.body.format(**input_data)
        except KeyError as e:
            return {"success": False, "error": f"Missing input: {e}"}
        # 调 LLM
        try:
            from mg.core.llm_provider import get_default_provider
            provider = get_default_provider()
            from mg.core.types import LLMRequest
            req = LLMRequest(prompt=prompt, max_tokens=1000)
            resp = provider.generate(req)
            return {"success": True, "data": resp.text}
        except Exception as e:
            return {"success": False, "error": f"LLM call failed: {e}"}


# ============================================================
# 全局实例
# ============================================================

_default_registry: Optional[SkillRegistry] = None


def get_registry() -> SkillRegistry:
    """获取默认 registry."""
    global _default_registry
    if _default_registry is None:
        _default_registry = SkillRegistry()
    return _default_registry


__all__ = [
    "Skill",
    "SkillType",
    "SkillRegistry",
    "SkillRunner",
    "get_registry",
]
