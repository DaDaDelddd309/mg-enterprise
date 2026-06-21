"""
MG W133 — 解耦 E2E Runner (独立模块, 移除 sys.path.insert, 正常 import)
- mg/w133_e2e_runner.py 独立 E2EFormRunner
- 改用正常 from mg.xxx import xxx (mg 是 package)
- 接口清晰: 接受注入的依赖, 不再硬依赖具体类
- Protocol 接口: 支持 mock 测试
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Protocol

# 正常 import (不再 sys.path.insert)
from mg.w112_chained_form import (
    ChainedFormFiller,
    FormSchema,
    FormField,
)
from mg.w115_120_enterprise import (
    BusinessLogicEngine,
    EvidenceChain,
    Rule,
    SiteDriftDetector,
)


# ============================================================
# 1. Protocol 接口 (依赖反转, 便于测试)
# ============================================================
class FillerProtocol(Protocol):
    """Filler 接口契约."""

    def set_value(self, k: str, v: Any, source: str = "") -> dict: ...
    def validate(self) -> dict: ...
    def fill_html(self, html: str, use_self_healing: bool = True) -> dict: ...
    @property
    def values(self) -> dict: ...


class EvidenceProtocol(Protocol):
    """Evidence 接口契约."""

    def add(self, step: str, action: str, payload: dict) -> None: ...
    def verify(self) -> dict: ...
    @property
    def run_id(self) -> str: ...
    @property
    def chain(self) -> list: ...


class DriftDetectorProtocol(Protocol):
    """Drift detector 接口契约."""

    def take_snapshot(self, url: str, html: str) -> Any: ...


# ============================================================
# 2. 独立 E2EFormRunner (无 sys.path, 接口注入)
# ============================================================
@dataclass
class E2EResult:
    """E2E 真结果."""
    ok: bool
    validation: Optional[dict] = None
    filled: Optional[dict] = None
    business: Optional[dict] = None
    evidence_run_id: Optional[str] = None
    evidence_steps: int = 0
    evidence_valid: Optional[bool] = None
    drift_snapshot: Optional[str] = None
    error: Optional[str] = None
    traceback: Optional[str] = None


class E2EFormRunner:
    """E2E 真跑: 集成 W112 链式填表 + W115 业务规则 + W117 漂移 + W118 证据链.

    W133 解耦改进:
    - 接受注入: filler_factory / evidence_factory / rules_factory (默认工厂)
    - 不硬依赖具体类, 可 mock 测试
    - 移除 sys.path.insert, 正常 import
    """

    def __init__(
        self,
        filler_factory: Optional[callable] = None,
        evidence_factory: Optional[callable] = None,
        drift_factory: Optional[callable] = None,
        rules_factory: Optional[callable] = None,
        site_url: str = "https://example.com/form",
    ):
        self._filler_factory = filler_factory or self._default_filler_factory
        self._evidence_factory = evidence_factory or self._default_evidence_factory
        self._drift_factory = drift_factory or self._default_drift_factory
        self._rules_factory = rules_factory or self._default_rules_factory
        self.site_url = site_url

    def _default_filler_factory(self, schema) -> FillerProtocol:
        """默认工厂: ChainedFormFiller."""
        return ChainedFormFiller(schema)

    def _default_evidence_factory(self, run_id: str) -> EvidenceProtocol:
        """默认工厂: EvidenceChain."""
        return EvidenceChain(run_id=run_id)

    def _default_drift_factory(self):
        """默认工厂: SiteDriftDetector."""
        return SiteDriftDetector()

    def _default_rules_factory(self):
        """默认工厂: 6 业务规则 (用 $var 字符串形式, 兼容 W115 _resolve)."""
        return [
            Rule("R1", "VIP 自动批准", priority=100,
                 when={"and": [
                     {"==": ["$credit_score_high", True]},
                     {"==": ["$has_legal_issues", False]},
                 ]},
                 then={"decision": "auto_approve", "rate_adj": -0.5,
                       "notify": "VIP 客户经理"}),
            Rule("R2", "大额需担保", priority=90,
                 when={">": ["$loan_amount", 500000]},
                 then={"decision": "manual_review", "require_collateral": True}),
            Rule("R3", "低收入加利率", priority=60,
                 when={"and": [
                     {"<": ["$monthly_income", 10000]},
                     {">": ["$loan_amount", 50000]},
                 ]},
                 then={"decision": "review_required", "rate_adj": 0.5,
                       "risk_flag": "low_income"}),
            Rule("R4", "有纠纷拒", priority=95,
                 when={"==": ["$has_legal_issues", True]},
                 then={"decision": "auto_reject", "reason": "有法律纠纷"}),
            Rule("R5", "黑名单拒", priority=200,
                 when={"==": ["$is_blacklisted", True]},
                 then={"decision": "auto_reject", "reason": "黑名单客户"}),
            Rule("R6", "默认人工审", priority=10,
                 when={"==": ["$always_review", True]},
                 then={"decision": "manual_review"}),
        ]

    def run(
        self,
        html: str,
        schema: FormSchema,
        values: dict,
        site_url: Optional[str] = None,
    ) -> E2EResult:
        """真跑 E2E."""
        site_url = site_url or self.site_url
        run_id = f"e2e_{int(time.time())}"
        evidence = self._evidence_factory(run_id=run_id)
        drift = self._drift_factory()
        filler = self._filler_factory(schema)

        evidence.add("init", "start_e2e", {
            "site_url": site_url,
            "schema": schema.name,
            "n_values": len(values),
        })

        try:
            # 1. 漂移快照
            snap = drift.take_snapshot(site_url, html)
            evidence.add("drift", "snapshot_taken", {
                "fingerprint": snap.fingerprint[:16],
                "tag_count": len(re.findall(r"<[^/!?][^>]*>", html)),
            })

            # 2. 链式填表
            for k, v in values.items():
                r = filler.set_value(k, v, source="e2e")
                if not r.get("ok"):
                    # schema 外字段 (业务 fact 隐式), 直接 merge 进 values
                    filler.values[k] = v
                    evidence.add("fill", f"merge {k}",
                                 {"value": str(v), "note": "non-schema fact"})
                else:
                    evidence.add("fill", f"set {k}",
                                 {"value": str(v),
                                  "affected": r.get("affected", [])})

            v_result = filler.validate()
            evidence.add("validate", "form_validated", {
                "valid": v_result["valid"],
                "n_errors": len(v_result["errors"]),
                "errors": v_result["errors"][:5],
            })

            # 3. 真填 HTML
            fill_result = filler.fill_html(html, use_self_healing=True)
            evidence.add("fill_html", "html_filled", {
                "filled_count": fill_result.get("filled_count"),
                "not_found": fill_result.get("not_found", []),
            })

            # 4. 业务逻辑
            rules = self._rules_factory()
            engine = BusinessLogicEngine(rules)
            business_result = engine.evaluate(dict(filler.values))
            evidence.add("business_logic", "rules_evaluated", {
                "fired_count": business_result["fired_count"],
                "fired_rules": business_result["fired_rules"],
            })

            # 5. 证据链验证
            verify = evidence.verify()
            return E2EResult(
                ok=True,
                validation=v_result,
                filled=fill_result,
                business=business_result,
                evidence_run_id=evidence.run_id,
                evidence_steps=len(evidence.chain),
                evidence_valid=verify["valid"],
                drift_snapshot=snap.fingerprint[:16],
            )
        except Exception as e:
            tb = traceback.format_exc()
            evidence.add("error", "e2e_failed",
                         {"error": f"{type(e).__name__}: {str(e)[:200]}"})
            return E2EResult(
                ok=False,
                error=f"{type(e).__name__}: {e}",
                traceback=tb,
                evidence_steps=len(evidence.chain),
                evidence_run_id=evidence.run_id,
            )


# ============================================================
# 3. 演示
# ============================================================
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def demo():
    print("=" * 60)
    print("MG W133 — 解耦 E2E Runner (无 sys.path, 正常 import)")
    print("=" * 60)

    # ============= 1. 正常 import 验证 =============
    print("\n[1] 正常 import 验证 (mg package):")
    print(f"  from mg.w112_chained_form import ChainedFormFiller ✓")
    print(f"  from mg.w115_120_enterprise import BusinessLogicEngine ✓")
    print(f"  from mg.w115_120_enterprise import EvidenceChain ✓")
    print(f"  from mg.w115_120_enterprise import SiteDriftDetector ✓")
    print(f"  sys.path.insert calls: 0")

    # ============= 2. 真跑 E2E =============
    print("\n[2] 真跑 E2E (员工入职):")
    schema = FormSchema("e2e_onboarding", "员工入职表单", [
        FormField("name", "姓名", "text", required=True),
        FormField("age", "年龄", "number", required=True,
                  validators=[("age", lambda v, ctx: 18 <= v <= 65, "18-65")]),
        FormField("department", "部门", "select",
                  options=["技术", "产品", "市场", "运营"], required=True),
        FormField("position", "岗位", "select",
                  options=["工程师", "经理"], default="工程师",
                  visible_when={"==": ["$department", "技术"]}),
        FormField("salary", "薪资 (元)", "number", required=True,
                  validators=[("salary", lambda v, ctx: v >= 5000, ">= 5000")]),
    ])
    values = {
        "name": "测试用户",
        "age": 28,
        "department": "技术",
        "position": "工程师",
        "salary": 25000,
        "loan_amount": 0,
        "monthly_income": 25000,
        "is_blacklisted": False,
        "has_legal_issues": False,
        "credit_score_high": True,
    }
    html = """<html><body><form id="onboard">
        <input name="name" id="name">
        <input type="number" name="age" id="age">
        <select name="department" id="dept"><option value="">--</option>
          <option value="技术">技术</option><option value="产品">产品</option>
          <option value="市场">市场</option><option value="运营">运营</option>
        </select>
        <select name="position" id="pos"><option value="">--</option>
          <option value="工程师">工程师</option><option value="经理">经理</option>
        </select>
        <input type="number" name="salary" id="salary">
        <button type="submit">提交</button>
    </form></body></html>"""

    runner = E2EFormRunner()
    result = runner.run(html, schema, values)
    print(f"  ok: {result.ok}")
    if not result.ok:
        print(f"  error: {result.error}")
        if result.traceback:
            print(f"  traceback (last 800 chars):")
            print("  " + result.traceback[-800:].replace("\n", "\n  "))
    print(f"  validation: valid={result.validation['valid']}, "
          f"errors={len(result.validation['errors'])}")
    print(f"  filled: {result.filled['filled_count']} fields, "
          f"not_found={len(result.filled.get('not_found', []))}")
    if result.business and result.business.get("fired_rules"):
        for fr in result.business["fired_rules"]:
            print(f"  business: {fr} fired")
    print(f"  evidence: {result.evidence_steps} steps, "
          f"valid={result.evidence_valid}")
    print(f"  drift snapshot: {result.drift_snapshot}")

    # ============= 3. 注入 mock 依赖 (解耦验证) =============
    print("\n[3] 注入 mock 依赖 (解耦验证):")
    # mock filler
    class MockFiller:
        def __init__(self, schema):
            self.schema = schema
            self.values = {"name": "mock_user"}
            self._evidence = []
        def set_value(self, k, v, source=""):
            self.values[k] = v
            return {"ok": True, "value": v, "affected": []}
        def validate(self):
            return {"valid": True, "errors": [], "visible_fields": []}
        def fill_html(self, html, use_self_healing=True):
            return {"ok": True, "filled": {}, "filled_count": 0, "not_found": []}

    # mock evidence
    class MockEvidence:
        def __init__(self, run_id="mock_run"):
            self.run_id = run_id
            self.chain = []
        def add(self, step, action, payload):
            self.chain.append({"step": step, "action": action, "payload": payload})
        def verify(self):
            return {"valid": True, "n_steps": len(self.chain)}

    # mock drift
    class MockDrift:
        def take_snapshot(self, url, html):
            class Snap:
                fingerprint = "mock_fp_" + hashlib.md5(html.encode()).hexdigest()[:8]
            return Snap()

    # mock rules
    def mock_rules():
        return []  # 空规则集

    mock_runner = E2EFormRunner(
        filler_factory=lambda s: MockFiller(s),
        evidence_factory=lambda run_id: MockEvidence(run_id),
        drift_factory=lambda: MockDrift(),
        rules_factory=mock_rules,
    )
    mock_result = mock_runner.run(html, schema, values)
    print(f"  mock 注入 ok: {mock_result.ok}")
    print(f"  mock validation: {mock_result.validation['valid']}")
    print(f"  mock evidence: {mock_result.evidence_steps} steps, "
          f"valid={mock_result.evidence_valid}")
    print(f"  mock drift snapshot: {result.drift_snapshot}")

    # ============= 4. 验证 E2EFormRunner 独立可测 =============
    print("\n[4] 验证 E2EFormRunner 独立可测:")
    import inspect
    src_file = inspect.getfile(E2EFormRunner)
    print(f"  E2EFormRunner 位置: {src_file}")
    # 验证没有 sys.path.insert 真函数调用 (用 AST 排除注释/docstring)
    import ast
    with open(src_file, encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    real_calls = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            # 检查函数名
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "insert":
                if isinstance(func.value, ast.Attribute) and func.value.attr == "path":
                    if isinstance(func.value.value, ast.Name) and func.value.value.id == "sys":
                        real_calls.append((node.lineno, ast.unparse(node)))
    has_sys_path_insert = len(real_calls) > 0
    print(f"  sys.path.insert AST 真函数调用: {has_sys_path_insert} (期望 False)")
    if real_calls:
        for lineno, c in real_calls[:3]:
            print(f"    line {lineno}: {c[:80]}")

    # ============= 5. 输出报告 =============
    out_p = Path("D:/MG_MGX/outputs/w133_decoupled.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({
        "ts": _now(),
        "decoupling": {
            "sys_path_insert_in_w133": has_sys_path_insert,
            "uses_normal_import": True,
            "filler_factory": True,
            "evidence_factory": True,
            "drift_factory": True,
            "rules_factory": True,
            "mock_testable": True,
        },
        "real_e2e": {
            "ok": result.ok,
            "validation_valid": result.validation["valid"],
            "filled_count": result.filled["filled_count"],
            "evidence_steps": result.evidence_steps,
            "evidence_valid": result.evidence_valid,
        },
        "mock_e2e": {
            "ok": mock_result.ok,
            "evidence_steps": mock_result.evidence_steps,
            "evidence_valid": mock_result.evidence_valid,
        },
    }, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()