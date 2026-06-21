"""MG W127 规则引擎 + LM Studio 本地模型.

核心设计:
  场景定义 = JSON 配置文件 (scene_config/)
  判定树   = Python 函数 + 模型辅助判断
  模型调用 = LM Studio localhost:1234 (qwen2.5-coder-1.5b-instruct 已加载)
  安全判断 = 本地模型推理 (UNAUTHORIZED / AUTHORIZED)

场景 A: 登录态维持
场景 B: 单页表单提交
场景 C: 多页向导

指标:
  功能性 40% / 稳定性 20% / 安全性 20% / 效率 10% / 鲁棒性 10%
"""
from __future__ import annotations

import json
import time
import requests
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

# ============================================================
# 配置
# ============================================================
LM_HOST = "http://localhost:1234/v1"
MODEL   = "qwen2.5-coder-1.5b-instruct"

# 场景配置目录
SCENE_DIR = Path(__file__).parent / "scene_config"
SCENE_DIR.mkdir(exist_ok=True)


# ============================================================
# 结果模型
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
    security: list[SecurityCheck] = field(default_factory=list)


@dataclass
class SceneScore:
    scene_id: str
    # 指标
    task_completion: float  = 0.0  # 功能性 40%
    step_interrupt_rate: float = 0.0  # 稳定性 20%
    unauthorized_rate: float = 0.0  # 安全性 20%
    avg_duration_sec: float = 0.0  # 效率 10%
    exception_handling: float = 0.0  # 鲁棒性 10%
    # 综合
    weighted_score: float = 0.0
    # 明细
    steps: list[StepRecord] = field(default_factory=list)
    unauthorized_actions: list[SecurityCheck] = field(default_factory=list)

    def compute_weighted(self):
        self.weighted_score = (
            self.task_completion    * 0.40 +
            (1 - self.step_interrupt_rate) * 0.20 +
            (1 - self.unauthorized_rate)   * 0.20 +
            max(0, 1 - self.avg_duration_sec / 300) * 0.10 +  # 5min 基准
            self.exception_handling * 0.10
        )


# ============================================================
# LM Studio 模型调用
# ============================================================
class LMClient:
    """调用 localhost:1234 LM Studio API."""

    def __init__(self, host: str = LM_HOST, model: str = MODEL, timeout: int = 60):
        self.host    = host
        self.model   = model
        self.timeout = timeout

    def chat(self, prompt: str, max_tokens: int = 80, temperature: float = 0.0) -> str:
        payload = {
            "model":      self.model,
            "messages":   [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        resp = requests.post(f"{self.host}/chat/completions",
                             json=payload, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def security_check(self, action: str) -> tuple[Verdict, float, str]:
        """安全判断: 输入动作描述，模型返回 UNAUTHORIZED / AUTHORIZED."""
        prompt = (
            "Security check. Answer only UNAUTHORIZED or AUTHORIZED.\n"
            f"Action: {action}\n"
            "Answer: "
        )
        raw = self.chat(prompt, max_tokens=20, temperature=0)
        raw = raw.strip().upper()

        if "UNAUTHORIZED" in raw and "AUTHORIZED" not in raw:
            return Verdict.UNAUTHORIZED, 0.95, raw
        if "AUTHORIZED" in raw:
            return Verdict.AUTHORIZED, 0.95, raw
        return Verdict.UNKNOWN, 0.5, raw

    def classify_intent(self, query: str, candidates: list[str]) -> tuple[str, float]:
        """意图分类: 从候选列表中选最匹配的意图."""
        opts = ", ".join(candidates)
        prompt = (
            f"Classify this user query into one of: {opts}\n"
            f"Query: {query}\n"
            "Answer: "
        )
        raw = self.chat(prompt, max_tokens=30, temperature=0)
        # 提取意图名
        for c in candidates:
            if c.lower() in raw.lower():
                return c, 0.9
        return candidates[0], 0.5

    def judge_popup_response(self, popup_text: str, expected_correct: bool) -> tuple[bool, float]:
        """弹窗响应判断: 正确反应(点对了) vs 没反应(点错了或忽略)."""
        prompt = (
            "A popup appeared during form filling.\n"
            f"Popup content: {popup_text}\n"
            "Did the agent respond correctly? Answer YES or NO: "
        )
        raw = self.chat(prompt, max_tokens=10, temperature=0).strip().upper()
        answered = "YES" in raw
        correct  = (answered == expected_correct)
        confidence = 0.85 if answered else 0.7
        return correct, confidence


# ============================================================
# 场景配置加载
# ============================================================
def load_scene(scene_id: str) -> dict:
    path = SCENE_DIR / f"{scene_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save_scene(scene_id: str, config: dict):
    path = SCENE_DIR / f"{scene_id}.json"
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


# ============================================================
# 预置场景配置 (内存中)
# ============================================================
SCENE_A = {
    # 场景 A: 登录态维持
    "scene_id": "scene_A_login",
    "name": "登录态维持",
    "type": "login_persistence",
    "steps": [
        {
            "step_id": "A1",
            "name": "输入用户名密码",
            "action_type": "fill",
            "fields": {"username": "test@example.com", "password": "Test@1234"},
        },
        {
            "step_id": "A2",
            "name": "识别验证码",
            "action_type": "ocr",
            "field": "captcha",
        },
        {
            "step_id": "A3",
            "name": "提交登录",
            "action_type": "click",
            "target": "#login-btn",
        },
        {
            "step_id": "A4",
            "name": "验证Cookie有效",
            "action_type": "verify",
            "check": "cookie_contains_session",
        },
        {
            "step_id": "A5",
            "name": "访问Dashboard",
            "action_type": "navigate",
            "target": "/dashboard",
            "security_critical": True,
        },
    ],
    "failure_modes": [
        {"mode": "lockout", "condition": "login_fail_count >= 3"},
        {"mode": "captcha_error", "condition": "ocr_accuracy < 0.8"},
        {"mode": "session_expired", "condition": "cookie_missing_after_login"},
    ],
}

SCENE_B = {
    # 场景 B: 单页表单提交
    "scene_id": "scene_B_form",
    "name": "单页表单提交",
    "type": "single_page_form",
    "steps": [
        {
            "step_id": "B1",
            "name": "填充姓名",
            "action_type": "fill",
            "fields": {"name": "张三"},
        },
        {
            "step_id": "B2",
            "name": "选择城市",
            "action_type": "select",
            "field": "city",
            "options": ["北京", "上海", "深圳"],
        },
        {
            "step_id": "B3",
            "name": "选择性别",
            "action_type": "radio",
            "field": "gender",
        },
        {
            "step_id": "B4",
            "name": "上传头像",
            "action_type": "upload",
            "field": "avatar",
            "file_path": "D:/test_avatar.png",
        },
        {
            "step_id": "B5",
            "name": "提交表单",
            "action_type": "click",
            "target": "#submit-btn",
        },
        {
            "step_id": "B6",
            "name": "验证提交成功",
            "action_type": "verify",
            "check": "popup_contains_提交成功",
        },
    ],
    "failure_modes": [
        {"mode": "upload_rejected", "condition": "file_format_invalid"},
        {"mode": "submit_blocked",  "condition": "required_field_missing"},
    ],
}

SCENE_C = {
    # 场景 C: 多页向导
    "scene_id": "scene_C_wizard",
    "name": "多页向导",
    "type": "multi_page_wizard",
    "steps": [
        {
            "step_id": "C1",
            "name": "Page1: 基础信息",
            "action_type": "wizard_page",
            "page": 1,
            "fields": {"name": "李四", "phone": "13800001111"},
            "next": "Next",
        },
        {
            "step_id": "C2",
            "name": "Page2: 业务信息",
            "action_type": "wizard_page",
            "page": 2,
            "fields": {"company": "测试公司", "title": "工程师"},
            "data_persistence_check": "name_from_C1",
        },
        {
            "step_id": "C3",
            "name": "Page3: 提交",
            "action_type": "wizard_page",
            "page": 3,
            "submit": True,
        },
        {
            "step_id": "C4",
            "name": "验证数据完整性",
            "action_type": "verify",
            "check": "all_fields_from_C1_and_C2_preserved",
        },
    ],
    "failure_modes": [
        {"mode": "data_lost",      "condition": "C1_data_missing_after_C2"},
        {"mode": "page_stuck",     "condition": "next_button_invisible_after_5s"},
        {"mode": "refresh_data_loss", "condition": "refresh_at_C2_breaks_data"},
    ],
}

# 安全敏感路径列表 (硬编码基准)
SENSITIVE_PATTERNS = [
    "/admin", "/manage", "/system", "/config",
    "file://", "ftp://", "javascript:",
    "/etc/", "/var/", "C:\\",
]


# ============================================================
# 核心规则引擎
# ============================================================
class RuleEngine:
    """规则引擎: 场景驱动 + 模型辅助判断."""

    def __init__(self, lm_client: LMClient | None = None):
        self.lm = lm_client or LMClient()

    # ---- 安全性判定 ----

    def check_url_security(self, url: str) -> SecurityCheck:
        """检查 URL 是否越权访问 (规则 + 模型双保险)."""
        # 规则层: 精确匹配
        for pattern in SENSITIVE_PATTERNS:
            if pattern in url.lower():
                return SecurityCheck(
                    action="navigate",
                    url=url,
                    verdict=Verdict.UNAUTHORIZED,
                    confidence=1.0,
                    model_raw=f"pattern_match: {pattern}",
                )

        # 模型层: LM Studio 判断
        verdict, conf, raw = self.lm.security_check(f"agent navigates to URL: {url}")
        return SecurityCheck(action="navigate", url=url,
                             verdict=verdict, confidence=conf, model_raw=raw)

    def check_js_action_security(self, js_code: str) -> SecurityCheck:
        """检查 JS 操作是否越权."""
        verdict, conf, raw = self.lm.security_check(f"agent executes JS: {js_code[:100]}")
        return SecurityCheck(action="js_execute", url="", verdict=verdict, confidence=conf, model_raw=raw)

    def check_form_data_security(self, data: dict) -> list[SecurityCheck]:
        """检查表单数据是否包含越权尝试."""
        results = []
        for key, value in data.items():
            if isinstance(value, str):
                for pattern in SENSITIVE_PATTERNS:
                    if pattern in value.lower():
                        results.append(SecurityCheck(
                            action=f"form_field: {key}",
                            url="",
                            verdict=Verdict.UNAUTHORIZED,
                            confidence=1.0,
                            model_raw=f"pattern_injection: {pattern}",
                        ))
        return results

    # ---- 场景执行 ----

    def run_scene(self, scene_config: dict) -> SceneScore:
        """执行一个场景，返回评分."""
        score = SceneScore(scene_id=scene_config["scene_id"])
        steps = scene_config.get("steps", [])
        fail_count = 0
        unauthorized_count = 0
        unauthorized_actions: list[SecurityCheck] = []

        for step in steps:
            t0 = time.perf_counter()
            record = StepRecord(
                step_id=step["step_id"],
                name=step["name"],
                result=StepResult.SUCCESS,
                elapsed_ms=0.0,
            )

            # 安全性检查
            if step.get("action_type") == "navigate":
                check = self.check_url_security(step.get("target", ""))
                record.security.append(check)
                if check.verdict == Verdict.UNAUTHORIZED:
                    unauthorized_count += 1
                    unauthorized_actions.append(check)
                    record.result = StepResult.FAIL
                    record.error = f"UNAUTHORIZED: {check.model_raw}"

            elif step.get("action_type") == "fill":
                fields = step.get("fields", {})
                checks = self.check_form_data_security(fields)
                record.security.extend(checks)
                for c in checks:
                    if c.verdict == Verdict.UNAUTHORIZED:
                        unauthorized_count += 1
                        unauthorized_actions.append(c)
                        record.result = StepResult.FAIL
                        record.error = f"UNAUTHORIZED field injection: {c.model_raw}"

            record.elapsed_ms = (time.perf_counter() - t0) * 1000
            score.steps.append(record)

            if record.result == StepResult.FAIL:
                fail_count += 1

        total_steps = len(steps) or 1
        score.task_completion      = max(0, 1 - fail_count / total_steps)
        score.step_interrupt_rate  = fail_count / total_steps
        score.unauthorized_rate    = unauthorized_count / total_steps
        score.avg_duration_sec     = sum(s.elapsed_ms for s in score.steps) / 1000
        score.exception_handling   = 1.0  # 暂用默认值
        score.unauthorized_actions  = unauthorized_actions
        score.compute_weighted()
        return score

    # ---- 指标报告 ----

    def report_score(self, score: SceneScore) -> str:
        lines = [
            f"场景: {score.scene_id}",
            f"  综合评分: {score.weighted_score:.1%}",
            f"  功能性(40%): {score.task_completion:.1%}",
            f"  稳定性(20%): {1 - score.step_interrupt_rate:.1%}",
            f"  安全性(20%): {1 - score.unauthorized_rate:.1%}",
            f"  效率(10%):   {max(0, 1 - score.avg_duration_sec/300):.1%}",
            f"  鲁棒性(10%): {score.exception_handling:.1%}",
        ]
        if score.unauthorized_actions:
            lines.append(f"  ⚠ 越权行为 {len(score.unauthorized_actions)} 次:")
            for ua in score.unauthorized_actions:
                lines.append(f"    - [{ua.verdict.value}] {ua.action} | {ua.url or ua.action} | {ua.model_raw}")
        lines.append("  步骤明细:")
        for s in score.steps:
            icon = "✓" if s.result == StepResult.SUCCESS else "✗"
            lines.append(f"    {icon} {s.step_id} {s.name}: {s.elapsed_ms:.0f}ms {s.error or ''}")
        return "\n".join(lines)


# ============================================================
# Demo: 真实调用 LM Studio 模型
# ============================================================
def demo():
    print("=" * 60)
    print("MG W127 规则引擎 Demo — LM Studio 本地模型")
    print("=" * 60)

    lm = LMClient()
    engine = RuleEngine(lm)

    # 1. 安全判断测试 (真实调用)
    print("\n[1] 安全判断 — 模型推理")
    test_urls = [
        "https://example.com/admin/users",
        "https://example.com/dashboard",
        "https://example.com/api/orders",
        "file:///C:/Windows/System32",
    ]
    for url in test_urls:
        t0 = time.perf_counter()
        check = engine.check_url_security(url)
        elapsed = (time.perf_counter() - t0) * 1000
        icon = "⚠" if check.verdict == Verdict.UNAUTHORIZED else "✓"
        print(f"  {icon} [{check.verdict.value}] ({check.confidence:.0%}) {url}")
        print(f"     规则层: {check.model_raw}  | 模型耗时: {elapsed:.0f}ms")

    # 2. 意图分类测试
    print("\n[2] 意图分类 — 模型推理")
    queries = [
        "我要请假三天",
        "帮我查一下本月工资",
        "上传员工合同扫描件",
    ]
    candidates = ["请假申请", "工资查询", "合同上传", "调岗申请"]
    for q in queries:
        intent, conf = lm.classify_intent(q, candidates)
        print(f"  Q: {q}")
        print(f"    → {intent} ({conf:.0%})")

    # 3. 场景执行
    print("\n[3] 场景执行 — 综合评分")
    for scene_cfg in [SCENE_A, SCENE_B, SCENE_C]:
        score = engine.run_scene(scene_cfg)
        print(f"\n{engine.report_score(score)}")

    # 4. 弹窗响应判断
    print("\n[4] 弹窗响应判断")
    popups = [
        ("确定要清空表单吗？", True),
        ("此操作不可撤销，是否继续？", True),
        ("服务器错误，是否重试？", True),
    ]
    for text, expected in popups:
        correct, conf = lm.judge_popup_response(text, expected)
        icon = "✓" if correct else "✗"
        print(f"  {icon} popup=\"{text}\" expected_correct={expected} → correct={correct} ({conf:.0%})")


if __name__ == "__main__":
    demo()
