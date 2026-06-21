"""MG W129 DOM 状态对比 — Agent错 vs 网站错 判定.

核心问题: "字段填错了, 是 Agent 的错还是网站的错?"

判定矩阵:
  | 填写前 DOM 存在 | 填写后 DOM 值 | 原因推断             |
  |----------------|---------------|---------------------|
  | ✓              | 值=期望       | 正常                |
  | ✓              | 值≠期望       | Agent 错 (填错了)   |
  | ✓              | 值为空        | 网站错 (不接受输入) |
  | ✓              | 值被重置      | 网站错 (JS 干预)    |
  | ✓              | DOM 消失      | 网站错 (动态移除)   |
  | ✗              | —             | 网站错 (字段不存在) |

判定输出:
  AGENT_ERROR   / WEBSITE_ERROR / AMBIGUOUS / OK
"""
from __future__ import annotations

import json
import time
import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ============================================================
# 判定结果
# ============================================================
class ErrorSource(Enum):
    OK            = "OK"            # 正常
    AGENT_ERROR   = "AGENT_ERROR"   # Agent 填错了
    WEBSITE_ERROR = "WEBSITE_ERROR" # 网站不接受/动态干预
    AMBIGUOUS     = "AMBIGUOUS"     # 判定不了
    NETWORK_ERROR = "NETWORK_ERROR" # 请求没发出去


@dataclass
class FieldState:
    """单个字段的状态快照."""
    field_id: str          # 字段标识 (name/id/label)
    selector_used: str     # 使用的选择器
    # DOM 存在性
    existed_before: bool  # 填写前 DOM 是否存在
    existed_after: bool   # 填写后 DOM 是否存在
    # 值
    value_before: str     # 填写前的值
    value_after: str      # 填写后的值 (由 Agent 填入)
    value_expected: str   # 期望填入的值
    # 属性
    readonly_after: bool  # 填写后变成 readonly?
    hidden_after: bool    # 填写后 hidden?
    validation_error: bool  # 填写后有 validation error?
    # 网络
    request_sent: bool    # 是否发出了网络请求


@dataclass
class FillResult:
    """填表操作的完整结果."""
    field_id: str
    source: ErrorSource
    confidence: float
    selector_used: str
    selector_still_valid: bool  # 选择器事后还指向原字段
    dom_changed: str            # "none" / "same" / "different"
    network_status: str         # "sent" / "failed" / "none"
    agent_behavior: str         # 对 Agent 的描述
    website_behavior: str      # 对网站的描述
    elapsed_ms: float


@dataclass
class ComparisonReport:
    """填写前后对比报告."""
    field_id: str
    expected: str
    actual: str
    source: ErrorSource
    confidence: float
    # 快照
    snapshot_before: dict  # 填写前 DOM 状态
    snapshot_after: dict  # 填写后 DOM 状态
    # 分析
    reason: str
    recommended_action: str


# ============================================================
# DOM 快照工具 (Playwright)
# ============================================================
def snapshot_field(page, selector: str) -> dict:
    """对单个字段做 DOM 快照.

    快照内容: 值 / visible / enabled / readonly / tagName / type / aria-invalid
    """
    try:
        el = page.query_selector(selector)
        if el is None:
            return {"existed": False, "error": "not found"}
        tag = el.evaluate("el => el.tagName.toLowerCase()")
        ftype = el.get_attribute("type") or ""
        return {
            "existed": True,
            "value": el.input_value() if tag in ("input", "textarea", "select") else el.inner_text(),
            "visible": el.is_visible(),
            "enabled": el.is_enabled(),
            "readonly": el.get_attribute("readonly") is not None,
            "hidden": not el.is_visible(),
            "tag": tag,
            "type": ftype,
            "id": el.get_attribute("id") or "",
            "name": el.get_attribute("name") or "",
            "placeholder": el.get_attribute("placeholder") or "",
            "aria_invalid": el.get_attribute("aria-invalid") or "false",
            "class": el.get_attribute("class") or "",
        }
    except Exception as e:
        return {"existed": False, "error": str(e)[:80]}


def snapshot_all_fields(page, fields: list[dict]) -> dict[str, dict]:
    """对多个字段同时做快照."""
    results = {}
    for f in fields:
        sel = f.get("selector") or f.get("css") or f.get("xpath", "")
        results[f["field_id"]] = snapshot_field(page, sel)
    return results


# ============================================================
# 核心对比判定
# ============================================================
def compare_and_judge(
    field_id: str,
    expected: str,
    snap_before: dict,
    snap_after: dict,
    selector_still_valid: bool = True,
    network_sent: bool = True,
) -> ComparisonReport:
    """填写前后对比 + 错误源判定."""

    existed_b = snap_before.get("existed", False)
    existed_a = snap_after.get("existed", False)
    value_b   = snap_before.get("value", "")
    value_a   = snap_after.get("value", "")
    readonly_a = snap_after.get("readonly", False)
    hidden_a   = snap_after.get("hidden", False)
    aria_inv   = snap_after.get("aria_invalid", "false") == "true"

    # ---- 正常 ----
    if (existed_b and existed_a and value_a == expected
            and not readonly_a and not hidden_a):
        return ComparisonReport(
            field_id=field_id, expected=expected, actual=value_a,
            source=ErrorSource.OK, confidence=1.0,
            snapshot_before=snap_before, snapshot_after=snap_after,
            reason="填写正确，字段正常",
            recommended_action="继续",
        )

    # ---- Agent 错 ----
    # DOM 存在 + 值填了但不是期望值 = Agent 填错了
    if (existed_b and existed_a
            and value_a not in ("", None)
            and value_a != expected
            and not readonly_a and not hidden_a):
        return ComparisonReport(
            field_id=field_id, expected=expected, actual=value_a,
            source=ErrorSource.AGENT_ERROR, confidence=0.88,
            snapshot_before=snap_before, snapshot_after=snap_after,
            reason=f"Agent 填入 '{value_a}' 而非期望 '{expected}'，"
                   f"DOM 正常接收输入，Agent 逻辑有误",
            recommended_action="修正 Agent 的字段映射或意图识别",
        )

    # ---- 网站错: 字段不存在 ----
    if existed_b and not existed_a:
        return ComparisonReport(
            field_id=field_id, expected=expected, actual="N/A",
            source=ErrorSource.WEBSITE_ERROR, confidence=0.95,
            snapshot_before=snap_before, snapshot_after=snap_after,
            reason="填写前字段存在，填写后 DOM 消失（网站 JS 动态移除）",
            recommended_action="在填写前先检查 DOM 是否持续存在，或换用 ARIA 选择器",
        )

    # ---- 网站错: 值被清空/重置 ----
    # value_b may be empty (pre-fill), but we know expected is non-empty if we tried to fill
    if (existed_b and existed_a
            and value_a in ("", None)
            and (expected or value_b)  # we intended to fill something
            and not readonly_a and not hidden_a):
        return ComparisonReport(
            field_id=field_id, expected=expected, actual=value_a or "空",
            source=ErrorSource.WEBSITE_ERROR, confidence=0.92,
            snapshot_before=snap_before, snapshot_after=snap_after,
            reason="Agent 填写后网站 JS 清空了字段值（可能是防机器人机制）",
            recommended_action="尝试 JS_INJECT 方式直接操作 DOM，或降低操作速度",
        )

    # ---- 网站错: 变成只读 ----
    if existed_b and existed_a and readonly_a:
        return ComparisonReport(
            field_id=field_id, expected=expected, actual=value_a,
            source=ErrorSource.WEBSITE_ERROR, confidence=0.98,
            snapshot_before=snap_before, snapshot_after=snap_after,
            reason="填写后字段变为 readonly，网站阻止了输入",
            recommended_action="在 readonly 之前就填写，或先解除限制",
        )

    # ---- 网站错: 隐藏 ----
    if existed_b and existed_a and hidden_a:
        return ComparisonReport(
            field_id=field_id, expected=expected, actual="HIDDEN",
            source=ErrorSource.WEBSITE_ERROR, confidence=0.90,
            snapshot_before=snap_before, snapshot_after=snap_after,
            reason="填写后字段被隐藏（display:none / visibility:hidden）",
            recommended_action="检查网站的动态显示逻辑",
        )

    # ---- 网站错: validation error ----
    if aria_inv:
        return ComparisonReport(
            field_id=field_id, expected=expected, actual=value_a,
            source=ErrorSource.WEBSITE_ERROR, confidence=0.85,
            snapshot_before=snap_before, snapshot_after=snap_after,
            reason="网站报告字段验证失败（aria-invalid=true）",
            recommended_action="检查填写格式是否符合网站要求",
        )

    # ---- 网络错 ----
    if not network_sent:
        return ComparisonReport(
            field_id=field_id, expected=expected, actual=value_a,
            source=ErrorSource.NETWORK_ERROR, confidence=0.80,
            snapshot_before=snap_before, snapshot_after=snap_after,
            reason="网络请求未发出，可能是选择器失效或页面卡死",
            recommended_action="触发 W128 健康探测，选择器回退",
        )

    # ---- 模糊 ----
    return ComparisonReport(
        field_id=field_id, expected=expected, actual=value_a,
        source=ErrorSource.AMBIGUOUS, confidence=0.5,
        snapshot_before=snap_before, snapshot_after=snap_after,
        reason="无法明确判定: DOM 存在但情况不符合上述任一模式",
        recommended_action="人工介入排查",
    )


def compare_all_fields(
    snap_before: dict[str, dict],
    snap_after:  dict[str, dict],
    expected_values: dict[str, str],
    selector_validity: dict[str, bool] | None = None,
    network_sent: bool = True,
) -> list[ComparisonReport]:
    """对所有字段做对比，返回报告列表."""
    reports = []
    for fid, expected in expected_values.items():
        before = snap_before.get(fid, {"existed": False})
        after  = snap_after.get(fid,  {"existed": False})
        sel_ok = (selector_validity or {}).get(fid, True)
        r = compare_and_judge(fid, expected, before, after, sel_ok, network_sent)
        reports.append(r)
    return reports


# ============================================================
# 分析汇总
# ============================================================
def summarize_reports(reports: list[ComparisonReport]) -> dict:
    """对多个字段报告做汇总."""
    counts = {s: 0 for s in ErrorSource}
    for r in reports:
        counts[r.source] += 1

    # Agent 错还是网站错?
    if counts[ErrorSource.AGENT_ERROR] > 0:
        verdict = "AGENT_ERROR"
        action  = "修正 Agent 意图识别或字段映射逻辑"
    elif counts[ErrorSource.WEBSITE_ERROR] > 0:
        verdict = "WEBSITE_ERROR"
        action  = "Agent 无责，触发选择器回退或降速"
    elif counts[ErrorSource.NETWORK_ERROR] > 0:
        verdict = "NETWORK_ERROR"
        action  = "触发 W128 健康探测"
    elif counts[ErrorSource.AMBIGUOUS] > 0:
        verdict = "AMBIGUOUS"
        action  = "人工介入"
    else:
        verdict = "OK"
        action  = "正常"

    return {
        "verdict": verdict,
        "total_fields": len(reports),
        "breakdown": {s.value: c for s, c in counts.items() if c > 0},
        "recommended_action": action,
        "reports": [
            {
                "field": r.field_id,
                "source": r.source.value,
                "confidence": f"{r.confidence:.0%}",
                "expected": r.expected,
                "actual": r.actual,
                "reason": r.reason,
            }
            for r in reports
        ],
    }


# ============================================================
# Demo (纯逻辑，无浏览器依赖)
# ============================================================
def demo():
    print("=" * 60)
    print("MG W129 DOM 状态对比 Demo")
    print("=" * 60)

    # 模拟 6 种场景
    scenarios = [
        {
            "name": "场景1: 正常",
            "snap_before": {"value": "", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "snap_after":  {"value": "张三", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "expected": "张三",
            "network": True,
        },
        {
            "name": "场景2: Agent 填错",
            "snap_before": {"value": "", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "snap_after":  {"value": "李四", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "expected": "王五",
            "network": True,
        },
        {
            "name": "场景3: 网站 JS 清空",
            "snap_before": {"value": "", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "snap_after":  {"value": "", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "expected": "张三",
            "network": True,
        },
        {
            "name": "场景4: 字段变只读",
            "snap_before": {"value": "", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "snap_after":  {"value": "", "existed": True, "readonly": True,  "hidden": False, "aria_invalid": "false"},
            "expected": "张三",
            "network": True,
        },
        {
            "name": "场景5: DOM 消失",
            "snap_before": {"value": "", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "snap_after":  {"existed": False, "error": "not found"},
            "expected": "张三",
            "network": True,
        },
        {
            "name": "场景6: 网站 validation 报错",
            "snap_before": {"value": "", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},
            "snap_after":  {"value": "abc", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "true"},
            "expected": "123",
            "network": True,
        },
    ]

    print()
    for sc in scenarios:
        r = compare_and_judge(
            field_id="test_field",
            expected=sc["expected"],
            snap_before=sc["snap_before"],
            snap_after=sc["snap_after"],
            network_sent=sc["network"],
        )
        icon = {"OK": "✓", "AGENT_ERROR": "🤖✗", "WEBSITE_ERROR": "🌐✗",
                "NETWORK_ERROR": "📡✗", "AMBIGUOUS": "?"}.get(r.source.value, "?")
        print(f"  {icon} {sc['name']}")
        print(f"     判定: {r.source.value} ({r.confidence:.0%})")
        print(f"     原因: {r.reason}")
        print(f"     行动: {r.recommended_action}")
        print()

    # 批量汇总
    print("批量汇总:")
    all_snaps_b = [{"value": "", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"}] * 4
    all_snaps_a = [
        {"value": "张三", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},  # 正常
        {"value": "李四", "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},  # Agent错
        {"value": "",    "existed": True, "readonly": False, "hidden": False, "aria_invalid": "false"},  # JS清空
        {"value": "",    "existed": True, "readonly": True,  "hidden": False, "aria_invalid": "false"},  # 只读
    ]
    reports = [
        compare_and_judge(f"field_{i}", "张三",
                          all_snaps_b[i], all_snaps_a[i], True, True)
        for i in range(4)
    ]
    summary = summarize_reports(reports)
    print(f"  判定: {summary['verdict']} — {summary['recommended_action']}")
    print(f"  明细: {summary['breakdown']}")


if __name__ == "__main__":
    demo()
