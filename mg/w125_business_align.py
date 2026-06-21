"""MG W125 业务流自矫正 + 对齐模块 (Business Flow Self-Correction).

核心问题: 执行中途发现"以为在填请假单, 实际是调岗申请"怎么办?
一根筋的 Agent 会继续填完, 提交后才发现不对.
强适配的 Agent 应该: 检测偏离 → 暂停 → 重新对齐意图 → 重规划.

架构:
  BusinessFlowAligner
    ├── align(query, current_page_state)        → 实时对齐检测
    ├── detect_deviation(expected, actual)     → 偏离检测
    ├── rollback_to_checkpoint()               → 回滚到检查点
    ├── replan(new_intent)                     → 重新规划
    └── execute_with_guardrails()             → 带护栏的执行

关键设计:
  1. 检查点 (Checkpoint): 每步执行后保存状态快照
  2. 偏离信号: 页面标题变化 / URL变化 / 表单字段不匹配
  3. 意图重评: 偏离时用 W123 PatternLibrary 重新分析 query
  4. 回滚重规划: 回退到上一步, 用新意图重新执行
  5. 多级置信度: HIGH(继续) / MEDIUM(警告) / LOW(重规划) / CRITICAL(回滚)

真实场景:
  - 填表时发现页面跳到了另一个系统
  - 识别到当前页面是"调岗申请"而非"请假申请"
  - 提交后发现字段不对 (如: 金额单位错了)
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

import sys
_mg_path = str(Path(__file__).parent.parent)
if _mg_path not in sys.path:
    sys.path.insert(0, _mg_path)

from mg.w123_pattern_library import PatternLibrary, get_default_patterns


# ============================================================
# 偏离置信度级别
# ============================================================
class AlignmentLevel(str, Enum):
    HIGH = "high"         # 完美对齐, 继续执行
    MEDIUM = "medium"     # 轻微偏离, 发警告继续
    LOW = "low"          # 明显偏离, 需要重规划
    CRITICAL = "critical"  # 完全错误, 必须回滚


# ============================================================
# 检查点
# ============================================================
@dataclass
class Checkpoint:
    """执行检查点."""
    step_id: int
    step_name: str
    timestamp: float
    url: str = ""
    title: str = ""
    form_state: dict = field(default_factory=dict)  # 表单字段值
    filled_values: dict = field(default_factory=dict)  # 已填值
    screenshot_path: str = ""
    notes: str = ""


# ============================================================
# 偏离检测信号
# ============================================================
@dataclass
class DeviationSignal:
    """偏离信号."""
    signal_type: str  # "url_mismatch" / "title_mismatch" / "intent_mismatch" / "field_mismatch" / "value_mismatch"
    severity: AlignmentLevel
    expected: Any
    actual: Any
    description: str
    suggestion: str  # 建议操作


# ============================================================
# 对齐检测器
# ============================================================
class AlignmentDetector:
    """实时对齐检测.

    在每步执行后调用, 检测是否偏离预期.
    """

    def __init__(self, pattern_library: Optional[PatternLibrary] = None):
        self.pattern_library = pattern_library or PatternLibrary()
        for p in get_default_patterns():
            self.pattern_library.add_pattern(p)

    def detect(
        self,
        expected_intent: str,
        current_url: str,
        current_title: str,
        current_html: str,
        user_query: str,
    ) -> list[DeviationSignal]:
        """综合检测偏离.

        Returns:
            list of deviation signals, empty = HIGH alignment
        """
        signals = []

        # 1. URL 级别偏离检测
        url_signal = self._check_url(expected_intent, current_url)
        if url_signal:
            signals.append(url_signal)

        # 2. 标题级别偏离检测
        title_signal = self._check_title(expected_intent, current_title)
        if title_signal:
            signals.append(title_signal)

        # 3. 意图重新评估 (关键!)
        intent_signal = self._check_intent_realignment(
            expected_intent, user_query, current_title, current_html
        )
        if intent_signal:
            signals.append(intent_signal)

        # 4. 表单字段偏离 (如果已经有填过值, 检测字段是否还匹配)
        # (由调用方注入)

        return signals

    def _check_url(self, expected_intent: str, current_url: str) -> Optional[DeviationSignal]:
        """URL 级别检测."""
        # 各意图的预期 URL 关键词
        intent_urls = {
            "登录流程": ["/login", "/signin", "/auth", "/oauth"],
            "请假申请": ["/leave", "/vacation", "/absence", "/请假"],
            "费用报销": ["/expense", "/reimburse", "/报销", "/claim"],
            "订单查询": ["/order", "/orders", "/快递", "/物流"],
            "客服工单": ["/support", "/ticket", "/客服", "/工单"],
            "预约会议": ["/meeting", "/calendar", "/会议", "/schedule"],
            "账号注册": ["/register", "/signup", "/join", "/注册"],
            "招聘发布": ["/job", "/recruit", "/career", "/招聘"],
            "数据导出": ["/report", "/export", "/data", "/报表"],
            "电商下单": ["/cart", "/checkout", "/order/confirm", "/下单"],
        }
        expected_paths = intent_urls.get(expected_intent, [])
        if not expected_paths:
            return None

        url_lower = current_url.lower()
        matched = any(p in url_lower for p in expected_paths)

        if not matched:
            return DeviationSignal(
                signal_type="url_mismatch",
                severity=AlignmentLevel.LOW,
                expected=f"URL含 {expected_paths}",
                actual=current_url,
                description=f"当前 URL 不匹配预期意图 {expected_intent}",
                suggestion=f"检测到页面已离开 {expected_intent} 相关页面",
            )
        return None

    def _check_title(self, expected_intent: str, current_title: str) -> Optional[DeviationSignal]:
        """标题级别检测."""
        # 严重偏离的关键词 (出现在错误意图的标题中)
        deviation_keywords = {
            "请假申请": ["调岗", "入职", "离职", "转正", "绩效"],
            "费用报销": ["预算", "工资", "个税", "考勤"],
            "登录流程": ["欢迎", "首页", "Dashboard"],  # 已登录
            "订单查询": ["购物车", "商品详情"],
            "客服工单": ["订单", "退款", "投诉进度"],
        }
        bad_keywords = deviation_keywords.get(expected_intent, [])
        title_lower = current_title.lower()

        for kw in bad_keywords:
            if kw in title_lower:
                return DeviationSignal(
                    signal_type="title_mismatch",
                    severity=AlignmentLevel.CRITICAL,
                    expected=f"标题不含 {bad_keywords}",
                    actual=current_title,
                    description=f"检测到标题包含 [{kw}], 可能已跳转到不相关的业务页面",
                    suggestion=f"立即暂停, 重新确认用户意图",
                )
        return None

    def _check_intent_realignment(
        self,
        expected_intent: str,
        user_query: str,
        current_title: str,
        current_html: str,
    ) -> Optional[DeviationSignal]:
        """意图重新对齐 (关键模块!).

        当用户说"请假", 但页面跳到了"调岗申请", 这里要检测出来.
        """
        # 合并 query + title + html 前 200 字符, 重新识别
        combined = f"{user_query} {current_title} {current_html[:500]}"
        results = self.pattern_library.best_match(combined, top_k=3)

        if not results:
            return None

        top_intent = results[0].pattern.name
        top_score = results[0].score

        if top_intent != expected_intent and top_score > 0.4:
            # 意图不匹配!
            return DeviationSignal(
                signal_type="intent_mismatch",
                severity=AlignmentLevel.CRITICAL if top_score > 0.6 else AlignmentLevel.LOW,
                expected=expected_intent,
                actual=top_intent,
                description=f"重新分析后: 最可能的意图是 [{top_intent}] (score={top_score:.2f}), "
                            f"与当前执行意图 [{expected_intent}] 不符",
                suggestion=f"建议回滚到上一步检查点, 重新执行 [{top_intent}]",
            )
        return None

    def overall_level(self, signals: list[DeviationSignal]) -> AlignmentLevel:
        """综合置信度级别."""
        if not signals:
            return AlignmentLevel.HIGH
        severities = [s.severity for s in signals]
        if AlignmentLevel.CRITICAL in severities:
            return AlignmentLevel.CRITICAL
        if AlignmentLevel.LOW in severities:
            return AlignmentLevel.LOW
        if AlignmentLevel.MEDIUM in severities:
            return AlignmentLevel.MEDIUM
        return AlignmentLevel.HIGH


# ============================================================
# 业务流自矫正器 (核心)
# ============================================================
@dataclass
class CorrectionDecision:
    """矫正决策."""
    action: str  # "continue" / "warn" / "replan" / "rollback" / "abort"
    level: AlignmentLevel
    signals: list[DeviationSignal]
    new_intent: Optional[str] = None
    rollback_to_step: Optional[int] = None
    message: str = ""
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "level": self.level.value,
            "new_intent": self.new_intent,
            "rollback_to_step": self.rollback_to_step,
            "message": self.message,
            "confidence": round(self.confidence, 4),
            "signals": [
                {"type": s.signal_type, "severity": s.severity.value,
                 "desc": s.description, "suggestion": s.suggestion}
                for s in self.signals
            ],
        }


class BusinessFlowAligner:
    """业务流自矫正 + 对齐模块.

    核心流程:
      1. 每步执行后调用 check_and_decide()
      2. AlignmentDetector 检测偏离
      3. CorrectionDecider 根据置信度做决策
      4. 执行: continue / warn / replan / rollback / abort

    用法:
      aligner = BusinessFlowAligner(expected_intent="请假申请")

      # 每步执行后
      decision = aligner.check_and_decide(
          step_id=1,
          step_name="fill_leave_type",
          current_url=session.url,
          current_title=page.title(),
          current_html=page.content(),
          user_query="我想请假三天",
      )

      if decision.action == "rollback":
          print(f"检测到偏离: {decision.message}")
          # 回滚
          rollback(decision.rollback_to_step)
          # 重新执行新意图
      elif decision.action == "continue":
          print("对齐, 继续")
    """

    def __init__(
        self,
        expected_intent: str,
        user_query: str = "",
        max_checkpoints: int = 10,
    ):
        self.expected_intent = expected_intent
        self.user_query = user_query
        self.detector = AlignmentDetector()
        self.checkpoints: list[Checkpoint] = []
        self.max_checkpoints = max_checkpoints
        self.current_step_id = 0
        self._aborted = False

    def save_checkpoint(
        self,
        step_id: int,
        step_name: str,
        url: str = "",
        title: str = "",
        form_state: dict = None,
        filled_values: dict = None,
        screenshot_path: str = "",
        notes: str = "",
    ) -> Checkpoint:
        """保存检查点."""
        cp = Checkpoint(
            step_id=step_id,
            step_name=step_name,
            timestamp=time.time(),
            url=url,
            title=title,
            form_state=form_state or {},
            filled_values=filled_values or {},
            screenshot_path=screenshot_path,
            notes=notes,
        )
        self.checkpoints.append(cp)
        # 超过上限则丢弃最早的
        if len(self.checkpoints) > self.max_checkpoints:
            self.checkpoints.pop(0)
        return cp

    def check_and_decide(
        self,
        step_id: int,
        step_name: str,
        current_url: str,
        current_title: str,
        current_html: str,
    ) -> CorrectionDecision:
        """检测偏离并做决策."""
        if self._aborted:
            return CorrectionDecision(
                action="abort",
                level=AlignmentLevel.HIGH,
                signals=[],
                message="已中止, 不再执行",
            )

        signals = self.detector.detect(
            expected_intent=self.expected_intent,
            current_url=current_url,
            current_title=current_title,
            current_html=current_html,
            user_query=self.user_query,
        )

        level = self.detector.overall_level(signals)

        # 根据 level 决策
        if level == AlignmentLevel.HIGH:
            return CorrectionDecision(
                action="continue",
                level=level,
                signals=signals,
                message="对齐, 继续执行",
                confidence=1.0,
            )

        if level == AlignmentLevel.MEDIUM:
            return CorrectionDecision(
                action="warn",
                level=level,
                signals=signals,
                message=f"轻微偏离, 建议继续但关注",
                confidence=0.7,
            )

        if level == AlignmentLevel.LOW:
            # 明显偏离: 暂停, 建议重规划
            new_intent = self._infer_new_intent(current_html, current_title)
            return CorrectionDecision(
                action="replan",
                level=level,
                signals=signals,
                new_intent=new_intent,
                message=f"检测到偏离 (意图可能变成 {new_intent}), 建议暂停确认",
                confidence=0.5,
            )

        # CRITICAL: 必须回滚
        new_intent = self._infer_new_intent(current_html, current_title)
        rollback_to = self._get_rollback_step()
        return CorrectionDecision(
            action="rollback",
            level=level,
            signals=signals,
            new_intent=new_intent,
            rollback_to_step=rollback_to,
            message=f"严重偏离: {signals[0].description}. 回滚到 step {rollback_to}",
            confidence=0.3,
        )

    def _infer_new_intent(self, html: str, title: str) -> str:
        """推断新意图."""
        results = self.detector.pattern_library.best_match(
            f"{title} {html[:300]}", top_k=1
        )
        if results:
            return results[0].pattern.name
        return "unknown"

    def _get_rollback_step(self) -> int:
        """获取回滚步数 (回退到上一个检查点)."""
        if len(self.checkpoints) >= 2:
            return self.checkpoints[-2].step_id
        return 0

    def abort(self) -> None:
        """中止执行."""
        self._aborted = True

    def replan_with_new_intent(self, new_intent: str) -> None:
        """切换到新意图, 重置检查点."""
        self.expected_intent = new_intent
        self.checkpoints.clear()
        self.current_step_id = 0


# ============================================================
# 演示
# ============================================================
def demo():
    """演示业务流自矫正."""
    print("=" * 60)
    print("MG W125 业务流自矫正 + 对齐模块演示")
    print("=" * 60)

    # 场景1: 正常执行
    print("\n[场景1] 正常执行 (HIGH 对齐):")
    aligner = BusinessFlowAligner(
        expected_intent="请假申请",
        user_query="我想请假三天",
    )
    aligner.save_checkpoint(1, "open_leave_page", url="/leave/new", title="请假申请")
    aligner.save_checkpoint(2, "fill_type", url="/leave/new", title="请假申请")

    decision = aligner.check_and_decide(
        step_id=3,
        step_name="fill_dates",
        current_url="https://hr.company.com/leave/new",
        current_title="请假申请",
        current_html="<html>请假表单</html>",
    )
    print(f"  action: {decision.action}, level: {decision.level.value}")
    print(f"  message: {decision.message}")

    # 场景2: URL 偏离 (LOW)
    print("\n[场景2] URL 偏离 (跳到别的页面):")
    aligner2 = BusinessFlowAligner(
        expected_intent="请假申请",
        user_query="我想请假三天",
    )
    aligner2.save_checkpoint(1, "open_leave_page", url="/leave/new", title="请假申请")

    decision2 = aligner2.check_and_decide(
        step_id=2,
        step_name="fill_dates",
        current_url="https://hr.company.com/transfer",  # 跳转到了调岗页
        current_title="员工调岗申请",
        current_html="<html>调岗表单</html>",
    )
    print(f"  action: {decision2.action}, level: {decision2.level.value}")
    print(f"  new_intent: {decision2.new_intent}")
    print(f"  rollback_to_step: {decision2.rollback_to_step}")
    for s in decision2.signals:
        print(f"  [{s.signal_type}] {s.description}")
        print(f"    建议: {s.suggestion}")

    # 场景3: 意图重评估 (CRITICAL)
    print("\n[场景3] 意图重评估 (CRITICAL):")
    aligner3 = BusinessFlowAligner(
        expected_intent="请假申请",
        user_query="我想请假三天",
    )
    aligner3.save_checkpoint(1, "open_form", url="/leave/new", title="请假申请")

    # 页面实际变成了调岗申请
    decision3 = aligner3.check_and_decide(
        step_id=2,
        step_name="fill_type",
        current_url="https://hr.company.com/leave/new",
        current_title="员工调岗申请表",
        current_html="""
        <html><head><title>员工调岗申请表</title></head>
        <body><form><h1>员工调岗申请</h1>
        <label>原部门</label><input name="from_dept">
        <label>目标部门</label><input name="to_dept">
        <label>调岗原因</label><textarea name="reason"></textarea>
        </form></body></html>
        """,
    )
    print(f"  action: {decision3.action}, level: {decision3.level.value}")
    print(f"  new_intent: {decision3.new_intent}")
    print(f"  rollback_to: step {decision3.rollback_to_step}")
    print(f"  message: {decision3.message}")

    # 场景4: 切换意图并重规划
    print("\n[场景4] 检测到CRITICAL后切换意图:")
    print(f"  原意图: {aligner3.expected_intent}")
    aligner3.replan_with_new_intent(decision3.new_intent or "unknown")
    print(f"  新意图: {aligner3.expected_intent}")
    print(f"  检查点已清空: {len(aligner3.checkpoints)}")

    # 导出
    out_p = Path("D:/MG_MGX/outputs/w125_self_correction.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_data = {
        "scenarios": [
            {"name": "正常执行", "decision": decision.to_dict()},
            {"name": "URL偏离", "decision": decision2.to_dict()},
            {"name": "意图重评估(CRITICAL)", "decision": decision3.to_dict()},
        ]
    }
    out_p.write_text(json.dumps(out_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()
