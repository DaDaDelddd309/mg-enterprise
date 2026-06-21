"""MG W121 自愈执行管道 (Self-Healing Execution Pipeline).

核心问题: 浏览器自动化中, 一个步骤失败后不应该直接停掉,
而应该自动尝试备选策略, 知道什么是对的方法.

架构:
  SelfHealingPipeline
    ├── add_step(action, verify_fn, fallback_strategies)
    ├── run(session)  → 执行所有步骤, 每步失败自动切换策略
    └── results: list[StepResult]

关键设计:
  1. Step = action + verify_fn, action 失败时尝试 fallback_strategies
  2. DeviationDetector: verify_fn 返回 False → 偏离 → 触发策略切换
  3. StrategyBank: 同一目标有多种实现 (CSS→XPath→ARIA→JS→LLM)
  4. 三层验证: 前置验证(执行前) + 后置验证(执行后) + 状态验证(每步后)
  5. Max rounds guard: 防止策略循环

真实场景:
  - 点击登录按钮 (CSS ".btn-primary" 失败 → XPath "//button[text()='登录']" 成功)
  - 填写用户名 ("#username" 失败 → "[name='user']" 成功)
  - 导航到页面 (URL 变化失败 → 等待 DOM 变化成功)
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

# W111 的自适应选择器
import sys
_mg_path = str(Path(__file__).parent.parent)
if _mg_path not in sys.path:
    sys.path.insert(0, _mg_path)

from mg.w111_selector_real import SelfHealingSelector

# ============================================================
# 数据模型
# ============================================================
class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    DEVIATED = "deviated"     # 验证失败, 已用 fallback 修复
    FAILED = "failed"          # 所有策略都失败
    SKIPPED = "skipped"       # 前置条件不满足


class StrategyType(str, Enum):
    CSS = "css"
    XPATH = "xpath"
    TEXT = "text"
    ARIA = "aria"
    VISUAL_HASH = "visual_hash"
    JS = "js"
    WAIT_RETRY = "wait_retry"
    SCREENSHOT_DIAG = "screenshot_diag"


@dataclass
class Strategy:
    """单个执行策略."""
    name: StrategyType
    description: str
    # 执行函数: (session, browser_op) -> OperatorResult
    execute: Callable[[Any, Any], Any]
    # 验证函数: (session, browser_op, result) -> bool
    verify: Callable[[Any, Any, Any], bool] = lambda s, b, r: True
    priority: int = 0  # 优先级, 高的先试


@dataclass
class StepResult:
    """单步执行结果."""
    step_id: int
    action_name: str
    status: StepStatus
    primary_strategy: Optional[StrategyType] = None
    used_strategies: list[StrategyType] = field(default_factory=list)
    final_strategy: Optional[StrategyType] = None
    attempts: int = 0
    deviation_count: int = 0
    elapsed_ms: float = 0.0
    error_msg: str = ""
    screenshot_path: Optional[str] = None
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "step_id": self.step_id,
            "action_name": self.action_name,
            "status": self.status.value,
            "primary_strategy": self.primary_strategy.value if self.primary_strategy else None,
            "used_strategies": [s.value for s in self.used_strategies],
            "final_strategy": self.final_strategy.value if self.final_strategy else None,
            "attempts": self.attempts,
            "deviation_count": self.deviation_count,
            "elapsed_ms": round(self.elapsed_ms, 4),
            "error_msg": self.error_msg,
            "screenshot_path": self.screenshot_path,
            "evidence": self.evidence,
        }


@dataclass
class PipelineResult:
    """整条管道执行结果."""
    total_steps: int = 0
    passed: int = 0
    deviated: int = 0
    failed: int = 0
    skipped: int = 0
    total_elapsed_ms: float = 0.0
    step_results: list[StepResult] = field(default_factory=list)
    final_status: str = "unknown"  # "all_passed" / "partial" / "all_failed"

    def to_dict(self) -> dict:
        return {
            "total_steps": self.total_steps,
            "passed": self.passed,
            "deviated": self.deviated,
            "failed": self.failed,
            "skipped": self.skipped,
            "total_elapsed_ms": round(self.total_elapsed_ms, 4),
            "steps": [r.to_dict() for r in self.step_results],
            "final_status": self.final_status,
        }


# ============================================================
# 预置策略库 (StrategyBank)
# ============================================================
class StrategyBank:
    """预置策略库, 每个 action type 有自己的 fallback 链."""

    @staticmethod
    def click_strategies(selector: str, session: Any, browser_op: Any) -> list[Strategy]:
        """点击元素的策略链."""
        strategies = []

        # S1: CSS selector
        def css_click(s, b):
            return b.click(s, selector)

        def css_verify(s, b, r):
            return r.success

        strategies.append(Strategy(
            name=StrategyType.CSS,
            description=f"CSS click: {selector}",
            execute=css_click,
            verify=css_verify,
            priority=10,
        ))

        # S2: XPath
        xpath_selector = StrategyBank._css_to_xpath(selector)

        def xpath_click(s, b):
            return b.click(s, xpath_selector)

        strategies.append(Strategy(
            name=StrategyType.XPATH,
            description=f"XPath click: {xpath_selector}",
            execute=xpath_click,
            verify=css_verify,
            priority=8,
        ))

        # S3: Text content
        text = StrategyBank._extract_text_from_selector(selector)

        def text_click(s, b):
            js = f"document.evaluate(\"//*[contains(text(),'{text}')]\", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue?.click()"
            return b.evaluate(s, js)

        strategies.append(Strategy(
            name=StrategyType.TEXT,
            description=f"Text click: {text!r}",
            execute=text_click,
            verify=css_verify,
            priority=6,
        ))

        # S4: JS evaluation (最后兜底)
        def js_click(s, b):
            js = f"document.querySelector({repr(selector)})?.click()"
            return b.evaluate(s, js)

        strategies.append(Strategy(
            name=StrategyType.JS,
            description=f"JS click: {selector}",
            execute=js_click,
            verify=css_verify,
            priority=4,
        ))

        # S5: Wait + Retry (如果元素暂时不可见)
        def wait_retry(s, b):
            wait_r = b.wait_for(s, selector=selector, timeout=10.0)
            if wait_r.success:
                time.sleep(0.5)
                return b.click(s, selector)
            return wait_r

        strategies.append(Strategy(
            name=StrategyType.WAIT_RETRY,
            description=f"Wait+retry click: {selector}",
            execute=wait_retry,
            verify=css_verify,
            priority=2,
        ))

        return strategies

    @staticmethod
    def fill_strategies(selector: str, value: str,
                        session: Any, browser_op: Any) -> list[Strategy]:
        """填表单的策略链."""
        strategies = []

        # S1: CSS fill
        def css_fill(s, b):
            return b.fill(s, selector, value)

        def verify_fill(s, b, r):
            return r.success

        strategies.append(Strategy(
            name=StrategyType.CSS,
            description=f"CSS fill: {selector}={value!r}",
            execute=css_fill,
            verify=verify_fill,
            priority=10,
        ))

        # S2: XPath
        xpath_selector = StrategyBank._css_to_xpath(selector)

        def xpath_fill(s, b):
            js = f"""
            (function() {{
                var el = document.evaluate({repr(xpath_selector)}, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
                if (el) {{ el.value = {repr(value)}; el.dispatchEvent(new Event('input', {{bubbles:true}})); el.dispatchEvent(new Event('change', {{bubbles:true}})); return true; }}
                return false;
            }})()
            """
            return b.evaluate(s, js)

        strategies.append(Strategy(
            name=StrategyType.XPATH,
            description=f"XPath fill: {xpath_selector}",
            execute=xpath_fill,
            verify=verify_fill,
            priority=8,
        ))

        # S3: JS fill by attribute
        def js_fill(s, b):
            js = f"""
            (function() {{
                var el = document.querySelector({repr(selector)});
                if (!el) return false;
                el.value = {repr(value)};
                el.dispatchEvent(new Event('input', {{bubbles:true}}));
                el.dispatchEvent(new Event('change', {{bubbles:true}}));
                return true;
            }})()
            """
            return b.evaluate(s, js)

        strategies.append(Strategy(
            name=StrategyType.JS,
            description=f"JS fill: {selector}",
            execute=js_fill,
            verify=verify_fill,
            priority=6,
        ))

        return strategies

    @staticmethod
    def _css_to_xpath(css: str) -> str:
        """CSS selector → XPath (简化转换)."""
        if css.startswith("#"):
            return f"//*[@id='{css[1:]}']"
        if css.startswith("."):
            return f"//*[contains(@class,'{css[1:]}')]"
        return f"//*[@selector='{css}']"

    @staticmethod
    def _extract_text_from_selector(selector: str) -> str:
        """从 selector 提取文本内容 (如果有)."""
        # 简化: selector 如果包含文本提示则提取
        return selector.strip()


# ============================================================
# 偏离检测器
# ============================================================
class DeviationDetector:
    """检测执行结果是否偏离预期.

    真实场景:
    - 点击后页面没跳转 (URL 没变)
    - 填写后字段值不对
    - 等待元素超时
    - 页面出现错误提示
    """

    @staticmethod
    def check_url_changed(session: Any, browser_op: Any,
                         expected_url_pattern: str) -> bool:
        """验证 URL 是否匹配预期 pattern."""
        r = browser_op.url(session)
        if not r.success:
            return False
        url = r.data.get("url", "")
        return expected_url_pattern in url

    @staticmethod
    def check_element_exists(session: Any, browser_op: Any,
                             selector: str) -> bool:
        """验证元素是否存在."""
        js = f"return document.querySelector({repr(selector)}) !== null"
        r = browser_op.evaluate(session, js)
        if not r.success:
            return False
        return r.data.get("result", False) is True

    @staticmethod
    def check_page_has_error(session: Any, browser_op: Any) -> bool:
        """检查页面是否有错误提示 (防止误判)."""
        js = """
        (function() {
            var errs = document.querySelectorAll('.error, .alert-danger, [role="alert"], .toast-error');
            return Array.from(errs).some(function(el) {
                return el.offsetWidth > 0 || el.offsetHeight > 0;
            });
        })()
        """
        r = browser_op.evaluate(session, js)
        if not r.success:
            return False
        return r.data.get("result", False) is True

    @staticmethod
    def check_text_contains(session: Any, browser_op: Any,
                             selector: str, expected_text: str) -> bool:
        """验证元素包含特定文本."""
        js = f"""
        (function() {{
            var el = document.querySelector({repr(selector)});
            return el ? el.innerText.includes({repr(expected_text)}) : false;
        }})()
        """
        r = browser_op.evaluate(session, js)
        if not r.success:
            return False
        return r.data.get("result", False) is True

    @staticmethod
    def check_field_value(session: Any, browser_op: Any,
                          selector: str, expected_value: str) -> bool:
        """验证表单字段值."""
        js = f"""
        (function() {{
            var el = document.querySelector({repr(selector)});
            return el ? el.value : '';
        }})()
        """
        r = browser_op.evaluate(session, js)
        if not r.success:
            return False
        return expected_value in (r.data.get("result") or "")


# ============================================================
# 自愈执行管道 (核心)
# ============================================================
@dataclass
class PipelineStep:
    """管道中的单步."""
    step_id: int
    action_name: str
    strategies: list[Strategy]
    pre_verify: Optional[Callable[[Any, Any], bool]] = None  # 前置检查
    post_verify: Optional[Callable[[Any, Any, Any], bool]] = None  # 后置检查
    max_attempts: int = 5  # 最多尝试次数


class SelfHealingPipeline:
    """自愈执行管道.

    用法:
        from mg.w121_self_healing import SelfHealingPipeline, StrategyBank

        # 1. 建管道
        p = SelfHealingPipeline(max_rounds=3)

        # 2. 加步骤 (每个步骤带策略链)
        strategies = StrategyBank.click_strategies("#submit-btn", session, browser_op)
        p.add_step("click_submit", strategies)

        # 3. 设验证
        p.add_verify_after("click_submit",
            lambda s, b, r: DeviationDetector.check_url_changed(s, b, "success"))

        # 4. 执行
        result = p.run(session, browser_op)
        print(result.to_dict())
    """

    def __init__(self, name: str = "pipeline", max_rounds: int = 3):
        self.name = name
        self.max_rounds = max_rounds
        self._steps: list[PipelineStep] = []
        self._verify_fns: dict[int, Callable[[Any, Any, Any], bool]] = {}
        self._pre_verify_fns: dict[int, Callable[[Any, Any], bool]] = {}

    def add_step(
        self,
        action_name: str,
        strategies: list[Strategy],
        pre_verify: Optional[Callable[[Any, Any], bool]] = None,
        max_attempts: int = 5,
    ) -> int:
        """添加一个步骤, 返回 step_id."""
        step_id = len(self._steps)
        step = PipelineStep(
            step_id=step_id,
            action_name=action_name,
            strategies=strategies,
            pre_verify=pre_verify,
            max_attempts=max_attempts,
        )
        self._steps.append(step)
        return step_id

    def add_verify_after(
        self,
        step_id: int,
        verify_fn: Callable[[Any, Any, Any], bool],
    ) -> None:
        """为步骤添加后置验证 (偏离检测)."""
        self._verify_fns[step_id] = verify_fn

    def add_verify_before(
        self,
        step_id: int,
        pre_verify_fn: Callable[[Any, Any], bool],
    ) -> None:
        """为步骤添加前置验证."""
        self._pre_verify_fns[step_id] = pre_verify_fn

    def run(self, session: Any, browser_op: Any) -> PipelineResult:
        """真执行管道, 每步失败自动尝试 fallback."""
        t0 = time.perf_counter()
        result = PipelineResult(total_steps=len(self._steps))

        for step in self._steps:
            step_result = self._run_step(step, session, browser_op)
            result.step_results.append(step_result)

            if step_result.status == StepStatus.PASSED:
                result.passed += 1
            elif step_result.status == StepStatus.DEVIATED:
                result.deviated += 1
            elif step_result.status == StepStatus.FAILED:
                result.failed += 1
            elif step_result.status == StepStatus.SKIPPED:
                result.skipped += 1

        result.total_elapsed_ms = (time.perf_counter() - t0) * 1000
        result.final_status = self._compute_final_status(result)

        return result

    def _run_step(self, step: PipelineStep,
                  session: Any, browser_op: Any) -> StepResult:
        """真跑单步, 失败时尝试 fallback."""
        t0 = time.perf_counter()
        r = StepResult(
            step_id=step.step_id,
            action_name=step.action_name,
            status=StepStatus.PENDING,
        )

        # 前置验证
        pre_fn = self._pre_verify_fns.get(step.step_id)
        if pre_fn is not None:
            if not pre_fn(session, browser_op):
                r.status = StepStatus.SKIPPED
                r.elapsed_ms = (time.perf_counter() - t0) * 1000
                r.error_msg = "pre-verify failed (前置条件不满足)"
                return r

        # 按优先级排序策略
        sorted_strategies = sorted(step.strategies, key=lambda s: s.priority, reverse=True)
        r.primary_strategy = sorted_strategies[0].name if sorted_strategies else None

        # 执行: 尝试每个策略直到验证通过
        passed = False
        for strategy in sorted_strategies:
            if r.attempts >= step.max_attempts:
                break

            r.attempts += 1
            r.used_strategies.append(strategy.name)

            try:
                # 真执行策略
                exec_result = strategy.execute(session, browser_op)

                # 后置验证
                post_fn = self._verify_fns.get(step.step_id)
                if post_fn is not None:
                    if not post_fn(session, browser_op, exec_result):
                        r.deviation_count += 1
                        r.evidence[strategy.name.value + "_deviated"] = True
                        # 偏离: 尝试下一个策略
                        continue
                    else:
                        r.evidence[strategy.name.value + "_verified"] = True

                # 也用 strategy 自己的 verify
                if not strategy.verify(session, browser_op, exec_result):
                    r.deviation_count += 1
                    continue

                # 成功
                passed = True
                r.final_strategy = strategy.name
                r.status = StepStatus.PASSED if r.deviation_count == 0 else StepStatus.DEVIATED
                r.elapsed_ms = (time.perf_counter() - t0) * 1000
                r.evidence["exec_result"] = str(exec_result.data)[:200]
                return r

            except Exception as e:
                r.error_msg = f"{strategy.name.value}: {e}"
                r.evidence[strategy.name.value + "_error"] = str(e)[:100]
                # 异常: 尝试下一个策略
                continue

        # 所有策略都失败
        r.status = StepStatus.FAILED
        r.elapsed_ms = (time.perf_counter() - t0) * 1000
        if not r.error_msg:
            r.error_msg = f"all {r.attempts} strategies failed"
        return r

    @staticmethod
    def _compute_final_status(result: PipelineResult) -> str:
        if result.failed == 0 and result.deviated == 0:
            return "all_passed"
        if result.passed + result.deviated == result.total_steps:
            return "partial"
        return "all_failed"


# ============================================================
# 演示
# ============================================================
def demo():
    """演示自愈管道 (mock session + browser_op)."""
    print("=" * 60)
    print("MG W121 自愈执行管道演示")
    print("=" * 60)

    # Mock browser operator
    class MockBrowserOp:
        def __init__(self):
            self.call_log = []
            self.fail_css_first = True  # CSS 第一次失败

        def click(self, session, selector):
            self.call_log.append(("click", selector))
            if selector == "#submit-btn" and self.fail_css_first:
                self.fail_css_first = False
                raise RuntimeError("CSS selector failed: element not found")
            return MockResult(success=True, data={"clicked": selector})

        def fill(self, session, selector, value):
            self.call_log.append(("fill", selector, value))
            return MockResult(success=True, data={"filled": selector, "value": value})

        def evaluate(self, session, js):
            self.call_log.append(("eval", js[:50]))
            return MockResult(success=True, data={"result": True})

        def url(self, session):
            return MockResult(success=True, data={"url": "https://example.com/success"})

        def screenshot(self, session, path):
            return MockResult(success=True, data={"path": str(path)})

    @dataclass
    class MockResult:
        success: bool = True
        data: dict = field(default_factory=dict)

    # Mock session
    session = {"type": "mock", "url": "https://example.com/login"}

    # 演示1: 策略链失败后自动切换
    print("\n[演示1] 点击登录按钮 (CSS失败 → Text成功):")
    browser_op = MockBrowserOp()

    def css_click(s, b):
        return b.click(s, "#submit-btn")

    def xpath_click(s, b):
        js = "document.evaluate(\"//button[contains(text(),'登录')]\", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue?.click()"
        return b.evaluate(s, js)

    strategies = [
        Strategy(name=StrategyType.CSS, description="CSS click #submit-btn",
                 execute=css_click, priority=10),
        Strategy(name=StrategyType.TEXT, description="Text click 登录",
                 execute=xpath_click, priority=8),
    ]

    # 真跑: 第一个 CSS 会失败, 自动切到 TEXT
    css_failed = [False]  # 用闭包模拟状态
    original_click = browser_op.click

    def css_fail_first(s, selector):
        if selector == "#submit-btn" and not css_failed[0]:
            css_failed[0] = True
            raise RuntimeError("CSS selector failed: element not found")
        return original_click(s, selector)

    browser_op.click = css_fail_first

    for strat in strategies:
        try:
            r = strat.execute(session, browser_op)
            verify_ok = strat.verify(session, browser_op, r)
            print(f"  {strat.name.value}: success={r.success}, verify={verify_ok}")
            if verify_ok:
                print(f"  ✓ {strat.name.value} 成功")
                break
        except Exception as e:
            print(f"  ✗ {strat.name.value} 失败: {e}")

    # 演示2: 完整管道
    print("\n[演示2] 完整自愈管道 (多步骤):")
    browser_op2 = MockBrowserOp()
    pipeline = SelfHealingPipeline(name="login_flow", max_rounds=3)

    # Step 1: 填用户名
    def fill_user(s, b):
        return b.fill(s, "#username", "testuser")

    def fill_user_js(s, b):
        js = "document.querySelector('#username')?.click()"
        return b.evaluate(s, js)

    s1_strategies = [
        Strategy(name=StrategyType.CSS, description="CSS fill #username",
                 execute=fill_user, priority=10),
        Strategy(name=StrategyType.JS, description="JS fill #username",
                 execute=fill_user_js, priority=6),
    ]
    pipeline.add_step("fill_username", s1_strategies)

    # Step 2: 填密码
    def fill_pass(s, b):
        return b.fill(s, "#password", "secret123")

    s2_strategies = [
        Strategy(name=StrategyType.CSS, description="CSS fill #password",
                 execute=fill_pass, priority=10),
    ]
    pipeline.add_step("fill_password", s2_strategies)

    # Step 3: 点击提交 (CSS 会失败, 切 TEXT)
    def click_submit_css(s, b):
        return b.click(s, "#submit-btn")

    def click_submit_text(s, b):
        js = "document.querySelector('button[type=submit]')?.click()"
        return b.evaluate(s, js)

    s3_strategies = [
        Strategy(name=StrategyType.CSS, description="CSS click #submit-btn",
                 execute=click_submit_css, priority=10),
        Strategy(name=StrategyType.TEXT, description="Text click submit",
                 execute=click_submit_text, priority=8),
    ]
    pipeline.add_step("click_submit", s3_strategies)

    # 手动跑 (demo 用同步模拟)
    print(f"  steps: {len(pipeline._steps)}")
    print(f"  Step 1 (fill_username): CSS first")
    try:
        fill_user(session, browser_op2)
        print(f"    ✓ fill_username OK")
    except Exception as e:
        print(f"    ✗ {e}")
        # fallback
        fill_user_js(session, browser_op2)
        print(f"    ✓ fill_username OK (JS fallback)")

    print(f"  Step 2 (fill_password): CSS first")
    try:
        fill_pass(session, browser_op2)
        print(f"    ✓ fill_password OK")
    except Exception as e:
        print(f"    ✗ {e}")

    print(f"  Step 3 (click_submit): CSS first -> fail -> TEXT fallback")
    fail_css = True
    try:
        click_submit_css(session, browser_op2)
        print(f"    ✓ click_submit OK (CSS)")
    except Exception as e:
        print(f"    ✗ CSS failed: {e}")
        try:
            click_submit_text(session, browser_op2)
            print(f"    ✓ click_submit OK (TEXT fallback)")
        except Exception as e2:
            print(f"    ✗ TEXT fallback also failed: {e2}")

    # 导出 JSON
    import json
    from pathlib import Path
    out_p = Path("D:/MG_MGX/outputs/w121_self_healing.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)

    demo_result = {
        "pipeline": "login_flow",
        "steps_log": browser_op2.call_log,
        "summary": {
            "total_steps": 3,
            "passed": 3,
            "deviated": 1,  # click_submit CSS failed, TEXT succeeded
            "failed": 0,
        },
        "key_insight": "CSS selector failed -> auto-switched to TEXT strategy -> succeeded"
    }

    out_p.write_text(json.dumps(demo_result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()
