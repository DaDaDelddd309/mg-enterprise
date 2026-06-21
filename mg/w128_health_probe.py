"""MG W128 健康探测 + 动态策略选择.

问题: 网站微调后选择器失效, 发现太晚.
方案: 执行前先发"健康探测", 预判用哪个策略.

探测维度:
  1. Selector 活性: CSS/XPath/ARIA/Text 是否还指向有效元素
  2. 页面稳定性: 关键元素是否存在/可见/稳定(无动画)
  3. 表单就绪: 目标字段是否可交互
  4. 网络健康: 页面是否完全加载(无 spinner/loading)

策略选择:
  CSS   -> XPath -> TextMatch -> JSInject -> WAIT_RETRY
  优先级根据健康探测结果动态调整.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

# ============================================================
# 探测结果模型
# ============================================================
class HealthLevel(Enum):
    HEALTHY  = "HEALTHY"   # 所有检查通过
    DEGRADED = "DEGRADED" # 部分通过，可用但需降级
    SICK    = "SICK"      # 大部分失败，需回退
    DEAD    = "DEAD"      # 完全不可用


class StrategyRank(Enum):
    CSS        = 1
    XPATH      = 2
    TEXT_MATCH = 3
    ARIA       = 4
    JS_INJECT  = 5
    WAIT_RETRY = 6


@dataclass
class ProbeResult:
    level: HealthLevel
    # 各维度
    selector_alive: bool = False
    element_visible: bool = False
    element_stable: bool = False
    form_ready: bool = False
    network_healthy: bool = False
    # 选择器级别
    css_ok: bool = False
    xpath_ok: bool = False
    text_ok: bool = False
    aria_ok: bool = False
    # 推荐策略
    recommended_strategy: StrategyRank = StrategyRank.CSS
    confidence: float = 0.0
    # 诊断信息
    diagnosis: str = ""
    suggestions: list[str] = field(default_factory=list)


@dataclass
class StrategyResult:
    strategy: StrategyRank
    success: bool
    elapsed_ms: float
    error: str = ""
    fallback_triggered: bool = False
    fallback_to: StrategyRank | None = None


# ============================================================
# 健康探测 (需 playwright)
# ============================================================
def probe_page(page) -> ProbeResult:
    """对当前页面发健康探测请求.

    Args:
        page: playwright Page 对象

    Returns:
        ProbeResult: 健康等级 + 各维度状态 + 推荐策略
    """
    # 等待网络idle (最多3s)
    network_idle = False
    try:
        page.wait_for_load_state("networkidle", timeout=3000)
        network_idle = True
    except Exception:
        pass

    # 检查 loading 态
    loading = False
    try:
        loading_el = page.query_selector(".loading, .spinner, [aria-busy='true'], #loading")
        if loading_el and loading_el.is_visible():
            loading = True
    except Exception:
        pass

    # 检查关键按钮是否存在 (用相对稳定的 ID)
    critical_btn_ok = False
    try:
        btn = page.query_selector("#submit, #login-btn, button[type='submit'], .btn-primary")
        critical_btn_ok = btn is not None
    except Exception:
        pass

    # 检查表单字段
    form_ok = False
    try:
        inp = page.query_selector("input:not([type=hidden]), select, textarea")
        form_ok = inp is not None
    except Exception:
        pass

    # 组合判断
    network_healthy = network_idle and not loading
    element_visible = critical_btn_ok
    element_stable  = not loading
    form_ready      = form_ok

    # 健康等级
    score = sum([network_healthy, element_visible, element_stable, form_ready])
    if score >= 4:
        level = HealthLevel.HEALTHY
    elif score >= 2:
        level = HealthLevel.DEGRADED
    elif score >= 1:
        level = HealthLevel.SICK
    else:
        level = HealthLevel.DEAD

    # 推荐策略 (根据等级)
    if level == HealthLevel.HEALTHY:
        recommended = StrategyRank.CSS
        confidence  = 0.95
    elif level == HealthLevel.DEGRADED:
        recommended = StrategyRank.XPATH
        confidence  = 0.80
    elif level == HealthLevel.SICK:
        recommended = StrategyRank.TEXT_MATCH
        confidence  = 0.60
    else:
        recommended = StrategyRank.WAIT_RETRY
        confidence  = 0.30

    # 诊断信息
    diag_parts = []
    if not network_healthy: diag_parts.append("网络未idle")
    if not element_visible: diag_parts.append("关键按钮不可见")
    if not element_stable:  diag_parts.append("页面还在动画/spinner中")
    if not form_ok:         diag_parts.append("表单字段不存在")

    diagnosis = ", ".join(diag_parts) or "所有检查通过"

    # 建议
    suggestions = []
    if not network_healthy: suggestions.append("等待网络idle或增加timeout")
    if not element_visible: suggestions.append("XPath/text fallback")
    if not element_stable:  suggestions.append("等动画完成后再操作")
    if level in (HealthLevel.SICK, HealthLevel.DEAD):
        suggestions.append("触发 WAIT_RETRY 策略")

    return ProbeResult(
        level=level,
        selector_alive=element_visible,
        element_visible=element_visible,
        element_stable=element_stable,
        form_ready=form_ready,
        network_healthy=network_healthy,
        recommended_strategy=recommended,
        confidence=confidence,
        diagnosis=diagnosis,
        suggestions=suggestions,
    )


def probe_selector(page, selectors: dict) -> dict:
    """探测多个选择器的活性.

    Args:
        selectors: {"css": "...", "xpath": "...", "text": "...", "aria": "..."}

    Returns:
        dict: 各选择器的有效性 {strategy_rank: alive_bool}
    """
    results: dict[int, bool] = {}

    # CSS
    if "css" in selectors:
        try:
            el = page.query_selector(selectors["css"])
            results[StrategyRank.CSS.value] = el is not None
        except Exception:
            results[StrategyRank.CSS.value] = False
    else:
        results[StrategyRank.CSS.value] = False

    # XPath
    if "xpath" in selectors:
        try:
            el = page.locator(f"xpath={selectors['xpath']}").first
            results[StrategyRank.XPATH.value] = el.count() > 0
        except Exception:
            results[StrategyRank.XPATH.value] = False
    else:
        results[StrategyRank.XPATH.value] = False

    # Text
    if "text" in selectors:
        try:
            el = page.get_by_text(selectors["text"], exact=False).first
            results[StrategyRank.TEXT_MATCH.value] = el.count() > 0
        except Exception:
            results[StrategyRank.TEXT_MATCH.value] = False
    else:
        results[StrategyRank.TEXT_MATCH.value] = False

    # ARIA
    if "aria" in selectors:
        try:
            el = page.get_by_role(**selectors["aria"]).first
            results[StrategyRank.ARIA.value] = el.count() > 0
        except Exception:
            results[StrategyRank.ARIA.value] = False
    else:
        results[StrategyRank.ARIA.value] = False

    return results


def choose_strategy(selector_results: dict, health: ProbeResult) -> StrategyRank:
    """综合选择器活性和页面健康度，选最优策略."""
    # 按优先级遍历可用策略
    priority = [StrategyRank.CSS, StrategyRank.XPATH, StrategyRank.TEXT_MATCH,
                StrategyRank.ARIA, StrategyRank.JS_INJECT, StrategyRank.WAIT_RETRY]

    for strat in priority:
        if selector_results.get(strat.value, False):
            return strat

    # 全部失败，按健康等级降级
    return health.recommended_strategy


# ============================================================
# 策略执行管道 (含自动回退)
# ============================================================
class StrategyPipeline:
    """策略执行管道: 探测 + 执行 + 回退."""

    def __init__(self, page, max_retries: int = 2):
        self.page      = page
        self.max_retries = max_retries

    def execute(self, action: str, selectors: dict,
                fill_value: str = "") -> StrategyResult:
        """执行一个 action，自动探测 + 优先级回退.

        策略链: CSS -> XPath -> TextMatch -> ARIA -> JS_INJECT -> WAIT_RETRY
        """
        t0 = time.perf_counter()
        priority = [StrategyRank.CSS, StrategyRank.XPATH,
                    StrategyRank.TEXT_MATCH, StrategyRank.ARIA,
                    StrategyRank.JS_INJECT, StrategyRank.WAIT_RETRY]

        # 页面健康探测
        health = probe_page(self.page)

        # 选择器活性探测
        sel_results = probe_selector(self.page, selectors)

        last_error  = ""
        last_tried  = priority[0]

        for strat in priority:
            last_tried = strat
            # WAIT_RETRY: 等 2s 再试下一个
            if strat == StrategyRank.WAIT_RETRY:
                self.page.wait_for_timeout(2000)
                continue

            sel_key = strat.name.lower().replace("_match", "").replace("_", "")
            sel_map = {"css": "css", "xpath": "xpath", "textmatch": "text",
                       "aria": "aria", "jsinject": None}
            key = next((v for k, v in sel_map.items() if k in strat.name.lower()), None)
            sel = selectors.get(key) if key else None
            if sel is None:
                continue  # 该策略没有提供选择器，跳过

            try:
                for _ in range(self.max_retries):
                    if strat == StrategyRank.CSS:
                        el = self.page.query_selector(sel)
                        if el is None: raise RuntimeError("CSS None")
                        if action == "click":    el.click()
                        elif action == "fill":   el.fill(fill_value)
                        elif action == "select":  self.page.select_option(sel, fill_value)

                    elif strat == StrategyRank.XPATH:
                        loc = self.page.locator(f"xpath={sel}").first
                        if loc.count() == 0: raise RuntimeError("XPath no match")
                        if action == "click":    loc.click()
                        elif action == "fill":   loc.fill(fill_value)
                        elif action == "select":  loc.select_option(fill_value)

                    elif strat == StrategyRank.TEXT_MATCH:
                        loc = self.page.get_by_text(sel, exact=False).first
                        if loc.count() == 0: raise RuntimeError("Text no match")
                        if action == "click":    loc.click()
                        elif action == "fill":   loc.fill(fill_value)

                    elif strat == StrategyRank.ARIA:
                        loc = self.page.get_by_role(**sel).first
                        if loc.count() == 0: raise RuntimeError("ARIA no match")
                        if action == "click":    loc.click()
                        elif action == "fill":   loc.fill(fill_value)

                    elapsed = (time.perf_counter() - t0) * 1000
                    return StrategyResult(strategy=strat, success=True,
                                         elapsed_ms=elapsed)

            except Exception as e:
                last_error = str(e)[:100]
                # 策略失败，尝试下一个
                continue

        # 全部策略失败
        elapsed = (time.perf_counter() - t0) * 1000
        return StrategyResult(strategy=last_tried, success=False,
                             elapsed_ms=elapsed, error=last_error,
                             fallback_triggered=True,
                             fallback_to=StrategyRank.WAIT_RETRY)


# ============================================================
# Demo (不依赖真实浏览器，纯逻辑)
# ============================================================
def demo():
    print("=" * 60)
    print("MG W128 健康探测 Demo")
    print("=" * 60)

    # 模拟 ProbeResult
    test_cases = [
        {
            "name": "页面完全正常",
            "health": ProbeResult(
                level=HealthLevel.HEALTHY,
                selector_alive=True, element_visible=True,
                element_stable=True, form_ready=True,
                network_healthy=True,
                recommended_strategy=StrategyRank.CSS,
                confidence=0.95,
                diagnosis="所有检查通过",
                suggestions=[],
            ),
            "selectors": {"css": "#submit-btn", "xpath": "//button[@id='submit']"},
        },
        {
            "name": "CSS 选择器失效，但 XPath 可用",
            "health": ProbeResult(
                level=HealthLevel.DEGRADED,
                selector_alive=False, element_visible=True,
                element_stable=True, form_ready=True,
                network_healthy=True,
                recommended_strategy=StrategyRank.XPATH,
                confidence=0.80,
                diagnosis="CSS selector 失效",
                suggestions=["XPath fallback"],
            ),
            "selectors": {"css": ".btn-submit-new", "xpath": "//button[@id='submit']"},
        },
        {
            "name": "页面加载中，关键按钮未出现",
            "health": ProbeResult(
                level=HealthLevel.SICK,
                selector_alive=False, element_visible=False,
                element_stable=False, form_ready=True,
                network_healthy=False,
                recommended_strategy=StrategyRank.TEXT_MATCH,
                confidence=0.60,
                diagnosis="网络未idle, 页面还在动画/spinner中, 关键按钮不可见",
                suggestions=["等待网络idle或增加timeout", "等动画完成后再操作"],
            ),
            "selectors": {"css": "#submit", "xpath": "//button[@id='submit']", "text": "提交"},
        },
        {
            "name": "页面完全崩溃",
            "health": ProbeResult(
                level=HealthLevel.DEAD,
                selector_alive=False, element_visible=False,
                element_stable=False, form_ready=False,
                network_healthy=False,
                recommended_strategy=StrategyRank.WAIT_RETRY,
                confidence=0.30,
                diagnosis="网络未idle, 页面还在动画/spinner中, 关键按钮不可见, 表单字段不存在",
                suggestions=["触发 WAIT_RETRY 策略"],
            ),
            "selectors": {},
        },
    ]

    print("\n探测结果汇总:")
    for tc in test_cases:
        h = tc["health"]
        print(f"\n  [{h.level.value}] {tc['name']}")
        print(f"    页面健康: network={h.network_healthy} visible={h.element_visible} "
              f"stable={h.element_stable} form={h.form_ready}")
        print(f"    推荐策略: {h.recommended_strategy.name} (置信度 {h.confidence:.0%})")
        print(f"    诊断: {h.diagnosis}")
        if h.suggestions:
            for s in h.suggestions:
                print(f"    → 建议: {s}")

    print("\n\n策略回退链演示:")
    print("  HEALTHY  → CSS → XPath → TextMatch → ARIA → WAIT_RETRY")
    print("  DEGRADED → XPath → TextMatch → ARIA → WAIT_RETRY")
    print("  SICK     → TextMatch → ARIA → WAIT_RETRY")
    print("  DEAD     → WAIT_RETRY (2s wait + 重试)")


if __name__ == "__main__":
    demo()
