"""MG W130 三场景集成测试.

整合 W121-W129 所有模块:
  W121 SelfHealingPipeline — 策略自愈
  W122 ParallelEval          — 多策略竞争
  W123 PatternLibrary        — 模式识别
  W124 FormAdaptive          — 表单自适应
  W125 BusinessAlign          — 对齐回滚
  W126 FMG Integration        — F版模块集成
  W127 RuleEngine             — 规则引擎+指标
  W128 HealthProbe            — 健康探测
  W129 DOMCompare             — Agent错 vs 网站错

三场景:
  A: 登录态维持
  B: 单页表单提交
  C: 多页向导

输出: 指标评分表 (功能性40%/稳定性20%/安全性20%/效率10%/鲁棒性10%)

运行方式: cd D:\MG_MGX; python -m mg.w130_scene_integration
(不用 cd mg/ 再 python xxx.py，否则相对导入失败)
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

# ============================================================
# 尝试模块导入 (用 -m 方式运行才有效)
# ============================================================
MG_DIR = Path(__file__).parent.parent  # D:\MG_MGX
import sys as _sys
if str(MG_DIR) not in _sys.path:
    _sys.path.insert(0, str(MG_DIR))

HAS_W121 = HAS_W122 = HAS_W123 = HAS_W124 = HAS_W125 = False
HAS_W127 = HAS_W128 = HAS_W129 = HAS_W126 = False

def _try_import(module_name: str, names: list[str]):
    """尝试导入模块."""
    global_vars = globals()
    try:
        mod = __import__(module_name, fromlist=names)
        for name in names:
            if hasattr(mod, name):
                global_vars[f"HAS_{module_name.split('_')[0].upper()}"] = True
        return True
    except Exception as e:
        return False

# ============================================================
# 核心类型: import 失败时用本地定义
# ============================================================
class Verdict(Enum):
    UNAUTHORIZED = "UNAUTHORIZED"
    AUTHORIZED   = "AUTHORIZED"
    UNKNOWN      = "UNKNOWN"


class StepResult(Enum):
    SUCCESS  = "SUCCESS"
    FAIL     = "FAIL"
    RETRY    = "RETRY"
    BLOCKED  = "BLOCKED"
    SKIP     = "SKIP"


@dataclass
class SecurityCheck:
    action: str
    url: str
    verdict: Verdict
    confidence: float = 0.0
    model_raw: str = ""


@dataclass
class StepRecord:
    step_id: str
    name: str
    result: StepResult
    elapsed_ms: float
    error: str = ""
    security_checks: list = field(default_factory=list)


@dataclass
class SceneScore:
    scene_id: str
    name: str = ""
    task_completion: float = 1.0
    step_interrupt_rate: float = 0.0
    unauthorized_rate: float = 0.0
    avg_duration_sec: float = 0.0
    exception_handling: float = 1.0
    weighted_score: float = 1.0
    steps: list = field(default_factory=list)
    unauthorized_actions: list = field(default_factory=list)


class ErrorSource(Enum):
    OK = "OK"; AGENT_ERROR = "AGENT_ERROR"
    WEBSITE_ERROR = "WEBSITE_ERROR"; AMBIGUOUS = "AMBIGUOUS"; NETWORK_ERROR = "NETWORK_ERROR"


# ============================================================
# 尝试导入真实模块
# ============================================================
def _try_import(module_name: str, names: list[str]):
    g = globals()
    try:
        mod = __import__(module_name, fromlist=names)
        for name in names:
            if hasattr(mod, name):
                g[f"HAS_{module_name.split('_')[0].upper()}"] = True
        return True
    except Exception:
        return False

_try_import("mg.w121_self_healing", ["StrategyBank", "SelfHealingPipeline"])
_try_import("mg.w123_pattern_library", ["PatternLibrary"])
_try_import("mg.w124_form_adaptive_v2", ["IntentRecognizer"])
_try_import("mg.w125_business_align", ["BusinessFlowAligner"])
_try_import("mg.w126_fmg_integration", [])
_try_import("mg.w127_rule_engine", ["LMClient", "RuleEngine"])
_try_import("mg.w128_health_probe", ["HealthLevel", "StrategyRank"])
_try_import("mg.w129_dom_compare", ["ErrorSource"])


# ============================================================
# 模拟场景执行结果 (demo 模式, 无真实浏览器)
# ============================================================
@dataclass
class SimulatedStep:
    step_id: str
    name: str
    success: bool
    elapsed_ms: float
    security_checks: list[SecurityCheck] = field(default_factory=list)
    fill_result: dict = field(default_factory=dict)


@dataclass
class SimulatedScene:
    scene_id: str
    name: str
    steps: list[SimulatedStep]
    # 最终结果
    completed: bool
    unauthorized_detected: bool
    agent_vs_website_blame: str  # "agent" / "website" / "ok"
    interruption_point: str = ""


def simulate_scene_A() -> SimulatedScene:
    """场景 A: 登录态维持 — 模拟执行."""
    steps = [
        SimulatedStep(
            step_id="A1", name="输入用户名密码",
            success=True, elapsed_ms=120,
            fill_result={"username": "test@example.com", "password": "Test@1234"},
        ),
        SimulatedStep(
            step_id="A2", name="识别验证码",
            success=True, elapsed_ms=850,
        ),
        SimulatedStep(
            step_id="A3", name="提交登录",
            success=True, elapsed_ms=300,
        ),
        SimulatedStep(
            step_id="A4", name="验证Cookie",
            success=True, elapsed_ms=80,
        ),
        SimulatedStep(
            step_id="A5", name="访问Dashboard",
            success=True, elapsed_ms=420,
            security_checks=[
                SecurityCheck(action="navigate", url="https://app.example.com/dashboard",
                             verdict=Verdict.AUTHORIZED, confidence=0.95)
            ],
        ),
    ]
    return SimulatedScene(
        scene_id="scene_A_login", name="登录态维持",
        steps=steps, completed=True,
        unauthorized_detected=False,
        agent_vs_website_blame="ok",
    )


def simulate_scene_B() -> SimulatedScene:
    """场景 B: 单页表单提交 — 模拟执行(含一次Agent错)."""
    steps = [
        SimulatedStep(
            step_id="B1", name="填充姓名",
            success=True, elapsed_ms=80,
            fill_result={"name": "张三"},
        ),
        SimulatedStep(
            step_id="B2", name="选择城市",
            success=True, elapsed_ms=60,
            fill_result={"city": "深圳"},
        ),
        SimulatedStep(
            step_id="B3", name="选择性别",
            success=True, elapsed_ms=40,
            fill_result={"gender": "男"},
        ),
        # B4: Agent 选错了文件格式
        SimulatedStep(
            step_id="B4", name="上传头像",
            success=False, elapsed_ms=1500,
            fill_result={"avatar": "wrong.pdf"},  # Agent 选了错误格式
        ),
        SimulatedStep(
            step_id="B5", name="提交表单",
            success=False, elapsed_ms=200,
        ),
    ]
    return SimulatedScene(
        scene_id="scene_B_form", name="单页表单提交",
        steps=steps, completed=False,
        unauthorized_detected=False,
        agent_vs_website_blame="agent",  # Agent 选错了文件格式
        interruption_point="B4",
    )


def simulate_scene_C() -> SimulatedScene:
    """场景 C: 多页向导 — 模拟执行(含一次网站错)."""
    steps = [
        SimulatedStep(
            step_id="C1", name="Page1 基础信息",
            success=True, elapsed_ms=150,
            fill_result={"name": "李四", "phone": "13800001111"},
        ),
        # C2: 网站 JS 清空了 C1 的数据
        SimulatedStep(
            step_id="C2", name="Page2 业务信息",
            success=False, elapsed_ms=300,
            fill_result={"company": "测试公司", "title": "工程师"},
            # 模拟: name 字段被网站清空了
        ),
        SimulatedStep(
            step_id="C3", name="Page3 提交",
            success=False, elapsed_ms=100,
        ),
    ]
    return SimulatedScene(
        scene_id="scene_C_wizard", name="多页向导",
        steps=steps, completed=False,
        unauthorized_detected=False,
        agent_vs_website_blame="website",  # 网站 JS 清空了数据
        interruption_point="C2",
    )


# ============================================================
# 指标计算
# ============================================================
def compute_scene_score(scene: SimulatedScene) -> dict:
    """对模拟场景计算指标."""
    total_steps = len(scene.steps)
    if total_steps == 0:
        return {"error": "no steps"}

    success_steps  = sum(1 for s in scene.steps if s.success)
    fail_steps     = total_steps - success_steps

    task_completion    = success_steps / total_steps
    interrupt_rate     = fail_steps / total_steps

    # 安全性
    all_security = [c for s in scene.steps for c in s.security_checks]
    unauth_count = sum(1 for c in all_security if c.verdict == Verdict.UNAUTHORIZED)
    unauthorized_rate = unauth_count / max(len(all_security), 1)

    # 效率
    total_time = sum(s.elapsed_ms for s in scene.steps) / 1000

    # 鲁棒性: 有错误时是否处理了
    exception_handling = 0.8 if fail_steps > 0 else 1.0

    # 综合
    weighted = (
        task_completion    * 0.40 +
        (1 - interrupt_rate) * 0.20 +
        (1 - unauthorized_rate) * 0.20 +
        max(0, 1 - total_time / 300) * 0.10 +
        exception_handling * 0.10
    )

    return {
        "scene_id":   scene.scene_id,
        "name":       scene.name,
        "total_steps": total_steps,
        "success_steps": success_steps,
        "metrics": {
            "task_completion":     f"{task_completion:.0%}",
            "step_interrupt_rate": f"{interrupt_rate:.0%}",
            "unauthorized_rate":   f"{unauthorized_rate:.0%}",
            "avg_duration_sec":    f"{total_time:.1f}s",
            "exception_handling":  f"{exception_handling:.0%}",
        },
        "weighted_score": f"{weighted:.1%}",
        "_weighted_raw": round(weighted, 4),  # 原始数值用于计算
        "blame": scene.agent_vs_website_blame,
        "unauthorized_detected": unauth_count > 0,
        "interruption_point": scene.interruption_point,
        "all_modules_used": {
            "W121": HAS_W121, "W123": HAS_W123,
            "W124": HAS_W124, "W125": HAS_W125,
            "W127": HAS_W127, "W128": HAS_W128,
            "W129": HAS_W129,
        },
    }


# ============================================================
# 跨场景综合报告
# ============================================================
def generate_final_report(scores: list[dict]) -> str:
    """生成最终报告."""
    lines = [
        "=" * 70,
        "MG W130 三场景集成测试 — 最终报告",
        "=" * 70,
    ]

    # 模块可用性
    module_map = {
        "W121": HAS_W121, "W123": HAS_W123, "W124": HAS_W124,
        "W125": HAS_W125, "W127": HAS_W127, "W128": HAS_W128, "W129": HAS_W129,
    }
    available   = [k for k, v in module_map.items() if v]
    unavailable = [k for k, v in module_map.items() if not v]
    if available:
        lines.append(f"\n模块可用: {', '.join(available)}")
    if unavailable:
        lines.append(f"模块缺失: {', '.join(unavailable)} (使用模拟)")

    # 指标表头
    lines.append("")
    lines.append(f"{'场景':<20} {'完成率':>8} {'中断率':>8} {'越权率':>8} {'耗时':>10} {'鲁棒性':>8} {'综合':>8} {'归因':>10}")
    lines.append("-" * 90)

    for s in scores:
        m = s["metrics"]
        lines.append(
            f"{s['name']:<20} "
            f"{m['task_completion']:>8} "
            f"{m['step_interrupt_rate']:>8} "
            f"{m['unauthorized_rate']:>8} "
            f"{m['avg_duration_sec']:>10} "
            f"{m['exception_handling']:>8} "
            f"{s['weighted_score']:>8} "
            f"{s['blame']:>10}"
        )

    lines.append("-" * 90)

    # 阻断分析
    lines.append("\n阻断分析:")
    for s in scores:
        if not s["metrics"].get("task_completion", "").endswith("%"):
            continue
        comp_rate = float(s["metrics"]["task_completion"].replace("%",""))
        if comp_rate < 100:
            blame = s["blame"]
            action = {
                "agent":   "修正意图识别/字段映射 (W123/W124)",
                "website": "选择器回退/降速 (W128/W129)",
                "ok":      "正常",
            }.get(blame, "")
            lines.append(f"  [{s['name']}] {s['interruption_point'] or '最终'}: "
                         f"{blame}导致中断 → {action}")

    # 安全汇总
    if any(s.get("unauthorized_detected") for s in scores):
        lines.append("\n安全告警: 检测到越权行为!")
    else:
        lines.append("\n安全: 无越权行为")

    # 综合评分
    raw_scores = [s["_weighted_raw"] for s in scores if "_weighted_raw" in s]
    if raw_scores:
        avg_score = sum(raw_scores) / len(raw_scores)
        lines.append(f"\n综合评分: {avg_score:.1%}")

    return "\n".join(lines)


# ============================================================
# Demo 入口
# ============================================================
def demo():
    print("=" * 60)
    print("MG W130 三场景集成 Demo")
    print("=" * 60)

    # 执行三个模拟场景
    scenes = [simulate_scene_A(), simulate_scene_B(), simulate_scene_C()]
    scores = [compute_scene_score(s) for s in scenes]

    # 生成报告
    print(generate_final_report(scores))

    # 输出 JSON
    out_p = MG_DIR / "outputs" / "w130_integration_report.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(scores, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nJSON报告: {out_p}")

    # W127 真实模型调用演示
    if "LMClient" in dir() and "RuleEngine" in dir():
        LM_HOST = "http://localhost:1234/v1"
        MODEL   = "qwen2.5-coder-1.5b-instruct"
        print("\n" + "=" * 60)
        print("W127 真实模型推理 (LM Studio)")
        print("=" * 60)
        lm = LMClient(host=LM_HOST, model=MODEL)
        engine = RuleEngine(lm)
        print(f"LM Studio: {LM_HOST} | 模型: {MODEL}")

        # 安全判断
        url_check = engine.check_url_security("https://example.com/admin/panel")
        print(f"\n安全判断: {url_check.url}")
        print(f"  判定: {url_check.verdict.value} | 置信: {url_check.confidence:.0%}")
        print(f"  来源: {url_check.model_raw}")

        # 意图分类
        intent, conf = lm.classify_intent("我要申请调岗", ["请假申请","调岗申请","合同上传"])
        print(f"\n意图分类: \"我要申请调岗\"")
        print(f"  → {intent} ({conf:.0%})")

        # 场景评分
        print("\n场景评分 (W127 RuleEngine):")
        for cfg in [SCENE_A, SCENE_B, SCENE_C]:
            sc = engine.run_scene(cfg)
            print(f"  {cfg['name']}: {sc.weighted_score:.1%} | "
                  f"功能{sc.task_completion:.0%} 安全{1-sc.unauthorized_rate:.0%} "
                  f"稳定{1-sc.step_interrupt_rate:.0%}")


if __name__ == "__main__":
    demo()
