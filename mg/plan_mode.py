"""MG Plan Mode (W2 D4).

特性 (国际第一梯队标准, 跟 Claude Code Plan Mode 一样):
    - 执行前先生成 plan (steps + params + risk + ETA)
    - 风险评估: SAFE / LOW / MEDIUM / HIGH / CRITICAL
    - 用户确认: APPROVE / REJECT / MODIFY
    - 自动审批: 低风险操作可配置为 auto-approve
    - Plan 持久化: SQLite (审计 + replay)
    - Dry-run 模式: 模拟执行不真改
    - 与 Hooks 集成: PRE_TOOL 触发 plan check

设计原则:
    - plan 是个 declarative object (steps list)
    - 每 step: {operator, params, description, risk, eta_sec}
    - 生成器: LLM 模式 (TODO: 未来) + 模板模式 (现在, 静态规则)
    - 审批结果写 DB (audit)
    - 不强制 (可关掉)

用法:
    from mg.plan_mode import Plan, PlanStep, PlanMode, RiskLevel
    pm = PlanMode()
    plan = pm.create_plan([
        PlanStep(operator="shell", params={"command": ["ls"]}, description="列出文件", risk=RiskLevel.SAFE)
    ])
    decision = pm.review(plan)  # human/manual
    if decision == "approve":
        pm.execute(plan)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import OperatorResult
from mg.utils.logger import get_logger

log = get_logger("mg.plan_mode")


class RiskLevel(str, Enum):
    """操作风险等级."""
    SAFE = "safe"           # 只读 / 无副作用
    LOW = "low"             # 可逆 / 创建文件
    MEDIUM = "medium"       # 改文件 / 移动文件
    HIGH = "high"           # 删除 / 改全局配置
    CRITICAL = "critical"   # 不可逆 / 危险操作 (rm -rf, format, ...)


class Decision(str, Enum):
    """审批决定."""
    APPROVE = "approve"
    REJECT = "reject"
    MODIFY = "modify"
    PENDING = "pending"


@dataclass
class PlanStep:
    """计划的一个步骤."""
    operator: str
    params: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    risk: RiskLevel = RiskLevel.SAFE
    eta_sec: float = 0.0
    reversible: bool = True
    requires_approval: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "operator": self.operator,
            "params": self.params,
            "description": self.description,
            "risk": self.risk.value,
            "eta_sec": self.eta_sec,
            "reversible": self.reversible,
            "requires_approval": self.requires_approval,
        }


@dataclass
class Plan:
    """一个执行计划."""
    id: str
    name: str
    steps: list[PlanStep]
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    description: str = ""
    auto_approve: bool = False  # True = 全自动, False = 等用户确认
    decision: Decision = Decision.PENDING
    decided_at: Optional[str] = None
    decided_by: str = ""  # "user" / "auto" / "policy"
    decision_reason: str = ""
    execution_log: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "steps": [s.to_dict() for s in self.steps],
            "step_count": len(self.steps),
            "max_risk": max((s.risk.value for s in self.steps), default="safe"),
            "total_eta_sec": sum(s.eta_sec for s in self.steps),
            "created_at": self.created_at,
            "decision": self.decision.value,
            "decided_at": self.decided_at,
            "decided_by": self.decided_by,
            "decision_reason": self.decision_reason,
        }


# ============================================================
# 风险评估规则
# ============================================================


_RISK_PATTERNS: list[tuple[str, str, RiskLevel, bool]] = [
    # (operator_pattern, params_match, risk, reversible)
    (r"shell", r"rm\s+-rf", RiskLevel.CRITICAL, False),
    (r"shell", r"format\s+[a-z]:", RiskLevel.CRITICAL, False),
    (r"shell", r"del\s+/[sq]", RiskLevel.HIGH, False),
    (r"shell", r"shutdown", RiskLevel.CRITICAL, False),
    (r"shell", r"mkfs", RiskLevel.CRITICAL, False),
    (r"shell", r"dd\s+if=", RiskLevel.CRITICAL, False),
    (r"shell", r"reg\s+delete", RiskLevel.HIGH, False),
    (r"shell", r"net\s+user", RiskLevel.HIGH, False),
    (r"file", r"delete", RiskLevel.MEDIUM, True),
    (r"file", r"write", RiskLevel.MEDIUM, True),
    (r"file", r"move", RiskLevel.MEDIUM, True),
    (r"file", r"read", RiskLevel.SAFE, True),
    (r"git", r"push", RiskLevel.MEDIUM, True),
    (r"git", r"reset\s+--hard", RiskLevel.HIGH, True),
    (r"git", r"push\s+.*--force", RiskLevel.HIGH, True),
    (r"process", r"kill", RiskLevel.MEDIUM, True),
    (r"websearch", r"", RiskLevel.SAFE, True),
    (r"llm", r"", RiskLevel.SAFE, True),
    (r"", r"", RiskLevel.SAFE, True),  # 默认 SAFE
]


def _assess_risk(operator: str, params: dict[str, Any]) -> tuple[RiskLevel, bool, bool]:
    """评估操作风险 + 可逆性 + 是否需要审批.

    Returns:
        (risk_level, reversible, requires_approval)
    """
    import re
    op = operator.lower()
    # 把 params 各种类型都拼成 string (list 用空格 join, 其他用 str)
    parts: list[str] = [json.dumps(params, ensure_ascii=False)]
    for v in params.values():
        if isinstance(v, list):
            parts.append(" ".join(str(x) for x in v))
        else:
            parts.append(str(v))
    params_str = " ".join(parts)
    for op_pat, params_pat, risk, reversible in _RISK_PATTERNS:
        if op_pat and not re.search(op_pat, op):
            continue
        if params_pat and not re.search(params_pat, params_str, re.IGNORECASE):
            continue
        # 匹配 - 检查是否需要审批
        requires_approval = risk in (RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL)
        return risk, reversible, requires_approval
    return RiskLevel.SAFE, True, False


# ============================================================
# PlanMode
# ============================================================


@dataclass
class PlanMode:
    """Plan Mode 管理器 (W2 D4)."""

    name = "plan_mode"
    description = "Plan Mode (执行前规划 + 风险评估 + 用户确认)"
    version = "1.0.0"

    # 配置
    auto_approve_levels: list[str] = field(default_factory=lambda: ["safe"])  # 自动批准 SAFE
    persist_db: Optional[Path] = None
    dry_run: bool = False
    require_approval_for_reversible: bool = False  # 可逆操作也要确认

    def __post_init__(self) -> None:
        if self.persist_db is None:
            from mg import OUTPUTS_DIR
            self.persist_db = OUTPUTS_DIR / "plan_mode.sqlite"
        self.persist_db = Path(self.persist_db)
        self.persist_db.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    # ============== 公开 API ==============

    def create_plan(
        self,
        steps: list[PlanStep],
        name: str = "",
        description: str = "",
    ) -> Plan:
        """创建 plan (含风险自动评估)."""
        # 自动评估每个 step
        for step in steps:
            risk, reversible, requires = _assess_risk(step.operator, step.params)
            step.risk = risk
            step.reversible = reversible
            if requires:
                step.requires_approval = True
        # 是否自动批准
        max_risk = max((s.risk for s in steps), default=RiskLevel.SAFE, key=lambda r: _risk_order(r))
        auto = max_risk.value in self.auto_approve_levels
        plan = Plan(
            id=str(uuid.uuid4())[:8],
            name=name or f"plan-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            steps=steps,
            description=description,
            auto_approve=auto,
            decision=Decision.APPROVE if auto else Decision.PENDING,
            decided_at=datetime.now().isoformat() if auto else None,
            decided_by="auto" if auto else "",
            decision_reason=f"auto-approved (max risk={max_risk.value})" if auto else "",
        )
        self._save_plan(plan)
        log.info(f"Plan created: {plan.id} name={plan.name} steps={len(steps)} max_risk={max_risk.value} auto={auto}")
        return plan

    def review(self, plan_id: str) -> dict[str, Any]:
        """获取 plan 详情 (供人审批)."""
        plan = self._load_plan(plan_id)
        if plan is None:
            return {"error": f"Plan not found: {plan_id}"}
        return plan.to_dict()

    def decide(
        self,
        plan_id: str,
        decision: str,
        decided_by: str = "user",
        reason: str = "",
    ) -> OperatorResult:
        """用户决策."""
        plan = self._load_plan(plan_id)
        if plan is None:
            return OperatorResult(
                success=False,
                error=f"Plan not found: {plan_id}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
            )
        try:
            d = Decision(decision)
        except ValueError:
            return OperatorResult(
                success=False,
                error=f"Invalid decision: {decision}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
            )
        plan.decision = d
        plan.decided_at = datetime.now().isoformat()
        plan.decided_by = decided_by
        plan.decision_reason = reason
        self._save_plan(plan)
        return OperatorResult(
            success=True,
            data=plan.to_dict(),
            operator=self.name,
        )

    def execute(
        self,
        plan_id: str,
        force: bool = False,
    ) -> OperatorResult:
        """执行 plan (需已 approve)."""
        plan = self._load_plan(plan_id)
        if plan is None:
            return OperatorResult(
                success=False,
                error=f"Plan not found: {plan_id}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
            )
        if plan.decision != Decision.APPROVE and not force:
            return OperatorResult(
                success=False,
                error=f"Plan not approved: decision={plan.decision.value}",
                error_code=ErrorCode.WORKFLOW_PARAMS_INVALID,
            )
        # 实际执行 (mock 模式)
        from mg.operators import register_all
        ops = register_all()
        results: list[dict[str, Any]] = []
        for i, step in enumerate(plan.steps):
            entry: dict[str, Any] = {
                "step": i,
                "operator": step.operator,
                "dry_run": self.dry_run,
            }
            try:
                if self.dry_run:
                    entry["result"] = "DRY-RUN (skipped)"
                    entry["success"] = True
                else:
                    op_class = ops.get(step.operator)
                    if op_class is None:
                        raise OperatorError(
                            f"Operator not found: {step.operator}",
                            code=ErrorCode.OPERATOR_NOT_REGISTERED,
                        )
                    op = op_class()
                    method = getattr(op, "execute", None)
                    if method is None:
                        raise OperatorError(
                            f"Operator {step.operator} has no execute()",
                            code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                        )
                    r = method(**step.params)
                    entry["result"] = r.to_dict() if hasattr(r, "to_dict") else r.data
                    entry["success"] = r.success
                    entry["error"] = r.error if not r.success else None
            except Exception as e:
                entry["success"] = False
                entry["error"] = str(e)
                plan.execution_log.append(entry)
                self._save_plan(plan)
                return OperatorResult(
                    success=False,
                    error=f"Step {i} failed: {e}",
                    error_code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    data=plan.to_dict(),
                    operator=self.name,
                )
            plan.execution_log.append(entry)
            results.append(entry)
        self._save_plan(plan)
        return OperatorResult(
            success=all(r["success"] for r in results),
            data={"plan_id": plan.id, "step_count": len(plan.steps), "results": results},
            operator=self.name,
        )

    def list_plans(
        self,
        decision: Optional[str] = None,
        limit: int = 50,
    ) -> OperatorResult:
        """列出 plans."""
        try:
            d_filter = Decision(decision) if decision else None
        except ValueError:
            d_filter = None
        try:
            with sqlite3.connect(str(self.persist_db), timeout=5.0) as conn:
                if d_filter:
                    rows = conn.execute(
                        "SELECT id, name, decision, created_at FROM plans WHERE decision = ? ORDER BY created_at DESC LIMIT ?",
                        (d_filter.value, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT id, name, decision, created_at FROM plans ORDER BY created_at DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
            return OperatorResult(
                success=True,
                data={"plans": [{"id": r[0], "name": r[1], "decision": r[2], "created_at": r[3]} for r in rows]},
                operator=self.name,
            )
        except Exception as e:
            return OperatorResult(
                success=False,
                error=f"List plans failed: {e}",
                error_code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                operator=self.name,
            )

    def assess(self, operator: str, params: dict[str, Any]) -> dict[str, Any]:
        """纯风险评估 (无 plan 创建)."""
        risk, reversible, requires = _assess_risk(operator, params)
        return {
            "operator": operator,
            "risk": risk.value,
            "reversible": reversible,
            "requires_approval": requires,
        }

    # ============== 内部 ==============

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.persist_db), timeout=5.0) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS plans (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    steps_json TEXT NOT NULL,
                    auto_approve INTEGER NOT NULL DEFAULT 0,
                    decision TEXT NOT NULL,
                    decided_at TEXT,
                    decided_by TEXT,
                    decision_reason TEXT,
                    execution_log_json TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            conn.commit()

    def _save_plan(self, plan: Plan) -> None:
        try:
            with sqlite3.connect(str(self.persist_db), timeout=5.0) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO plans
                    (id, name, description, steps_json, auto_approve, decision,
                     decided_at, decided_by, decision_reason, execution_log_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    plan.id, plan.name, plan.description,
                    json.dumps([s.to_dict() for s in plan.steps], ensure_ascii=False),
                    1 if plan.auto_approve else 0,
                    plan.decision.value,
                    plan.decided_at, plan.decided_by, plan.decision_reason,
                    json.dumps(plan.execution_log, ensure_ascii=False),
                    plan.created_at,
                ))
                conn.commit()
        except Exception as e:
            log.warning(f"Save plan failed: {e}")

    def _load_plan(self, plan_id: str) -> Optional[Plan]:
        try:
            with sqlite3.connect(str(self.persist_db), timeout=5.0) as conn:
                row = conn.execute("""
                    SELECT id, name, description, steps_json, auto_approve, decision,
                           decided_at, decided_by, decision_reason, execution_log_json, created_at
                    FROM plans WHERE id = ?
                """, (plan_id,)).fetchone()
            if row is None:
                return None
            steps_data = json.loads(row[3])
            steps = [
                PlanStep(
                    operator=s["operator"], params=s.get("params", {}),
                    description=s.get("description", ""),
                    risk=RiskLevel(s.get("risk", "safe")),
                    eta_sec=s.get("eta_sec", 0.0),
                    reversible=s.get("reversible", True),
                    requires_approval=s.get("requires_approval", True),
                )
                for s in steps_data
            ]
            return Plan(
                id=row[0], name=row[1], description=row[2] or "", steps=steps,
                auto_approve=bool(row[4]),
                decision=Decision(row[5]),
                decided_at=row[6], decided_by=row[7] or "", decision_reason=row[8] or "",
                execution_log=json.loads(row[9] or "[]"),
                created_at=row[10],
            )
        except Exception as e:
            log.warning(f"Load plan failed: {e}")
            return None


def _risk_order(r: RiskLevel) -> int:
    return {
        RiskLevel.SAFE: 0, RiskLevel.LOW: 1, RiskLevel.MEDIUM: 2, RiskLevel.HIGH: 3, RiskLevel.CRITICAL: 4,
    }.get(r, 0)


__all__ = [
    "PlanMode",
    "Plan",
    "PlanStep",
    "RiskLevel",
    "Decision",
    "assess_risk" if False else "_assess_risk",
]
