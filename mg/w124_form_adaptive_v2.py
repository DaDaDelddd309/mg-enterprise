"""MG W124 表单自适应填充 v2 (Business-Level Adaptive Form Filling).

核心问题: W111/W112 是字段级自适应, 同一个网站改版后还能填.
但 W124 要解决的是: 不同网站长得完全不一样, 却填的是同一个业务逻辑.
例如:
  - 网站A: [请假类型] [开始日期] [结束日期] [原因]  (4字段)
  - 网站B: [日期范围] [天数] [类型] [事由]            (4字段, 但映射完全不同)
  - 网站C: [leave_type] [from] [to] [notes]          (英文字段名)

W124 要解决: 业务层抽象 → 字段映射 → 跨版本一致性.

架构:
  AdaptiveFormFillerV2
    ├── recognize_intent(query)          → 识别业务意图 (复用 W123 PatternLibrary)
    ├── detect_form_fields(session)       → 探测页面表单字段 (W111 FormFieldDetector)
    ├── build_field_mapping(intent, fields) → 建立业务字段 → HTML字段映射
    ├── fill_with_mapping(session, mapping) → 用映射真填 (W121 自愈管道)
    └── validate_completion(session)       → 验证填写完整性

关键设计:
  1. 业务层抽象: leave_request 有 {leave_type, start_date, end_date, reason}
  2. 字段映射: 业务字段 → 页面字段 (多对一映射, 带置信度)
  3. 跨版本: 同意图的多个映射方案, 哪个能用试哪个
  4. 版本感知: 记录历史映射, 新页面优先复用
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# W111 的自适应选择器
# W123 的模式库
import sys
_mg_path = str(Path(__file__).parent.parent)
if _mg_path not in sys.path:
    sys.path.insert(0, _mg_path)

from mg.w111_selector_real import (
    SelfHealingSelector, FormFieldDetector, parse_html
)
from mg.w112_chained_form import ConditionEngine
from mg.w123_pattern_library import PatternLibrary, get_default_patterns, EntityExtractor


# ============================================================
# 业务字段抽象
# ============================================================
@dataclass
class BusinessField:
    """业务层抽象字段."""
    name: str           # "leave_type" / "start_date" / "reason"
    label: str          # 显示名
    value_type: str     # "str" / "date" / "money" / "select"
    required: bool = True
    options: list[str] = field(default_factory=list)  # select 类型
    description: str = ""


# ============================================================
# 字段映射
# ============================================================
@dataclass
class FieldMapping:
    """业务字段 → HTML 字段映射."""
    business_field: str
    html_field_name: str    # name 属性
    html_field_id: str      # id 属性
    html_label_text: str    # label 文本
    html_selectors: list[str]  # 候选 CSS selectors
    confidence: float = 0.0  # 映射置信度 0.0-1.0
    matched_by: str = ""       # "label_text" / "name_attr" / "placeholder" / "aria_label"
    filled: bool = False
    fill_value: Any = None


@dataclass
class FormMappingResult:
    """完整表单映射结果."""
    business_intent: str
    site_fingerprint: str   # URL + 表单结构 hash
    field_mappings: list[FieldMapping]
    unmapped_business_fields: list[str] = field(default_factory=list)
    confidence: float = 0.0
    mapping_strategy: str = ""  # "exact" / "fuzzy" / "fallback"
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "business_intent": self.business_intent,
            "site_fingerprint": self.site_fingerprint[:32] + "...",
            "confidence": round(self.confidence, 4),
            "mapping_strategy": self.mapping_strategy,
            "elapsed_ms": round(self.elapsed_ms, 4),
            "fields_mapped": len([m for m in self.field_mappings if m.filled]),
            "fields_total": len(self.field_mappings),
            "unmapped": self.unmapped_business_fields,
        }


# ============================================================
# 业务意图注册表
# ============================================================
BUSINESS_FIELDS: dict[str, list[BusinessField]] = {
    "请假申请": [
        BusinessField("leave_type", "请假类型", "select",
                      options=["事假", "病假", "年假", "婚假", "产假"]),
        BusinessField("start_date", "开始日期", "date"),
        BusinessField("end_date", "结束日期", "date"),
        BusinessField("days", "请假天数", "str"),
        BusinessField("reason", "请假原因", "str"),
        BusinessField("agent", "代办人", "str", required=False),
    ],
    "费用报销": [
        BusinessField("amount", "报销金额", "money"),
        BusinessField("category", "费用类型", "select",
                      options=["差旅", "交通", "餐饮", "办公", "通讯", "其他"]),
        BusinessField("date", "发生日期", "date"),
        BusinessField("description", "费用说明", "str"),
        BusinessField("receipt", "发票", "file", required=False),
    ],
    "登录流程": [
        BusinessField("username", "用户名", "str"),
        BusinessField("password", "密码", "str"),
        BusinessField("verify_code", "验证码", "str", required=False),
    ],
    "订单查询": [
        BusinessField("order_id", "订单号", "str"),
        BusinessField("phone", "手机号", "str", required=False),
    ],
    "客服工单": [
        BusinessField("title", "问题标题", "str"),
        BusinessField("category", "问题类别", "select",
                      options=["售后", "咨询", "投诉", "建议", "其他"]),
        BusinessField("description", "问题描述", "str"),
        BusinessField("attachment", "附件", "file", required=False),
    ],
    "预约会议": [
        BusinessField("title", "会议标题", "str"),
        BusinessField("datetime", "会议时间", "date"),
        BusinessField("attendees", "参会人", "str"),
        BusinessField("platform", "会议平台", "select",
                      options=["线下", "腾讯会议", "Zoom", "飞书", "其他"], required=False),
    ],
    "账号注册": [
        BusinessField("phone", "手机号", "str"),
        BusinessField("verify_code", "验证码", "str"),
        BusinessField("password", "密码", "str"),
        BusinessField("nickname", "昵称", "str", required=False),
    ],
    "招聘发布": [
        BusinessField("title", "职位名称", "str"),
        BusinessField("department", "部门", "str"),
        BusinessField("description", "职位描述", "str"),
        BusinessField("requirements", "任职要求", "str"),
        BusinessField("salary_range", "薪资范围", "str", required=False),
    ],
}


# ============================================================
# 核心: 业务级自适应表单填充器
# ============================================================
class AdaptiveFormFillerV2:
    """业务级自适应表单填充 v2.

    核心流程:
      1. 识别业务意图 (W123 PatternLibrary)
      2. 探测页面表单字段 (W111 FormFieldDetector)
      3. 建立字段映射 (label/name/placeholder/aria 多维匹配)
      4. 实体注入 (从 query 提取 entities, 填入)
      5. 自愈填写 (W121 SelfHealingPipeline)

    用法:
      filler = AdaptiveFormFillerV2()

      # 设置业务意图 (从 query 识别)
      intent = filler.recognize_intent("我想请3天假, 从6月20到22号")
      print(f"识别到: {intent}")

      # 探测页面表单
      html = browser_op.get_html()
      form_fields = filler.detect_form_fields(html)

      # 建立映射
      mapping_result = filler.build_field_mapping(
          intent="请假申请",
          form_html=html,
          form_fields=form_fields,
      )
      print(f"映射置信度: {mapping_result.confidence:.2f}")

      # 注入实体
      entities = filler.extract_entities("我想请3天假, 从6月20到22号")
      mapping_result = filler.inject_entities(mapping_result, entities)

      # 真填
      fill_result = filler.fill(session, browser_op, mapping_result)
      print(f"填写结果: {fill_result}")
    """

    def __init__(self):
        self.pattern_library = PatternLibrary()
        for p in get_default_patterns():
            self.pattern_library.add_pattern(p)
        self.entity_extractor = EntityExtractor()
        self._mapping_cache: dict[str, FormMappingResult] = {}
        self._condition_engine = ConditionEngine()

    def recognize_intent(self, query: str) -> str:
        """从自然语言识别业务意图.

        返回最可能的业务意图名称 (如 "请假申请").
        """
        results = self.pattern_library.best_match(query, top_k=3)
        if results and results[0].score >= 0.2:
            return results[0].pattern.name
        # fallback: 关键词直接匹配
        for intent_name in BUSINESS_FIELDS:
            intent_keywords = {
                "请假申请": ["请假", "请假申请", "请个假"],
                "费用报销": ["报销", "报销申请", "报销发票"],
                "登录流程": ["登录", "登陆"],
                "订单查询": ["订单", "查订单", "快递", "物流"],
                "客服工单": ["工单", "客服", "投诉", "问题反馈"],
                "预约会议": ["会议", "开会", "日程"],
                "账号注册": ["注册", "新账号", "signup"],
                "招聘发布": ["招聘", "职位", "job", "resume"],
            }
            keywords = intent_keywords.get(intent_name, [])
            if any(kw in query for kw in keywords):
                return intent_name
        return "unknown"

    def extract_entities(self, query: str) -> dict[str, list[str]]:
        """从 query 提取业务实体."""
        return self.entity_extractor.extract_to_dict(query)

    def detect_form_fields(self, html: str) -> list[dict]:
        """探测 HTML 表单字段 (复用 W111)."""
        soup = parse_html(html)
        return FormFieldDetector.detect(soup)

    def build_field_mapping(
        self,
        intent: str,
        form_html: str,
        form_fields: list[dict],
    ) -> FormMappingResult:
        """建立业务字段 → HTML 字段映射.

        核心: 多维匹配
          - label 文本匹配 (中文 + 英文)
          - name 属性匹配
          - placeholder 匹配
          - aria-label 匹配
          - 字段类型匹配 (date / money / select)
        """
        t0 = time.perf_counter()
        business_fields = BUSINESS_FIELDS.get(intent, [])
        soup = parse_html(form_html)

        mappings: list[FieldMapping] = []
        unmapped: list[str] = []

        for bf in business_fields:
            # 找所有候选 HTML 字段
            candidates = self._find_candidates(bf, form_fields, soup)
            if candidates:
                # 选置信度最高的
                best = max(candidates, key=lambda c: c.confidence)
                mappings.append(best)
            else:
                unmapped.append(bf.name)

        # 计算整体置信度
        if business_fields:
            confidence = len(mappings) / len(business_fields)
        else:
            confidence = 0.0

        # site fingerprint
        fingerprint = self._fingerprint(form_html)

        result = FormMappingResult(
            business_intent=intent,
            site_fingerprint=fingerprint,
            field_mappings=mappings,
            unmapped_business_fields=unmapped,
            confidence=confidence,
            mapping_strategy="label_name_placeholder" if mappings else "none",
            elapsed_ms=(time.perf_counter() - t0) * 1000,
        )
        return result

    def _find_candidates(
        self,
        bf: BusinessField,
        form_fields: list[dict],
        soup: Any,
    ) -> list[FieldMapping]:
        """多维匹配找候选映射."""
        candidates = []

        # 中文标签 → 英文标签映射
        label_aliases = {
            "请假类型": ["leave_type", "leaveType", "type", "leave_type"],
            "开始日期": ["start_date", "startDate", "begin", "from", "from_date"],
            "结束日期": ["end_date", "endDate", "to", "end", "to_date"],
            "请假天数": ["days", "day", "duration", "leave_days"],
            "请假原因": ["reason", "note", "description", "memo", "reason", "事由"],
            "报销金额": ["amount", "money", "fee", "cost", "金额"],
            "费用类型": ["category", "type", "费用类别"],
            "费用说明": ["description", "note", "memo", "说明"],
            "发生日期": ["date", "expense_date", "发生日期"],
            "用户名": ["username", "user", "account", "login", "name"],
            "密码": ["password", "pwd", "pass", "密码"],
            "验证码": ["verify_code", "code", "captcha", "验证码"],
            "问题标题": ["title", "subject", "issue_title", "问题标题"],
            "问题类别": ["category", "type", "issue_type", "分类"],
            "问题描述": ["description", "content", "detail", "描述"],
            "会议标题": ["title", "meeting_title", "会议名称"],
            "会议时间": ["datetime", "meeting_time", "time", "start"],
            "参会人": ["attendees", "participants", "members", "参会人"],
            "职位名称": ["title", "job_title", "position", "职位"],
        }

        # 目标 name/label/placeholder 值
        targets = [bf.name, bf.label]
        targets.extend(label_aliases.get(bf.name, []))
        if bf.options:
            targets.extend(bf.options)

        for ff in form_fields:
            ff_name = ff.get("name") or ""
            ff_id = ff.get("id") or ""
            ff_label = ff.get("label_text") or ""
            ff_placeholder = ff.get("placeholder") or ""
            ff_type = ff.get("type") or ff.get("tag", "")

            score = 0.0
            matched_by = ""

            # 1. label 文本匹配 (最高权重)
            for target in targets:
                if target in ff_label or ff_label in target:
                    score = max(score, 0.9)
                    matched_by = "label_text"
                    break

            # 2. name 属性匹配
            for target in [bf.name]:
                if target in ff_name or ff_name in target:
                    score = max(score, 0.85)
                    matched_by = "name_attr"
                    break

            # 3. id 匹配
            for target in targets:
                if target in ff_id or ff_id in target:
                    score = max(score, 0.8)
                    matched_by = "id_attr"
                    break

            # 4. placeholder 匹配
            for target in targets:
                if target in ff_placeholder:
                    score = max(score, 0.7)
                    matched_by = "placeholder"
                    break

            # 5. 类型匹配加成 (date → input[type=date])
            if bf.value_type == "date" and "date" in ff_type:
                score = max(score, 0.75)

            if score > 0:
                candidates.append(FieldMapping(
                    business_field=bf.name,
                    html_field_name=ff_name,
                    html_field_id=ff_id,
                    html_label_text=ff_label,
                    html_selectors=[f"[name='{ff_name}']", f"#{ff_id}", ff_label],
                    confidence=score,
                    matched_by=matched_by,
                ))

        return candidates

    def inject_entities(
        self,
        mapping_result: FormMappingResult,
        entities: dict[str, list[str]],
    ) -> FormMappingResult:
        """把提取的实体注入映射, 确定每个字段的填值."""
        # entity → 业务字段名 映射
        entity_to_field = {
            "date": ["start_date", "end_date", "date"],
            "days": ["days"],
            "hours": ["days"],
            "money": ["amount"],
            "phone": ["phone", "username"],
            "email": ["username"],
        }

        for mapping in mapping_result.field_mappings:
            if mapping.filled:
                continue
            bf_name = mapping.business_field
            # 找对应实体
            for entity_type, field_names in entity_to_field.items():
                if bf_name in field_names and entity_type in entities:
                    val = entities[entity_type][0]  # 取第一个
                    mapping.fill_value = val
                    mapping.filled = True
                    break

        # 对 select 类型填充默认值
        for mapping in mapping_result.field_mappings:
            if mapping.filled:
                continue
            business_fields = BUSINESS_FIELDS.get(mapping_result.business_intent, [])
            for bf in business_fields:
                if bf.name == mapping.business_field and bf.options:
                    # 选第一个 option
                    mapping.fill_value = bf.options[0]
                    mapping.filled = True
                    break

        return mapping_result

    def fill(
        self,
        session: Any,
        browser_op: Any,
        mapping_result: FormMappingResult,
    ) -> dict:
        """真填表单 (复用 W121 自愈管道 + W111 选择器)."""
        soup = parse_html(browser_op.evaluate(session, "return document.documentElement.outerHTML").data.get("result", ""))
        selector = SelfHealingSelector()
        filled = []
        failed = []

        for mapping in mapping_result.field_mappings:
            if not mapping.filled:
                continue

            value = mapping.fill_value
            ff_name = mapping.html_field_name
            ff_id = mapping.html_field_id

            # 尝试多种 selector
            filled_now = False
            for sel_str in [f"[name='{ff_name}']", f"#{ff_id}", f"[id='{ff_id}']"]:
                try:
                    if browser_op.fill(session, sel_str, str(value)).success:
                        filled.append({
                            "field": mapping.business_field,
                            "html": sel_str,
                            "value": str(value)[:50],
                            "matched_by": mapping.matched_by,
                        })
                        filled_now = True
                        break
                except Exception:
                    continue

            if not filled_now:
                # 用 W111 自愈 selector
                try:
                    label = mapping.html_label_text
                    r = selector.find(soup, f"[name='{ff_name}']",
                                      original_attrs={"name": ff_name},
                                      fallback_text=label,
                                      fallback_aria=("aria-label", label))
                    if r.element is not None:
                        tag = r.element.name if hasattr(r.element, "name") else ""
                        if tag == "input":
                            browser_op.fill(session, f"[name='{ff_name}']", str(value))
                            filled.append({
                                "field": mapping.business_field,
                                "value": str(value)[:50],
                                "healed": True,
                                "strategy": r.healed_from,
                            })
                            filled_now = True
                except Exception:
                    pass

            if not filled_now:
                failed.append(mapping.business_field)

        return {
            "intent": mapping_result.business_intent,
            "filled_count": len(filled),
            "failed_count": len(failed),
            "filled": filled,
            "failed": failed,
            "confidence": mapping_result.confidence,
        }

    def _fingerprint(self, html: str) -> str:
        """生成表单 fingerprint (用于缓存映射)."""
        import hashlib
        # 简化: 用 form 结构 hash
        key_fields = []
        soup = parse_html(html)
        for el in soup.find_all(["input", "select", "textarea"])[:10]:
            key_fields.append({
                "n": el.get("name", ""),
                "t": el.get("type", el.name),
            })
        return hashlib.md5(json.dumps(key_fields, sort_keys=True).encode()).hexdigest()


# ============================================================
# 演示
# ============================================================
def demo():
    """演示业务级自适应表单填充."""
    print("=" * 60)
    print("MG W124 表单自适应填充 v2 演示")
    print("=" * 60)

    filler = AdaptiveFormFillerV2()

    # 演示1: 业务意图识别
    test_queries = [
        "我想请3天假, 从6月20到22号",
        "报销5000元发票",
        "登录系统",
        "查一下快递到哪了",
        "提交一个客服工单",
    ]
    print("\n[1] 业务意图识别:")
    for q in test_queries:
        intent = filler.recognize_intent(q)
        entities = filler.extract_entities(q)
        print(f"  query: {q!r}")
        print(f"  → intent={intent}, entities={entities}")

    # 演示2: 字段映射
    print("\n[2] 字段映射 (模拟两个不同网站的请假表单):")

    # 网站A: 标准4字段
    html_a = """
    <form>
      <label for="leave_type">请假类型</label>
      <select name="leave_type" id="leave_type"><option>事假</option></select>
      <label for="start">开始日期</label>
      <input type="date" name="start" id="start">
      <label for="end">结束日期</label>
      <input type="date" name="end" id="end">
      <label for="reason">请假原因</label>
      <textarea name="reason" id="reason"></textarea>
      <button type="submit">提交</button>
    </form>
    """

    # 网站B: 完全不同字段名
    html_b = """
    <form>
      <label>Type</label>
      <select name="type"><option>病假</option></select>
      <label>From:</label>
      <input type="date" name="from_date">
      <label>To:</label>
      <input type="date" name="to_date">
      <label>Days:</label>
      <input type="number" name="day_count">
      <label>Notes:</label>
      <textarea name="notes"></textarea>
      <button>Submit</button>
    </form>
    """

    for site_name, html in [("网站A (标准字段)", html_a), ("网站B (英文字段)", html_b)]:
        form_fields = filler.detect_form_fields(html)
        mapping = filler.build_field_mapping("请假申请", html, form_fields)
        print(f"\n  {site_name}:")
        print(f"    映射置信度: {mapping.confidence:.2f}")
        print(f"    策略: {mapping.mapping_strategy}")
        for m in mapping.field_mappings:
            print(f"    - {m.business_field} → [{m.matched_by}] {m.html_field_name} "
                  f"(conf={m.confidence:.2f})")
        if mapping.unmapped_business_fields:
            print(f"    未映射: {mapping.unmapped_business_fields}")

    # 演示3: 注入实体
    print("\n[3] 实体注入 + 填值:")
    form_fields = filler.detect_form_fields(html_a)
    mapping = filler.build_field_mapping("请假申请", html_a, form_fields)
    entities = filler.extract_entities("我想请3天假, 从2024-06-20到2024-06-22")
    mapping = filler.inject_entities(mapping, entities)
    print(f"  entities: {entities}")
    print(f"  填写计划:")
    for m in mapping.field_mappings:
        if m.filled:
            print(f"    ✓ {m.business_field} = {m.fill_value!r}")

    # 导出
    out_p = Path("D:/MG_MGX/outputs/w124_form_v2.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    demo_out = {
        "intent_recognition": {q: filler.recognize_intent(q) for q in test_queries},
        "site_a_mapping": filler.build_field_mapping("请假申请", html_a, filler.detect_form_fields(html_a)).to_dict(),
        "site_b_mapping": filler.build_field_mapping("请假申请", html_b, filler.detect_form_fields(html_b)).to_dict(),
    }
    out_p.write_text(json.dumps(demo_out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()
