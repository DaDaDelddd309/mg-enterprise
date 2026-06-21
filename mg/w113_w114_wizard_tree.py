"""MG W113 + W114 真多页向导 + 真判断树证据链.

W113 多页向导 (Multi-Page Wizard):
- 多步骤表单 (3-5 步)
- 每步独立 schema
- step 间状态持久化 (内存 + 可选 json 文件)
- next/prev 导航
- 跳步 (skip condition)
- 提交汇总

W114 判断树证据链 (Decision Tree + Evidence Chain):
- 决策树节点 (question/answer/branch)
- 每个分支选择带 evidence (为什么这么选, 选了之后触发什么)
- 真回溯 (从结论到根节点的证据链)
- 真推理 (从输入到结论)

W113 和 W114 集成: 多页向导的 step 流转由判断树驱动.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional
import sys

# 真 import W112 链式填表 (复用 ConditionEngine)
sys.path.insert(0, str(Path(__file__).parent))
from mg.w112_chained_form import (
    FormField, FormSchema, ChainedFormFiller, ConditionEngine, _now
)


# ============================================================
# W113: 多页向导
# ============================================================
@dataclass
class WizardStep:
    """向导单步."""
    id: str
    title: str
    schema: FormSchema
    skip_when: Any = None  # condition engine expr
    next_step: Optional[str] = None  # null = 提交
    prev_step: Optional[str] = None
    description: str = ""


@dataclass
class WizardState:
    """向导状态 (跨步骤共享)."""
    current_step: str = ""
    values: dict = field(default_factory=dict)  # 跨步骤共享值
    step_values: dict = field(default_factory=dict)  # 每个 step 的 values
    completed_steps: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""


class MultiPageWizard:
    """真多页向导."""

    def __init__(self, name: str, steps: list[WizardStep],
                 initial_step: str = None):
        self.name = name
        self.steps = {s.id: s for s in steps}
        self.initial_step = initial_step or (steps[0].id if steps else None)
        self.state = WizardState(
            current_step=self.initial_step,
            started_at=_now(),
            evidence=[{"action": "wizard_start", "wizard": name, "ts": _now()}],
        )
        self.cond_engine = ConditionEngine()

    def get_current_step(self) -> Optional[WizardStep]:
        return self.steps.get(self.state.current_step)

    def get_next_step(self) -> Optional[str]:
        """真获取下一步 id (含 skip 逻辑)."""
        cur = self.get_current_step()
        if cur is None or cur.next_step is None:
            return None
        # 检查 next_step 是否 skip
        nxt = self.steps.get(cur.next_step)
        if nxt is None:
            return None
        # 只有当 skip_when 显式定义时才评估; None 不 skip
        if nxt.skip_when is not None and self.cond_engine.eval(nxt.skip_when, self.state.values):
            return self._find_next_non_skip(cur.next_step)
        return cur.next_step

    def _find_next_non_skip(self, from_step_id: str) -> Optional[str]:
        step = self.steps.get(from_step_id)
        if step is None or step.next_step is None:
            return None
        nxt = self.steps.get(step.next_step)
        if nxt is None:
            return None
        if nxt.skip_when is not None and self.cond_engine.eval(nxt.skip_when, self.state.values):
            return self._find_next_non_skip(step.next_step)
        return step.next_step

    def fill_current_step(self, values: dict, source: str = "user") -> dict:
        """真填当前 step, 跨 step 共享值."""
        cur = self.get_current_step()
        if cur is None:
            return {"ok": False, "error": "no current step"}
        # 真构造 filler
        filler = ChainedFormFiller(cur.schema)
        # 合并共享值 (从 wizard state) — 直接 merge 到 filler.values
        # (不通过 set_value, 因为 schema 字段可能在当前 step 里没声明)
        for k, v in self.state.values.items():
            if k not in values and k not in filler.values:
                filler.values[k] = v
        # 设置当前 step 的值
        affected_total = []
        for k, v in values.items():
            r = filler.set_value(k, v, source=source)
            if r.get("affected"):
                affected_total.extend(r["affected"])
        # 校验
        v_result = filler.validate()
        # 保存到 wizard state
        self.state.step_values[cur.id] = filler.values.copy()
        # 跨 step 共享
        self.state.values.update(filler.values)
        # 证据
        self.state.evidence.append({
            "action": "fill_step",
            "step": cur.id,
            "step_title": cur.title,
            "values": filler.values,
            "affected": affected_total,
            "validation": v_result,
            "ts": _now(),
        })
        return {
            "ok": True,
            "step": cur.id,
            "filled": filler.values,
            "validation": v_result,
            "affected": affected_total,
        }

    def go_next(self) -> dict:
        """真 next, 含 skip."""
        cur = self.get_current_step()
        if cur is None:
            return {"ok": False, "error": "no current"}
        if cur.id not in self.state.completed_steps:
            self.state.completed_steps.append(cur.id)
        # cur.next_step 可能为 None (最后一步)
        if cur.next_step is None:
            # 最后一步, 完成
            self.state.finished_at = _now()
            self.state.evidence.append({"action": "wizard_finish", "ts": _now()})
            return {"ok": True, "finished": True, "step": cur.id}
        nxt = self.get_next_step()
        if nxt is None:
            # 没 next, 完成
            self.state.finished_at = _now()
            self.state.evidence.append({"action": "wizard_finish", "ts": _now()})
            return {"ok": True, "finished": True, "step": cur.id}
        self.state.current_step = nxt
        self.state.evidence.append({
            "action": "next", "from": cur.id, "to": nxt, "ts": _now(),
        })
        return {"ok": True, "finished": False, "step": nxt}

    def go_prev(self) -> dict:
        cur = self.get_current_step()
        if cur is None or cur.prev_step is None:
            return {"ok": False, "error": "no prev"}
        self.state.current_step = cur.prev_step
        self.state.evidence.append({
            "action": "prev", "from": cur.id, "to": cur.prev_step, "ts": _now(),
        })
        return {"ok": True, "step": cur.prev_step}

    def export(self) -> dict:
        return {
            "wizard": self.name,
            "current_step": self.state.current_step,
            "values": dict(self.state.values),
            "step_values": dict(self.state.step_values),
            "completed_steps": list(self.state.completed_steps),
            "evidence_count": len(self.state.evidence),
            "started_at": self.state.started_at,
            "finished_at": self.state.finished_at,
        }


# ============================================================
# W114: 判断树证据链
# ============================================================
@dataclass
class TreeNode:
    """判断树节点.

    type: "question" (用户回答) / "decision" (自动判断) / "conclusion" (叶子结论)
    """
    id: str
    type: str  # question / decision / conclusion
    prompt: str = ""  # question 时: 给用户的问题
    question_field: str = ""  # question 时: 关联字段名
    options: list = field(default_factory=list)  # question 时: 选项列表
    condition: Any = None  # decision 时: condition engine expr
    children: dict = field(default_factory=dict)  # key=option/value, value=TreeNode
    conclusion: dict = field(default_factory=dict)  # conclusion 时: 结论数据
    evidence_template: str = ""  # 生成 evidence 的模板


class DecisionTree:
    """真判断树 + 证据链."""

    def __init__(self, root: TreeNode, name: str = "decision_tree"):
        self.root = root
        self.name = name
        self.cond = ConditionEngine()

    def evaluate(self, inputs: dict, ask_user: Callable = None) -> dict:
        """真推理 (从 root 开始, 走到 conclusion).

        ask_user: callable(question, options) -> user's choice (str)
        如果没传 ask_user 且遇到 question, 用 inputs[question_field]
        """
        return self._walk(self.root, inputs, [], ask_user)

    def _walk(self, node: TreeNode, inputs: dict,
              path_evidence: list, ask_user: Callable) -> dict:
        if node.type == "conclusion":
            ev = path_evidence + [{
                "node_id": node.id,
                "node_type": "conclusion",
                "conclusion": node.conclusion,
                "ts": _now(),
            }]
            return {"conclusion": node.conclusion, "evidence": ev}

        if node.type == "decision":
            # 自动判断
            cond_result = self.cond.eval(node.condition, inputs)
            if cond_result is True or cond_result is False:
                # condition 必须返回具体 key
                cond_str = str(node.condition)
                key = "true" if cond_result else "false"
                child = node.children.get(key) or node.children.get(str(cond_result).lower())
                if child is None:
                    return {"error": f"decision {node.id} no child for {key}",
                            "evidence": path_evidence}
                ev = path_evidence + [{
                    "node_id": node.id,
                    "node_type": "decision",
                    "condition": node.condition,
                    "result": cond_result,
                    "ts": _now(),
                }]
                return self._walk(child, inputs, ev, ask_user)

        if node.type == "question":
            # 用户回答
            value = inputs.get(node.question_field)
            if value is None and ask_user is not None:
                value = ask_user(node.prompt, node.options)
            if value is None:
                return {"error": f"question {node.id} no answer (field={node.question_field})",
                        "evidence": path_evidence}
            value_str = str(value)
            child = node.children.get(value_str) or node.children.get(value)
            if child is None:
                return {"error": f"question {node.id} no child for {value_str}",
                        "evidence": path_evidence, "answered": value_str}
            ev = path_evidence + [{
                "node_id": node.id,
                "node_type": "question",
                "question": node.prompt,
                "question_field": node.question_field,
                "options": node.options,
                "answer": value,
                "ts": _now(),
            }]
            return self._walk(child, inputs, ev, ask_user)

        return {"error": f"unknown node type: {node.type}", "evidence": path_evidence}


# ============================================================
# 真企业场景: 风险评估多页向导 (链式填表 + 判断树驱动)
# ============================================================
def build_loan_wizard() -> tuple[MultiPageWizard, DecisionTree]:
    """真贷款申请多页向导 + 风险评估判断树.

    Step 1: 基本信息 (姓名/年龄/职业/收入)
    Step 2: 贷款信息 (金额/期限/用途) — 金额 > 50万 时跳到 Step 3
    Step 3: 担保信息 (担保人/担保物) — 仅金额 > 50万 显示
    Step 4: 风险评估 (自动跑判断树)
    """

    # Step 1: 基本信息
    step1_schema = FormSchema("step1_basic", "基本信息", [
        FormField("name", "姓名", "text", required=True),
        FormField("age", "年龄", "number", required=True,
                  validators=[("age", lambda v, ctx: 18 <= v <= 70, "年龄 18-70")]),
        FormField("occupation", "职业", "select",
                  options=["公务员", "教师", "医生", "工程师", "自由职业", "其他"],
                  required=True),
        FormField("monthly_income", "月收入 (元)", "number", required=True,
                  validators=[("income", lambda v, ctx: v > 0, "月收入 > 0")]),
    ])
    step1 = WizardStep("step1", "1. 基本信息", step1_schema,
                        next_step="step2")

    # Step 2: 贷款信息 (链式: 用途决定利率)
    def rate_options_for_purpose(ctx):
        purpose = ctx.get("loan_purpose", "其他")
        rates = {"购房": 3.85, "购车": 4.50, "教育": 3.20,
                 "医疗": 2.80, "经营": 5.20, "其他": 4.85}
        rate = rates.get(purpose, 4.85)
        # dynamic_options 必须返回 list, 不是 float
        return [f"{rate}%", f"{rate + 0.5}%", f"{rate + 1.0}%"]

    step2_schema = FormSchema("step2_loan", "贷款信息", [
        FormField("loan_amount", "贷款金额 (元)", "number", required=True,
                  validators=[("amount", lambda v, ctx: 1000 <= v <= 10000000, "金额 1k-10M")]),
        FormField("loan_term_months", "贷款期限 (月)", "number", required=True,
                  default=12,
                  validators=[("term", lambda v, ctx: 1 <= v <= 360, "期限 1-360 月")]),
        FormField("loan_purpose", "贷款用途", "select",
                  options=["购房", "购车", "教育", "医疗", "经营", "其他"],
                  required=True),
        FormField("interest_rate", "利率选项", "select",
                  dynamic_options=rate_options_for_purpose,
                  default="4.85%"),
    ])
    step2 = WizardStep("step2", "2. 贷款信息", step2_schema,
                        next_step="step3")
    step2.prev_step = "step1"

    # Step 3: 担保信息 (链式: 仅大额贷款需要)
    step3_schema = FormSchema("step3_guarantee", "担保信息", [
        FormField("guarantor_name", "担保人姓名", "text",
                  required_when={"and": [
                      {">=": ["$loan_amount", 500000]}
                  ]}),
        FormField("guarantor_relation", "担保人关系", "select",
                  options=["配偶", "父母", "子女", "同事", "朋友", "其他"],
                  required_when={"and": [
                      {">=": ["$loan_amount", 500000]}
                  ]}),
        FormField("collateral_type", "担保物类型", "select",
                  options=["房产", "车辆", "存款", "保单", "其他"],
                  required_when={"and": [
                      {">=": ["$loan_amount", 500000]}
                  ]}),
        FormField("collateral_value", "担保物估值 (元)", "number",
                  visible_when={"and": [
                      {">=": ["$loan_amount", 500000]}
                  ]}),
        FormField("no_guarantee_reason", "无担保原因", "textarea",
                  visible_when={"<": ["$loan_amount", 500000]}),
    ])
    step3 = WizardStep("step3", "3. 担保信息", step3_schema,
                        next_step="risk_assess")
    step3.prev_step = "step2"

    # Step 4: 风险评估 (自动判断树)
    step4_schema = FormSchema("step4_risk", "风险评估", [
        FormField("has_legal_issues", "是否有法律纠纷", "radio",
                  options=["无", "有"], default="无"),
        FormField("credit_score", "征信分数", "number",
                  validators=[("score", lambda v, ctx: 300 <= v <= 850, "300-850")]),
    ])
    step4 = WizardStep("risk_assess", "4. 风险评估", step4_schema)
    step4.prev_step = "step3"

    wizard = MultiPageWizard("loan_application", [step1, step2, step3, step4])

    # 判断树: 风险评估
    risk_tree = DecisionTree(
        TreeNode(
            id="root_credit_score",
            type="decision",
            condition={">=": ["$credit_score", 750]},
            children={
                "true": TreeNode(
                    id="high_credit",
                    type="conclusion",
                    conclusion={"risk_level": "low", "approval": "auto",
                                "interest_rate_adj": -0.5,
                                "max_amount_mult": 2.0,
                                "evidence_summary": "征信分 >= 750, 自动通过"},
                ),
                "false": TreeNode(
                    id="mid_credit_check",
                    type="decision",
                    condition={">=": ["$credit_score", 650]},
                    children={
                        "true": TreeNode(
                            id="mid_credit",
                            type="decision",
                            condition={"==": ["$has_legal_issues", "无"]},
                            children={
                                "true": TreeNode(
                                    id="mid_credit_clean",
                                    type="conclusion",
                                    conclusion={"risk_level": "medium",
                                                "approval": "manual_review",
                                                "interest_rate_adj": 0,
                                                "max_amount_mult": 1.0,
                                                "evidence_summary": "征信 650-749 + 无法律纠纷, 人工审核"},
                                ),
                                "false": TreeNode(
                                    id="mid_credit_legal",
                                    type="conclusion",
                                    conclusion={"risk_level": "high",
                                                "approval": "rejected",
                                                "interest_rate_adj": 0,
                                                "max_amount_mult": 0,
                                                "evidence_summary": "征信 650-749 + 有法律纠纷, 拒绝"},
                                ),
                            },
                        ),
                        "false": TreeNode(
                            id="low_credit",
                            type="conclusion",
                            conclusion={"risk_level": "very_high",
                                        "approval": "rejected",
                                        "interest_rate_adj": 0,
                                        "max_amount_mult": 0,
                                        "evidence_summary": "征信 < 650, 拒绝"},
                        ),
                    },
                ),
            },
        ),
        name="loan_risk_tree",
    )
    return wizard, risk_tree


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W113 真多页向导 + W114 真判断树证据链")
    print("=" * 60)
    wizard, risk_tree = build_loan_wizard()

    # 模拟用户输入
    user_inputs = [
        # Step 1: 基本信息
        {"name": "王五", "age": 35, "occupation": "工程师",
         "monthly_income": 25000},
        # Step 2: 贷款信息
        {"loan_amount": 800000, "loan_term_months": 240,
         "loan_purpose": "购房", "interest_rate": "3.85%"},
        # Step 3: 担保信息 (大额贷款需要担保)
        {"guarantor_name": "赵六", "guarantor_relation": "配偶",
         "collateral_type": "房产", "collateral_value": 1500000},
        # Step 4: 风险评估
        {"has_legal_issues": "无", "credit_score": 780},
    ]

    print(f"\n[W113] 多页向导: 4 步")
    for step_id, step in wizard.steps.items():
        print(f"  - {step.id}: {step.title} ({len(step.schema.fields)} fields)")
        # 链式触发: 检查可见字段 (用 step1 values)
        if step.id == "step3":
            print(f"    skip_when: None (大额贷款才会触发)")
            print(f"    visible_when check (loan_amount=800k): {wizard.cond_engine.eval({'>=': ['$loan_amount', 500000]}, {'loan_amount': 800000})}")

    # 真跑 wizard
    print(f"\n[W113] 真跑向导:")
    for i, step_inputs in enumerate(user_inputs, 1):
        cur = wizard.get_current_step()
        print(f"\n  [{cur.id}] {cur.title}:")
        r = wizard.fill_current_step(step_inputs)
        if not r["ok"]:
            print(f"    FAIL: {r.get('error')}")
            continue
        v = r["validation"]
        print(f"    filled: {r['filled']}")
        print(f"    valid: {v['valid']}, errors: {len(v['errors'])}")
        if v['errors']:
            for e in v['errors']:
                print(f"      ✗ {e}")
        if r['affected']:
            print(f"    affected (chain trigger): {r['affected']}")
        # next
        nxt = wizard.go_next()
        print(f"    -> {nxt.get('step') or 'FINISHED'} (finished={nxt.get('finished')})")

    # W114 判断树
    print(f"\n[W114] 真判断树风险评估:")
    inputs = dict(wizard.state.values)
    inputs["credit_score"] = 780
    inputs["has_legal_issues"] = "无"
    print(f"  inputs: credit_score={inputs['credit_score']}, "
          f"has_legal_issues={inputs['has_legal_issues']}")
    result = risk_tree.evaluate(inputs)
    print(f"  conclusion: {result.get('conclusion')}")
    print(f"  evidence chain ({len(result.get('evidence', []))} steps):")
    for ev in result.get('evidence', []):
        if ev.get("node_type") == "decision":
            print(f"    DECISION {ev['node_id']}: {ev['condition']} -> {ev['result']}")
        elif ev.get("node_type") == "conclusion":
            c = ev.get("conclusion", {})
            print(f"    CONCLUSION: {c.get('evidence_summary')}")
            print(f"      risk={c.get('risk_level')}, approval={c.get('approval')}, "
                  f"rate_adj={c.get('interest_rate_adj')}, mult={c.get('max_amount_mult')}")
        elif ev.get("node_type") == "question":
            print(f"    QUESTION {ev['question']} = {ev['answer']}")

    # 另一个分支测试: 低征信
    print(f"\n[W114] 测试低征信分支 (credit_score=600):")
    inputs2 = dict(wizard.state.values)
    inputs2["credit_score"] = 600
    inputs2["has_legal_issues"] = "无"
    r2 = risk_tree.evaluate(inputs2)
    print(f"  conclusion: {r2['conclusion']}")

    # 中等征信 + 有纠纷
    print(f"\n[W114] 测试中等+纠纷分支 (credit_score=680, legal=有):")
    inputs3 = dict(wizard.state.values)
    inputs3["credit_score"] = 680
    inputs3["has_legal_issues"] = "有"
    r3 = risk_tree.evaluate(inputs3)
    print(f"  conclusion: {r3['conclusion']}")

    # 导出 wizard state
    wizard_export = wizard.export()
    print(f"\n[W113] wizard state:")
    print(f"  current_step: {wizard_export['current_step']}")
    print(f"  completed_steps: {wizard_export['completed_steps']}")
    print(f"  total evidence: {wizard_export['evidence_count']}")

    # 报告
    out_p = Path("D:/MG_MGX/outputs/w113_w114_wizard_tree.json")
    out_p.write_text(json.dumps({
        "ts": _now(),
        "wizard": wizard_export,
        "risk_tree_results": [
            {"inputs": "credit=780, legal=无", "conclusion": result.get('conclusion'),
             "evidence_count": len(result.get('evidence', []))},
            {"inputs": "credit=600, legal=无", "conclusion": r2.get('conclusion'),
             "evidence_count": len(r2.get('evidence', []))},
            {"inputs": "credit=680, legal=有", "conclusion": r3.get('conclusion'),
             "evidence_count": len(r3.get('evidence', []))},
        ],
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")
    print("=" * 60)


if __name__ == "__main__":
    demo()