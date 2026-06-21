"""MG W122 多策略并行评估器 (Parallel Multi-Strategy Evaluator).

核心问题: 传统方式是一个策略失败后再试下一个, 浪费时间和机会.
正确方式是: 多个策略同时竞争, 谁先返回有效结果谁赢.

架构:
  ParallelEvaluator
    ├── launch(strategies, session, browser_op)  → 并行启动所有策略
    ├── wait_for_first(timeout)                   → 等待第一个成功
    ├── collect_all(timeout)                      → 等待所有策略完成
    └── rank(score_fn)                            → 按评分排序

评分维度:
  1. 速度 score: 越快越好 (1 - elapsed/max_time)
  2. 准确率: verify_fn 返回 True/False
  3. 完整性: 返回的数据量/质量
  4. 置信度: 高置信度策略加权

真实场景:
  - 填表: 同时用 3 种 selector 填同一个字段, 谁先完成验证谁用
  - 搜索: 同时发 3 种 query 到搜索引擎, 谁先返回相关结果谁用
  - 导航: 同时用 3 种 URL/步骤组合, 谁先到达目标页面谁用
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, Future
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

# ============================================================
# 评分模型
# ============================================================
@dataclass
class StrategyScore:
    """策略评分."""
    strategy_name: str
    success: bool = False
    elapsed_ms: float = 0.0
    completeness: float = 0.0  # 0.0-1.0
    confidence: float = 0.0    # 0.0-1.0
    result: Any = None
    error: str = ""
    final_score: float = 0.0

    def to_dict(self) -> dict:
        return {
            "strategy": self.strategy_name,
            "success": self.success,
            "elapsed_ms": round(self.elapsed_ms, 4),
            "completeness": round(self.completeness, 4),
            "confidence": round(self.confidence, 4),
            "final_score": round(self.final_score, 4),
            "error": self.error[:100] if self.error else "",
        }


class CompositeScoreCalculator:
    """复合评分计算器.

    score = w_speed * speed_score + w_accuracy * accuracy + w_completeness * completeness

    默认权重: 速度 30% + 准确率 40% + 完整性 30%
    """

    def __init__(
        self,
        w_speed: float = 0.3,
        w_accuracy: float = 0.4,
        w_completeness: float = 0.3,
        max_time_ms: float = 30000.0,
    ):
        self.w_speed = w_speed
        self.w_accuracy = w_accuracy
        self.w_completeness = w_completeness
        self.max_time_ms = max_time_ms

    def calculate(self, s: StrategyScore) -> float:
        """计算综合评分."""
        if not s.success:
            # 失败策略给 0 分
            return 0.0

        # 速度分: 越快越高 (超时算 0)
        if s.elapsed_ms >= self.max_time_ms:
            speed_score = 0.0
        else:
            speed_score = 1.0 - (s.elapsed_ms / self.max_time_ms)

        # 准确率分: verify 通过 = 1.0
        accuracy = 1.0 if s.success else 0.0

        # 综合分
        score = (
            self.w_speed * speed_score +
            self.w_accuracy * accuracy +
            self.w_completeness * s.completeness
        )
        s.final_score = score
        return score


# ============================================================
# 并行评估器 (核心)
# ============================================================
@dataclass
class CandidateResult:
    """候选策略结果."""
    strategy_name: str
    strategy_type: str  # "css" / "xpath" / "text" / "api" / "js"
    success: bool = False
    elapsed_ms: float = 0.0
    result: Any = None
    error: str = ""
    verify_passed: bool = False
    completeness: float = 0.0
    confidence: float = 0.0  # 预置置信度


@dataclass
class ParallelEvaluationResult:
    """并行评估结果."""
    total_candidates: int = 0
    completed: int = 0
    succeeded: int = 0
    first_success_ms: float = 0.0
    winner: Optional[CandidateResult] = None
    all_results: list[CandidateResult] = field(default_factory=list)
    ranked: list[CandidateResult] = field(default_factory=list)
    abandoned: list[str] = field(default_factory=list)  # 超时未完成的

    def to_dict(self) -> dict:
        return {
            "total_candidates": self.total_candidates,
            "completed": self.completed,
            "succeeded": self.succeeded,
            "first_success_ms": round(self.first_success_ms, 4),
            "winner": {
                "strategy": self.winner.strategy_name if self.winner else None,
                "elapsed_ms": round(self.winner.elapsed_ms, 4) if self.winner else None,
            } if self.winner else None,
            "ranked": [
                {"strategy": r.strategy_name, "success": r.success,
                 "elapsed_ms": round(r.elapsed_ms, 4), "score": round(r.completeness, 4)}
                for r in self.ranked[:5]  # top 5
            ],
            "abandoned": self.abandoned,
        }


@dataclass
class EvaluatorConfig:
    """评估器配置."""
    max_workers: int = 5           # 最大并发数
    first_success_timeout_ms: float = 8000.0   # 等第一个成功的超时
    all_complete_timeout_ms: float = 30000.0   # 等所有策略完成的超时
    min_success_count: int = 1     # 最少需要几个成功


# 策略执行函数类型
StrategyFn = Callable[[], CandidateResult]


class ParallelEvaluator:
    """多策略并行评估器.

    用法:
        pe = ParallelEvaluator(config=EvaluatorConfig(max_workers=4))

        # 注册候选策略
        def css_fill():
            t0 = time.perf_counter()
            try:
                r = browser_op.fill(session, "#username", "test")
                return CandidateResult(strategy_name="css_fill", strategy_type="css",
                                       success=True, elapsed_ms=(time.perf_counter()-t0)*1000,
                                       result=r, completeness=1.0, confidence=0.9)
            except Exception as e:
                return CandidateResult(strategy_name="css_fill", strategy_type="css",
                                       success=False, elapsed_ms=(time.perf_counter()-t0)*1000,
                                       error=str(e))

        pe.register("css_fill", css_fill)
        pe.register("xpath_fill", xpath_fill_fn)
        pe.register("js_fill", js_fill_fn)

        # 评估: 等待第一个成功 (最多等 8s)
        result = pe.evaluate_wait_first()

        # 或者: 评估所有策略后排序
        result = pe.evaluate_all()
        for r in result.ranked:
            print(f"{r.strategy_name}: {r.success}, {r.elapsed_ms}ms")
    """

    def __init__(self, config: Optional[EvaluatorConfig] = None,
                 calculator: Optional[CompositeScoreCalculator] = None):
        self.config = config or EvaluatorConfig()
        self.calculator = calculator or CompositeScoreCalculator()
        self._strategies: dict[str, StrategyFn] = {}
        self._lock = threading.Lock()
        self._results: list[CandidateResult] = []
        self._completed_names: set[str] = set()
        self._first_success_event = threading.Event()
        self._first_success_result: Optional[CandidateResult] = None

    def register(self, name: str, fn: StrategyFn) -> None:
        """注册候选策略."""
        with self._lock:
            self._strategies[name] = fn

    def evaluate_wait_first(self) -> ParallelEvaluationResult:
        """等待第一个成功, 其他策略继续在后台跑."""
        t0 = time.perf_counter()
        result = ParallelEvaluationResult(total_candidates=len(self._strategies))

        with ThreadPoolExecutor(max_workers=self.config.max_workers) as pool:
            futures: dict[str, Future] = {}
            for name, fn in self._strategies.items():
                f = pool.submit(self._run_strategy, name, fn)
                futures[name] = f

            # 等待第一个成功
            timeout_s = self.config.first_success_timeout_ms / 1000.0
            for name, future in futures.items():
                try:
                    candidate = future.result(timeout=timeout_s)
                    with self._lock:
                        self._results.append(candidate)
                        self._completed_names.add(name)
                        result.completed += 1
                        if candidate.success:
                            result.succeeded += 1
                            if self._first_success_result is None:
                                self._first_success_result = candidate
                                self._first_success_event.set()
                except TimeoutError:
                    with self._lock:
                        result.abandoned.append(name)
                except Exception as e:
                    with self._lock:
                        result.abandoned.append(name)

            # 如果第一个成功, 等待其时间记录
            if self._first_success_result:
                result.first_success_ms = self._first_success_result.elapsed_ms
                result.winner = self._first_success_result

        # 收集所有结果 (包括后台完成的)
        result.all_results = list(self._results)
        result.ranked = self._rank_results(result.all_results)

        return result

    def evaluate_all(self, timeout_s: Optional[float] = None) -> ParallelEvaluationResult:
        """等所有策略完成, 然后按评分排序."""
        t0 = time.perf_counter()
        timeout = timeout_s or (self.config.all_complete_timeout_ms / 1000.0)
        result = ParallelEvaluationResult(total_candidates=len(self._strategies))

        with ThreadPoolExecutor(max_workers=self.config.max_workers) as pool:
            futures = {name: pool.submit(self._run_strategy, name, fn)
                        for name, fn in self._strategies.items()}

            for future in as_completed(futures.values(), timeout=timeout):
                try:
                    candidate = future.result()
                    result.all_results.append(candidate)
                    result.completed += 1
                    if candidate.success:
                        result.succeeded += 1
                except TimeoutError:
                    pass
                except Exception:
                    pass

        # 排序
        result.ranked = self._rank_results(result.all_results)
        result.winner = result.ranked[0] if result.ranked else None

        return result

    def _run_strategy(self, name: str, fn: StrategyFn) -> CandidateResult:
        """真跑单个策略, 捕获异常."""
        t0 = time.perf_counter()
        try:
            result = fn()
            result.elapsed_ms = (time.perf_counter() - t0) * 1000
            return result
        except Exception as e:
            return CandidateResult(
                strategy_name=name,
                strategy_type="unknown",
                success=False,
                elapsed_ms=(time.perf_counter() - t0) * 1000,
                error=str(e),
            )

    def _rank_results(self, results: list[CandidateResult]) -> list[CandidateResult]:
        """按评分排序 (成功率优先, 其次速度)."""
        scored = []
        for r in results:
            s = StrategyScore(
                strategy_name=r.strategy_name,
                success=r.success and r.verify_passed,
                elapsed_ms=r.elapsed_ms,
                completeness=r.completeness,
                confidence=r.confidence,
                result=r.result,
                error=r.error,
            )
            score = self.calculator.calculate(s)
            scored.append((score, -r.elapsed_ms, r))  # score 高优先, elapsed 低优先

        scored.sort(reverse=True)
        return [r for _, _, r in scored]


# ============================================================
# 便捷 API: 浏览器并行填表
# ============================================================
def parallel_fill(
    session: Any,
    browser_op: Any,
    selector: str,
    value: str,
) -> ParallelEvaluationResult:
    """并行尝试多种 selector 填同一个字段.

    同时用: CSS / XPath / name属性 / JS / ARIA 五种方式,
    谁先成功谁赢, 超时 8s 取最快的成功结果.
    """
    pe = ParallelEvaluator(EvaluatorConfig(max_workers=5))

    # S1: CSS
    def css_fill():
        t0 = time.perf_counter()
        try:
            r = browser_op.fill(session, selector, value)
            return CandidateResult(strategy_name="css", strategy_type="css",
                                   success=r.success, result=r,
                                   verify_passed=r.success,
                                   completeness=1.0, confidence=0.9,
                                   elapsed_ms=(time.perf_counter()-t0)*1000)
        except Exception as e:
            return CandidateResult(strategy_name="css", strategy_type="css",
                                   success=False, error=str(e),
                                   elapsed_ms=(time.perf_counter()-t0)*1000)

    # S2: XPath
    def xpath_fill():
        t0 = time.perf_counter()
        xpath = f"//*[@name='{selector.lstrip('#')}']"
        try:
            js = f"""
            (function() {{
                var el = document.evaluate({repr(xpath)}, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
                if (el && el.value !== undefined) {{
                    el.value = {repr(value)};
                    el.dispatchEvent(new Event('input', {{bubbles:true}}));
                    return true;
                }}
                return false;
            }})()
            """
            r = browser_op.evaluate(session, js)
            return CandidateResult(strategy_name="xpath", strategy_type="xpath",
                                   success=r.success and r.data.get("result"),
                                   result=r,
                                   verify_passed=r.data.get("result") == True,
                                   completeness=1.0, confidence=0.7,
                                   elapsed_ms=(time.perf_counter()-t0)*1000)
        except Exception as e:
            return CandidateResult(strategy_name="xpath", strategy_type="xpath",
                                   success=False, error=str(e),
                                   elapsed_ms=(time.perf_counter()-t0)*1000)

    # S3: JS (querySelector)
    def js_fill():
        t0 = time.perf_counter()
        try:
            js = f"""
            (function() {{
                var el = document.querySelector({repr(selector)});
                if (el && el.value !== undefined) {{
                    el.value = {repr(value)};
                    el.dispatchEvent(new Event('input', {{bubbles:true}}));
                    return true;
                }}
                return false;
            }})()
            """
            r = browser_op.evaluate(session, js)
            return CandidateResult(strategy_name="js", strategy_type="js",
                                   success=r.data.get("result") == True,
                                   result=r,
                                   verify_passed=r.data.get("result") == True,
                                   completeness=1.0, confidence=0.6,
                                   elapsed_ms=(time.perf_counter()-t0)*1000)
        except Exception as e:
            return CandidateResult(strategy_name="js", strategy_type="js",
                                   success=False, error=str(e),
                                   elapsed_ms=(time.perf_counter()-t0)*1000)

    # S4: name 属性
    def name_fill():
        t0 = time.perf_counter()
        name_attr = selector.lstrip("#")
        try:
            js = f"""
            (function() {{
                var el = document.querySelector('[name="{name_attr}"]');
                if (el && el.value !== undefined) {{
                    el.value = {repr(value)};
                    el.dispatchEvent(new Event('input', {{bubbles:true}}));
                    return true;
                }}
                return false;
            }})()
            """
            r = browser_op.evaluate(session, js)
            return CandidateResult(strategy_name="name_attr", strategy_type="aria",
                                   success=r.data.get("result") == True,
                                   result=r,
                                   verify_passed=r.data.get("result") == True,
                                   completeness=1.0, confidence=0.7,
                                   elapsed_ms=(time.perf_counter()-t0)*1000)
        except Exception as e:
            return CandidateResult(strategy_name="name_attr", strategy_type="aria",
                                   success=False, error=str(e),
                                   elapsed_ms=(time.perf_counter()-t0)*1000)

    # S5: label text 匹配
    def label_fill():
        t0 = time.perf_counter()
        try:
            js = f"""
            (function() {{
                var labels = document.querySelectorAll('label');
                for (var i=0; i<labels.length; i++) {{
                    var lbl = labels[i];
                    if (lbl.textContent.includes({repr(selector)})) {{
                        var id = lbl.getAttribute('for');
                        if (id) {{
                            var el = document.getElementById(id);
                            if (el && el.value !== undefined) {{
                                el.value = {repr(value)};
                                el.dispatchEvent(new Event('input', {{bubbles:true}}));
                                return true;
                            }}
                        }}
                    }}
                }}
                return false;
            }})()
            """
            r = browser_op.evaluate(session, js)
            return CandidateResult(strategy_name="label_text", strategy_type="text",
                                   success=r.data.get("result") == True,
                                   result=r,
                                   verify_passed=r.data.get("result") == True,
                                   completeness=1.0, confidence=0.5,
                                   elapsed_ms=(time.perf_counter()-t0)*1000)
        except Exception as e:
            return CandidateResult(strategy_name="label_text", strategy_type="text",
                                   success=False, error=str(e),
                                   elapsed_ms=(time.perf_counter()-t0)*1000)

    pe.register("css", css_fill)
    pe.register("xpath", xpath_fill)
    pe.register("js", js_fill)
    pe.register("name_attr", name_fill)
    pe.register("label_text", label_fill)

    return pe.evaluate_wait_first()


# ============================================================
# 演示
# ============================================================
def demo():
    """演示多策略并行评估."""
    print("=" * 60)
    print("MG W122 多策略并行评估器演示")
    print("=" * 60)

    import json
    from pathlib import Path

    # Mock 结果
    print("\n[演示1] 并行填表 (5 策略竞争, 谁先成功谁赢):")

    results_log = []

    def make_fill_fn(strategy_name: str, delay_ms: float, should_fail: bool):
        def fn():
            time.sleep(delay_ms / 1000.0)
            if should_fail:
                return CandidateResult(
                    strategy_name=strategy_name,
                    strategy_type="css",
                    success=False,
                    elapsed_ms=delay_ms,
                    error="selector not found",
                    completeness=0.0,
                )
            return CandidateResult(
                strategy_name=strategy_name,
                strategy_type="css",
                success=True,
                elapsed_ms=delay_ms,
                result={"filled": True},
                verify_passed=True,
                completeness=1.0,
                confidence=0.9,
            )
        return fn

    pe = ParallelEvaluator(EvaluatorConfig(max_workers=5))
    pe.register("css", make_fill_fn("css", 200, False))           # 200ms 成功
    pe.register("xpath", make_fill_fn("xpath", 500, True))      # 500ms 失败
    pe.register("js", make_fill_fn("js", 800, False))          # 800ms 成功 (但更慢)
    pe.register("name_attr", make_fill_fn("name_attr", 100, True))  # 100ms 失败
    pe.register("aria", make_fill_fn("aria", 300, False))      # 300ms 成功

    result = pe.evaluate_wait_first()
    print(f"  总候选: {result.total_candidates}")
    print(f"  完成: {result.completed}")
    print(f"  成功: {result.succeeded}")
    print(f"  首个成功耗时: {result.first_success_ms:.1f}ms")
    if result.winner:
        print(f"  获胜者: {result.winner.strategy_name} ({result.winner.elapsed_ms:.1f}ms)")
    print(f"  放弃: {result.abandoned}")
    print(f"  排名:")
    for r in result.ranked:
        status = "✓" if r.success else "✗"
        print(f"    {status} {r.strategy_name}: {r.elapsed_ms:.1f}ms")

    # 演示2: evaluate_all (等所有完成, 然后排序)
    print("\n[演示2] 等所有策略完成 + 评分排序:")
    pe2 = ParallelEvaluator(EvaluatorConfig(max_workers=5))
    pe2.register("css_fast", make_fill_fn("css_fast", 150, False))
    pe2.register("xpath_slow", make_fill_fn("xpath_slow", 2000, False))
    pe2.register("js_mid", make_fill_fn("js_mid", 600, True))  # 失败
    pe2.register("aria_ok", make_fill_fn("aria_ok", 400, False))

    result2 = pe2.evaluate_all(timeout_s=5.0)
    print(f"  完成: {result2.completed}/{result2.total_candidates}")
    print(f"  成功: {result2.succeeded}")
    print(f"  排名 (评分从高到低):")
    for r in result2.ranked:
        status = "✓" if r.success else "✗"
        print(f"    {status} {r.strategy_name}: elapsed={r.elapsed_ms:.0f}ms, "
              f"conf={r.confidence}, complete={r.completeness}")

    # 演示3: 并行导航
    print("\n[演示3] 并行导航 (3 个 URL 同时尝试):")
    nav_times = {"a": 200, "b": 150, "c": 500}

    def make_nav_fn(name: str, delay: float, success: bool):
        def fn():
            time.sleep(delay / 1000.0)
            return CandidateResult(
                strategy_name=f"url_{name}",
                strategy_type="navigate",
                success=success,
                elapsed_ms=delay,
                result={"url": f"https://example.com/{name}"},
                verify_passed=success,
                completeness=1.0 if success else 0.0,
                confidence=0.8,
            )
        return fn

    pe3 = ParallelEvaluator(EvaluatorConfig(max_workers=3))
    pe3.register("url_a", make_nav_fn("a", nav_times["a"], True))
    pe3.register("url_b", make_nav_fn("b", nav_times["b"], True))
    pe3.register("url_c", make_nav_fn("c", nav_times["c"], False))

    result3 = pe3.evaluate_wait_first()
    print(f"  首个成功: {result3.first_success_ms:.0f}ms, winner={result3.winner.strategy_name if result3.winner else None}")

    # 导出
    out_p = Path("D:/MG_MGX/outputs/w122_parallel_eval.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({
        "demo1_wait_first": result.to_dict(),
        "demo2_rank_all": result2.to_dict(),
        "demo3_navigation": result3.to_dict(),
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()
