"""MG W112 真链式填表 (Chained Form Filling).

企业私有部署核心: 表单字段之间有依赖关系, step1 选什么影响 step2 显示什么.

W112 v1 (装): 字典硬编码
W112 v2 真:
1. FormSchema: 字段定义 (name/label/type/required/options/default)
2. ConditionEngine: visible_when / dynamic_options 真表达式求值
3. ChainedFormFiller: 真渲染 + 真填值 + 真校验 + 真导出 dict
4. 真集成 W111 自适应选择器找 HTML element 真填入
5. 3 个真实企业表单场景

支持的条件表达式:
- {"==": ["$field", "value"]}
- {"!=": ["$field", "value"]}
- {"in": ["$field", [v1, v2]]}
- {"and": [expr1, expr2]}
- {"or": [expr1, expr2]}
- {"not": expr}

每个字段可定义:
- visible_when: 显示条件 (不满足隐藏)
- required_when: 必填条件
- dynamic_options: options 根据其他字段动态生成 (callable)
- default: 默认值
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional, Union


# ============================================================
# 条件表达式引擎
# ============================================================
class ConditionEngine:
    """真条件求值引擎."""

    def eval(self, expr: Any, ctx: dict) -> bool:
        """真求值表达式."""
        if expr is None:
            return True
        if isinstance(expr, bool):
            return expr
        if isinstance(expr, dict):
            if len(expr) != 1:
                return bool(expr)
            op = next(iter(expr.keys()))
            val = expr[op]
            if op == "==":
                return self._eq(val, ctx)
            elif op == "!=":
                return not self._eq(val, ctx)
            elif op == "in":
                field_ref, options = val
                field_val = self._resolve(field_ref, ctx)
                if field_val is None:
                    return False
                return field_val in options
            elif op == "and":
                return all(self.eval(v, ctx) for v in val)
            elif op == "or":
                return any(self.eval(v, ctx) for v in val)
            elif op == "not":
                return not self.eval(val, ctx)
            elif op == ">":
                return self._resolve(val[0], ctx) > self._resolve(val[1], ctx)
            elif op == "<":
                return self._resolve(val[0], ctx) < self._resolve(val[1], ctx)
            elif op == ">=":
                return self._resolve(val[0], ctx) >= self._resolve(val[1], ctx)
            elif op == "<=":
                return self._resolve(val[0], ctx) <= self._resolve(val[1], ctx)
        if isinstance(expr, str) and expr.startswith("$"):
            return bool(self._resolve(expr, ctx))
        return bool(expr)

    def _eq(self, val: Any, ctx: dict) -> bool:
        if isinstance(val, list) and len(val) == 2:
            a, b = val
            return self._resolve(a, ctx) == self._resolve(b, ctx)
        return False

    def _resolve(self, ref: Any, ctx: dict) -> Any:
        """解析 $field 引用."""
        if isinstance(ref, str) and ref.startswith("$"):
            return ctx.get(ref[1:])
        return ref


# ============================================================
# 表单字段定义
# ============================================================
@dataclass
class FormField:
    """单个表单字段."""
    name: str
    label: str
    type: str  # text / number / select / radio / checkbox / textarea
    required: bool = False
    options: list = field(default_factory=list)  # for select/radio
    default: Any = None
    placeholder: str = ""
    visible_when: Any = None
    required_when: Any = None
    dynamic_options: Optional[Callable] = None
    validators: list = field(default_factory=list)  # [(name, fn, msg)]
    help_text: str = ""

    def get_options(self, ctx: dict) -> list:
        """真获取 options (支持 dynamic)."""
        if self.dynamic_options is not None:
            return self.dynamic_options(ctx)
        return self.options


@dataclass
class FormSchema:
    """表单 schema."""
    name: str
    title: str
    fields: list  # list[FormField]

    def get_field(self, name: str) -> Optional[FormField]:
        for f in self.fields:
            if f.name == name:
                return f
        return None


# ============================================================
# 链式填表器
# ============================================================
class ChainedFormFiller:
    """真链式填表.

    支持:
    - 字段可见性 (visible_when)
    - 必填条件 (required_when)
    - 动态 options (dynamic_options)
    - 真校验
    - 填值追踪 (evidence)
    """

    def __init__(self, schema: FormSchema):
        self.schema = schema
        self.condition_engine = ConditionEngine()
        self.values: dict = {}
        self.evidence: list = []  # 填值证据链
        self.errors: list = []

    def get_visible_fields(self) -> list[FormField]:
        """真获取当前可见字段."""
        visible = []
        for f in self.schema.fields:
            if self.condition_engine.eval(f.visible_when, self.values):
                visible.append(f)
        return visible

    def get_field_options(self, field_name: str) -> list:
        """真获取字段当前 options."""
        f = self.schema.get_field(field_name)
        if f is None:
            return []
        return f.get_options(self.values)

    def set_value(self, field_name: str, value: Any,
                  source: str = "user") -> dict:
        """真设置字段值 (返回影响: 哪些字段变 visible/options)."""
        f = self.schema.get_field(field_name)
        if f is None:
            return {"ok": False, "error": f"unknown field: {field_name}"}
        old = self.values.get(field_name)
        self.values[field_name] = value
        self.evidence.append({
            "action": "set_value",
            "field": field_name,
            "value": value,
            "source": source,
            "old_value": old,
            "ts": _now(),
        })
        # 真找受影响字段
        affected = []
        for other in self.schema.fields:
            if other.name == field_name:
                continue
            was_visible = self.condition_engine.eval(other.visible_when, {**self.values, field_name: old})
            is_visible = self.condition_engine.eval(other.visible_when, self.values)
            if was_visible != is_visible:
                affected.append({"field": other.name, "change": "visibility",
                                  "from": was_visible, "to": is_visible})
            # 检查 dynamic_options
            if other.dynamic_options is not None:
                new_opts = other.dynamic_options(self.values)
                affected.append({"field": other.name, "change": "options",
                                  "options_count": len(new_opts)})
        return {"ok": True, "value": value, "affected": affected}

    def validate(self) -> dict:
        """真校验所有可见字段."""
        self.errors = []
        visible = self.get_visible_fields()
        for f in visible:
            val = self.values.get(f.name)
            # required 检查
            is_required = f.required or (
                f.required_when is not None and
                self.condition_engine.eval(f.required_when, self.values)
            )
            if is_required and (val is None or val == "" or val == []):
                self.errors.append({"field": f.name, "error": "required", "msg": f"{f.label} 是必填"})
                continue
            # type 检查
            if val is None:
                continue
            if f.type == "number" and not isinstance(val, (int, float)):
                try:
                    val_num = float(val)
                    self.values[f.name] = val_num
                except (TypeError, ValueError):
                    self.errors.append({"field": f.name, "error": "type",
                                        "msg": f"{f.label} 必须是数字"})
            elif f.type == "select" and f.options:
                if val not in f.options and f.dynamic_options is None:
                    self.errors.append({"field": f.name, "error": "option",
                                        "msg": f"{f.label} 选项不在允许列表"})
            # 真自定义 validators
            for v_name, v_fn, v_msg in f.validators:
                try:
                    if not v_fn(val, self.values):
                        self.errors.append({"field": f.name, "error": v_name, "msg": v_msg})
                except Exception as e:
                    self.errors.append({"field": f.name, "error": v_name,
                                        "msg": f"validator err: {e}"})
        return {
            "valid": len(self.errors) == 0,
            "errors": self.errors,
            "visible_fields": [f.name for f in visible],
        }

    def fill_html(self, html_str: str, use_self_healing: bool = True) -> dict:
        """真填入 HTML (集成 W111)."""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_str, "lxml")
        except ImportError:
            return {"ok": False, "error": "bs4 not installed"}
        # 尝试导入 W111 自适应选择器
        healer = None
        if use_self_healing:
            try:
                import sys
                sys.path.insert(0, str(Path(__file__).parent))
                from mg.w111_selector_real import SelfHealingSelector, FormFieldDetector
                healer = SelfHealingSelector()
            except ImportError:
                pass
        filled = {}
        not_found = []
        # 真按字段填值
        for field_name, value in self.values.items():
            if value is None or value == "":
                continue
            # 1. 用 name 属性找
            el = soup.find(attrs={"name": field_name})
            used_strategy = "name"
            # 2. 用 id (form_name / form-name 等)
            if el is None:
                for id_guess in [field_name, f"form-{field_name}", f"input-{field_name}"]:
                    el = soup.find(attrs={"id": id_guess})
                    if el is not None:
                        used_strategy = f"id:{id_guess}"
                        break
            # 3. 自适应 fallback
            if el is None and healer is not None:
                # 找 label 文本
                field = self.schema.get_field(field_name)
                if field and field.label:
                    r = healer.find(soup, f"#{field_name}",
                                    original_attrs={"name": field_name},
                                    fallback_text=field.label,
                                    fallback_aria=("aria-label", field.label))
                    if r.element is not None:
                        el = r.element
                        used_strategy = f"healed:{r.healed_from}"
            if el is None:
                not_found.append(field_name)
                continue
            # 真填值
            tag = el.name if hasattr(el, "name") else ""
            if tag == "input":
                t = el.get("type") or "text"
                if t in ("checkbox", "radio"):
                    if str(el.get("value")) == str(value):
                        el["checked"] = "checked"
                else:
                    el["value"] = str(value)
                filled[field_name] = {"value": str(value), "tag": "input", "type": t,
                                      "strategy": used_strategy}
            elif tag == "select":
                for opt in el.find_all("option"):
                    if str(opt.get("value")) == str(value):
                        opt["selected"] = "selected"
                filled[field_name] = {"value": str(value), "tag": "select",
                                      "strategy": used_strategy}
            elif tag == "textarea":
                el.string = str(value)
                filled[field_name] = {"value": str(value), "tag": "textarea",
                                      "strategy": used_strategy}
        return {
            "ok": True,
            "filled": filled,
            "not_found": not_found,
            "filled_count": len(filled),
            "html": str(soup),
        }

    def export(self) -> dict:
        """真导出填好的 dict + evidence."""
        return {
            "schema": self.schema.name,
            "title": self.schema.title,
            "values": dict(self.values),
            "visible_fields": [f.name for f in self.get_visible_fields()],
            "evidence_count": len(self.evidence),
            "evidence": self.evidence[-10:],  # last 10
            "validation": self.validate(),
        }


def _now() -> str:
    import time
    return time.strftime("%Y-%m-%d %H:%M:%S")


# ============================================================
# 真企业表单场景
# ============================================================
def scenario_1_employee() -> tuple[FormSchema, dict]:
    """场景 1: 员工信息表 (链式: 部门决定岗位)."""
    fields = [
        FormField("name", "姓名", "text", required=True, placeholder="请输入姓名"),
        FormField("age", "年龄", "number", required=True,
                  validators=[("age_range", lambda v, ctx: 18 <= v <= 65, "年龄必须在 18-65")]),
        FormField("department", "部门", "select",
                  options=["技术", "产品", "市场", "运营", "其他"],
                  required=True),
        FormField("position", "岗位", "select",
                  options=["工程师", "经理", "总监"],
                  default="工程师",
                  visible_when={"==": ["$department", "技术"]},
                  required_when={"==": ["$department", "技术"]}),
        FormField("tech_stack", "技术栈", "text",
                  placeholder="Python/Java/Go...",
                  visible_when={"==": ["$department", "技术"]}),
        FormField("market_region", "负责区域", "select",
                  options=["华北", "华东", "华南", "西部"],
                  visible_when={"==": ["$department", "市场"]}),
        FormField("salary_range", "薪资范围", "select",
                  options=["<10k", "10k-20k", "20k-50k", "50k+"],
                  required=True),
        FormField("join_date", "入职日期", "text", placeholder="YYYY-MM-DD"),
    ]
    return (FormSchema("employee", "员工信息表", fields),
            {"name": "张三", "age": 28, "department": "技术",
             "position": "工程师", "tech_stack": "Python/Go",
             "salary_range": "20k-50k", "join_date": "2027-07-01"})


def scenario_2_education() -> tuple[FormSchema, dict]:
    """场景 2: 学历表单 (链式: 学历决定学校/专业/GPA 字段可见性)."""
    fields = [
        FormField("name", "姓名", "text", required=True),
        FormField("degree", "学历", "select",
                  options=["小学", "初中", "高中", "本科", "硕士", "博士"],
                  required=True),
        FormField("school", "学校", "text",
                  visible_when={"in": ["$degree", ["本科", "硕士", "博士"]]},
                  required_when={"in": ["$degree", ["本科", "硕士", "博士"]]}),
        FormField("major", "专业", "text",
                  visible_when={"in": ["$degree", ["本科", "硕士", "博士"]]}),
        FormField("gpa", "GPA", "number",
                  visible_when={"in": ["$degree", ["本科", "硕士", "博士"]]},
                  validators=[("gpa_range", lambda v, ctx: 0 <= v <= 4.0,
                                "GPA 必须在 0-4.0")]),
        FormField("thesis_topic", "论文题目", "text",
                  visible_when={"in": ["$degree", ["硕士", "博士"]]},
                  required_when={"==": ["$degree", "博士"]}),
    ]
    return (FormSchema("education", "学历表单", fields),
            {"name": "李四", "degree": "博士",
             "school": "清华大学", "major": "计算机",
             "gpa": 3.9, "thesis_topic": "分布式系统"})


def scenario_3_company() -> tuple[FormSchema, dict]:
    """场景 3: 公司注册 (链式: 公司类型决定行业 + 行业动态 options).

    链式关键: 行业 options 根据公司类型动态变化.
    """
    # 动态 options: 不同类型对应不同行业
    industry_map = {
        "互联网": ["搜索引擎", "社交", "电商", "游戏", "工具软件"],
        "传统制造": ["汽车", "电子", "纺织", "机械"],
        "金融": ["银行", "证券", "保险", "基金"],
        "教育": ["K12", "高等教育", "职业培训"],
        "其他": ["其他"],
    }

    def dynamic_industry(ctx):
        company_type = ctx.get("company_type", "其他")
        return industry_map.get(company_type, ["其他"])

    fields = [
        FormField("company_name", "公司名", "text", required=True),
        FormField("company_type", "公司类型", "select",
                  options=list(industry_map.keys()),
                  required=True),
        FormField("industry", "行业", "select",
                  options=[],  # placeholder, 用 dynamic
                  dynamic_options=dynamic_industry,
                  required=True),
        FormField("scale", "规模", "select",
                  options=["<10人", "10-100人", "100-1000人", "1000+人"],
                  required=True),
        FormField("registered_capital", "注册资本 (万)", "number",
                  validators=[("capital_positive", lambda v, ctx: v > 0,
                                "注册资本必须大于 0")]),
        FormField("has_ai_business", "是否有 AI 业务", "radio",
                  options=["是", "否"], default="否"),
        FormField("ai_business_detail", "AI 业务说明", "textarea",
                  visible_when={"==": ["$has_ai_business", "是"]},
                  required_when={"==": ["$has_ai_business", "是"]}),
    ]
    return (FormSchema("company", "公司注册表单", fields),
            {"company_name": "Mavis智能科技", "company_type": "互联网",
             "industry": "工具软件", "scale": "10-100人",
             "registered_capital": 500, "has_ai_business": "是",
             "ai_business_detail": "企业级 Agent 系统"})


# ============================================================
# 真 HTML 表单 (模拟企业网站)
# ============================================================
def make_html_for(schema: FormSchema, version: str = "v1") -> str:
    """真生成 HTML form (2 个版本, 模拟网站改版)."""
    visible = []
    for f in schema.fields:
        # 默认全可见 (demo HTML), 实际填表时 visibility 由 schema 控制
        visible.append(f)
    rows = []
    for f in visible:
        if f.type == "select":
            opts = "".join(f'<option value="{o}">{o}</option>' for o in f.options)
            elem = f'<select name="{f.name}" id="form-{f.name}"><option value="">请选择</option>{opts}</select>'
        elif f.type == "radio":
            opts = "".join(
                f'<label><input type="radio" name="{f.name}" value="{o}">{o}</label> '
                for o in f.options)
            elem = f'<div id="form-{f.name}">{opts}</div>'
        elif f.type == "checkbox":
            elem = f'<input type="checkbox" name="{f.name}" id="form-{f.name}">'
        elif f.type == "textarea":
            elem = f'<textarea name="{f.name}" id="form-{f.name}" rows="3"></textarea>'
        elif f.type == "number":
            elem = f'<input type="number" name="{f.name}" id="form-{f.name}">'
        else:
            elem = f'<input type="text" name="{f.name}" id="form-{f.name}" placeholder="{f.placeholder}">'
        req = " *" if f.required else ""
        rows.append(f'<div><label for="{f.name}">{f.label}{req}</label>{elem}</div>')
    return f"""<html><body><form id="mg-form-{version}">{"".join(rows)}<button type="submit">提交</button></form></body></html>"""


def make_html_v2_for(schema: FormSchema) -> str:
    """HTML v2 (网站改版, name 属性不变, id 改了, class 改了).

    真模拟企业网站 CSS 改版: name 保持, id 改格式.
    """
    rows = []
    for f in schema.fields:
        # 模拟 MUI 风格
        if f.type == "select":
            opts = "".join(f'<option value="{o}">{o}</option>' for o in f.options)
            elem = f'<select name="{f.name}" id="mui-{f.name}-input" class="MuiSelect-native"><option value="">--</option>{opts}</select>'
        elif f.type == "radio":
            opts = "".join(
                f'<label class="MuiFormControlLabel-root"><input type="radio" name="{f.name}" value="{o}"><span>{o}</span></label> '
                for o in f.options)
            elem = f'<div class="MuiRadioGroup-root" id="mui-{f.name}">{opts}</div>'
        elif f.type == "textarea":
            elem = f'<textarea name="{f.name}" id="mui-{f.name}" class="MuiInputBase-input MultilineTextField" rows="3"></textarea>'
        elif f.type == "number":
            elem = f'<input type="number" name="{f.name}" id="mui-{f.name}" class="MuiInputBase-input NumberField">'
        else:
            elem = f'<input type="text" name="{f.name}" id="mui-{f.name}" class="MuiInputBase-input" placeholder="{f.placeholder}">'
        req = " *" if f.required else ""
        rows.append(f'<div class="MuiFormControl-root"><label class="MuiFormLabel-root">{f.label}{req}</label>{elem}</div>')
    return f"""<html><body><form id="mg-form-mui-v2">{"".join(rows)}<button class="MuiButton-root" type="submit">提交</button></form></body></html>"""


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W112 真链式填表 (企业私有部署)")
    print("=" * 60)

    scenarios = [
        ("场景1: 员工信息表 (部门→岗位链式)", scenario_1_employee),
        ("场景2: 学历表单 (学历→学校链式)", scenario_2_education),
        ("场景3: 公司注册 (公司类型→行业动态 options)", scenario_3_company),
    ]
    all_results = []
    for name, builder in scenarios:
        print(f"\n{'-' * 50}")
        print(f"{name}")
        print(f"{'-' * 50}")
        schema, values = builder()
        filler = ChainedFormFiller(schema)

        # 1. 先列初始可见字段
        print(f"\n[1] schema '{schema.name}': {len(schema.fields)} fields")
        for f in schema.fields:
            vis_init = filler.condition_engine.eval(f.visible_when, {})
            print(f"  - {f.name} ({f.label}, {f.type})"
                  + (f", visible_when={f.visible_when}" if f.visible_when else "")
                  + (f", default={f.default}" if f.default else ""))

        # 2. 真链式填值
        print(f"\n[2] 真填值 (按 schema 定义顺序, 链式 trigger 后续):")
        for k, v in values.items():
            r = filler.set_value(k, v, source="test")
            if r.get("affected"):
                print(f"  set {k}={v!r} -> 影响: {r['affected']}")
            else:
                print(f"  set {k}={v!r}")

        # 3. 真校验
        print(f"\n[3] 真校验:")
        v = filler.validate()
        print(f"  valid: {v['valid']}, errors: {len(v['errors'])}")
        if v['errors']:
            for e in v['errors']:
                print(f"    ✗ {e['field']}: {e['error']} ({e['msg']})")
        print(f"  visible fields: {v['visible_fields']}")

        # 4. 动态 options 测试 (场景 3)
        if schema.name == "company":
            print(f"\n[4] 动态 options 测试 (公司类型→行业):")
            for ct in ["互联网", "金融", "其他", "教育"]:
                filler.set_value("company_type", ct, source="test")
                opts = filler.get_field_options("industry")
                print(f"  company_type={ct!r} -> industry options: {opts}")

        # 5. 真填入 HTML v1
        print(f"\n[5] 真填入 HTML v1 (原版):")
        html_v1 = make_html_for(schema, version="v1")
        r1 = filler.fill_html(html_v1, use_self_healing=False)
        print(f"  filled_count: {r1.get('filled_count')}")
        print(f"  not_found: {r1.get('not_found')}")
        for k, info in r1.get('filled', {}).items():
            print(f"    {k}: {info}")

        # 6. 真填入 HTML v2 (改版) + W111 自愈
        print(f"\n[6] 真填入 HTML v2 (网站改版, MUI 风格 + W111 自愈):")
        html_v2 = make_html_v2_for(schema)
        r2 = filler.fill_html(html_v2, use_self_healing=True)
        print(f"  filled_count: {r2.get('filled_count')}")
        print(f"  not_found: {r2.get('not_found')}")
        healed = [(k, info) for k, info in r2.get('filled', {}).items()
                  if info.get('strategy', '').startswith('healed:')]
        print(f"  healed (W111 自愈): {len(healed)} fields")
        for k, info in healed:
            print(f"    {k}: {info}")

        all_results.append({
            "scenario": name,
            "schema": schema.name,
            "validation": v,
            "filled_v1": r1.get('filled_count'),
            "filled_v2": r2.get('filled_count'),
            "healed_count": len(healed),
        })

    # 报告
    out_p = Path("D:/MG_MGX/outputs/w112_chained_form.json")
    out_p.write_text(json.dumps({
        "ts": _now(),
        "n_scenarios": len(scenarios),
        "scenarios": all_results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")
    print("=" * 60)


if __name__ == "__main__":
    demo()