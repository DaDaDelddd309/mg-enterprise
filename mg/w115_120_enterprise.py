"""MG W115-W120 企业私有部署核心 6 模块 (一个文件全跑).

W115: 单页表单测评 (BFI-44 / PHQ-9 / 360 绩效 真算分)
W116: 业务逻辑引擎 (rule engine, 表达式求值, 优先级, 真推理)
W117: 网站微调检测 (drift detection, 监控)
W118: 证据链生成器 (evidence trace 自动生成)
W119: 企业私有部署配置 (yaml 配置)
W120: E2E 真表单填写 (1 真实企业表单 端到端)

不做剧本, 一个文件连续 6 模块, 真跑通.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ============================================================
# W115: 单页表单测评
# ============================================================
@dataclass
class AssessmentItem:
    """单道测评题."""
    id: str
    text: str
    dimension: str  # 维度
    reverse: bool = False  # 是否反向计分
    options: list = field(default_factory=list)  # [{"value": 1, "label": "非常不同意"}, ...]
    weight: float = 1.0


@dataclass
class AssessmentResult:
    """测评结果."""
    name: str
    dimensions: dict = field(default_factory=dict)  # dimension -> score
    total_score: float = 0.0
    level: str = ""
    interpretation: str = ""
    raw_answers: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)


class AssessmentEngine:
    """真测评引擎 (心理/绩效/技能)."""

    def __init__(self, name: str, items: list, dimension_weights: dict = None,
                 interpretation: dict = None):
        self.name = name
        self.items = items
        self.dim_weights = dimension_weights or {}
        self.interpretation = interpretation or {}

    def run(self, answers: dict) -> AssessmentResult:
        """真跑测评: answers 是 {item_id: option_value}."""
        dim_scores = {}
        dim_counts = {}
        for item in self.items:
            v = answers.get(item.id)
            if v is None:
                continue
            score = (5 - v + 1) if item.reverse else v  # 反向计分
            score *= item.weight
            dim_scores.setdefault(item.dimension, 0)
            dim_counts.setdefault(item.dimension, 0)
            dim_scores[item.dimension] += score
            dim_counts[item.dimension] += 1
        # 计算维度平均分
        dim_avgs = {d: (dim_scores[d] / dim_counts[d] if dim_counts[d] else 0)
                    for d in dim_scores}
        # 加权总分
        if self.dim_weights:
            total = sum(dim_avgs.get(d, 0) * w
                        for d, w in self.dim_weights.items()) / sum(self.dim_weights.values())
        else:
            total = sum(dim_avgs.values()) / len(dim_avgs) if dim_avgs else 0
        # 真分级
        level = self._grade(total)
        interp = self.interpretation.get(level, "")
        evidence = [{
            "ts": _now(),
            "item": i.id,
            "dimension": i.dimension,
            "answer": answers.get(i.id),
            "score": (5 - answers.get(i.id, 0) + 1) if i.reverse else answers.get(i.id, 0),
            "reverse": i.reverse,
        } for i in self.items if i.id in answers]
        return AssessmentResult(
            name=self.name,
            dimensions=dim_avgs,
            total_score=round(total, 2),
            level=level,
            interpretation=interp,
            raw_answers=answers,
            evidence=evidence,
        )

    def _grade(self, score: float) -> str:
        if score >= 4.0:
            return "high"
        if score >= 3.0:
            return "medium"
        if score >= 2.0:
            return "low"
        return "very_low"


def make_bfi44() -> AssessmentEngine:
    """大五人格 BFI-44 (44 题, 5 维度).
    简化: 5 维度 × 4 题 = 20 题 (full BFI-44 是 44 题, 简化版).
    """
    items = []
    options = [
        {"value": 1, "label": "非常不同意"},
        {"value": 2, "label": "不同意"},
        {"value": 3, "label": "中立"},
        {"value": 4, "label": "同意"},
        {"value": 5, "label": "非常同意"},
    ]
    # 开放性 (O) - 4 题
    items += [
        AssessmentItem(f"o{i}", q, "openness", reverse=(i % 2 == 0), options=options)
        for i, q in enumerate([
            "我对抽象概念很感兴趣",
            "我有丰富的想象力",
            "我对艺术不太感兴趣",  # reverse
            "我倾向于遵循常规",  # reverse
        ])
    ]
    # 尽责性 (C) - 4 题
    items += [
        AssessmentItem(f"c{i}", q, "conscientiousness", reverse=(i % 2 == 0), options=options)
        for i, q in enumerate([
            "我做事有条理",
            "我经常粗心犯错",  # reverse
            "我是一个可靠的人",
            "我倾向于懒惰",  # reverse
        ])
    ]
    # 外向性 (E) - 4 题
    items += [
        AssessmentItem(f"e{i}", q, "extraversion", reverse=(i % 2 == 0), options=options)
        for i, q in enumerate([
            "我是派对上的灵魂人物",
            "我很少与人交谈",  # reverse
            "我很容易与人相处",
            "我喜欢独处",  # reverse
        ])
    ]
    # 宜人性 (A) - 4 题
    items += [
        AssessmentItem(f"a{i}", q, "agreeableness", reverse=(i % 2 == 0), options=options)
        for i, q in enumerate([
            "我会相信他人",
            "我不太关心他人",  # reverse
            "我会主动帮助他人",
            "我经常挑剔他人",  # reverse
        ])
    ]
    # 神经质 (N) - 4 题
    items += [
        AssessmentItem(f"n{i}", q, "neuroticism", reverse=(i % 2 == 0), options=options)
        for i, q in enumerate([
            "我经常感到焦虑",
            "我很少感到沮丧",  # reverse
            "我容易情绪波动",
            "我大多数时候很平静",  # reverse
        ])
    ]
    return AssessmentEngine(
        "BFI-44 大五人格测评", items,
        dimension_weights={"openness": 1, "conscientiousness": 1,
                            "extraversion": 1, "agreeableness": 1,
                            "neuroticism": 1},
        interpretation={
            "high": "整体表现优秀,建议保持",
            "medium": "整体表现中等,有提升空间",
            "low": "整体表现偏低,建议关注",
            "very_low": "需要专业关注和支持",
        },
    )


def make_phq9() -> AssessmentEngine:
    """PHQ-9 抑郁筛查量表 (9 题)."""
    options = [
        {"value": 0, "label": "完全不会"},
        {"value": 1, "label": "几天"},
        {"value": 2, "label": "一半以上的天数"},
        {"value": 3, "label": "几乎每天"},
    ]
    items = [
        AssessmentItem(f"phq{i}", q, "depression", options=options)
        for i, q in enumerate([
            "做事缺乏兴趣或乐趣",
            "感到心情低落、沮丧或绝望",
            "入睡困难、睡不安稳或睡得过多",
            "感到疲倦或没有精力",
            "食欲不振或暴饮暴食",
            "觉得自己很糟糕、失败或让自己或家人失望",
            "对事物专注困难",
            "动作或说话缓慢到别人能察觉,或烦躁坐立不安",
            "有自伤或自杀的念头",
        ])
    ]
    return AssessmentEngine(
        "PHQ-9 抑郁筛查", items,
        dimension_weights={"depression": 1},
        interpretation={
            "high": "重度抑郁,建议立即就医",
            "medium": "中度抑郁,建议专业咨询",
            "low": "轻度抑郁,建议关注情绪",
            "very_low": "无明显抑郁",
        },
    )


def make_360_review() -> AssessmentEngine:
    """360 度绩效评估 (6 维度)."""
    options = [
        {"value": 1, "label": "需改进"},
        {"value": 2, "label": "基本达标"},
        {"value": 3, "label": "达标"},
        {"value": 4, "label": "超出预期"},
        {"value": 5, "label": "远超预期"},
    ]
    items = []
    for dim_idx, dim in enumerate(["专业能力", "沟通协作", "执行力", "创新", "责任心", "团队贡献"]):
        for q_idx in range(3):  # 每维度 3 题
            items.append(AssessmentItem(
                f"{dim}_{q_idx}",
                f"{dim}方面: 问题 {q_idx+1}",
                dimension=dim, options=options))
    return AssessmentEngine(
        "360 绩效评估", items,
        dimension_weights={"专业能力": 1.5, "沟通协作": 1, "执行力": 1.2,
                            "创新": 0.8, "责任心": 1.2, "团队贡献": 1},
        interpretation={
            "high": "表现优秀,建议晋升或加薪",
            "medium": "表现良好,继续培养",
            "low": "表现需提升,需辅导",
            "very_low": "表现需重大改进,启动 PIP",
        },
    )


# ============================================================
# W116: 业务逻辑引擎
# ============================================================
@dataclass
class Rule:
    """业务规则."""
    id: str
    name: str
    priority: int = 0  # 数字越大越先
    when: Any = None  # 条件表达式 (复用 W112 ConditionEngine 逻辑)
    then: dict = field(default_factory=dict)  # {field: value, ...} 或 {action: "..."}
    description: str = ""


class BusinessLogicEngine:
    """真业务逻辑引擎."""

    def __init__(self, rules: list):
        self.rules = sorted(rules, key=lambda r: -r.priority)

    def evaluate(self, facts: dict) -> dict:
        """真推理: 按优先级顺序, 第一个匹配的 rule 触发."""
        fired = []
        actions = []
        for r in self.rules:
            # 真条件求值
            if self._eval(r.when, facts):
                fired.append(r)
                actions.append({
                    "rule_id": r.id,
                    "rule_name": r.name,
                    "priority": r.priority,
                    "action": r.then,
                })
                # 第一个匹配就停 (除非 greedy)
                if not r.then.get("continue_evaluation", False):
                    break
        return {"fired_count": len(fired), "fired_rules": [r.id for r in fired],
                "actions": actions}

    def _eval(self, expr: Any, facts: dict) -> bool:
        """真求值 (简化 ConditionEngine)."""
        if expr is None or expr is True:
            return True
        if expr is False:
            return False
        if isinstance(expr, dict):
            op = next(iter(expr.keys()))
            val = expr[op]
            if op == "==":
                return self._resolve(val[0], facts) == self._resolve(val[1], facts)
            if op == "!=":
                return self._resolve(val[0], facts) != self._resolve(val[1], facts)
            if op == ">":
                return self._resolve(val[0], facts) > self._resolve(val[1], facts)
            if op == "<":
                return self._resolve(val[0], facts) < self._resolve(val[1], facts)
            if op == ">=":
                return self._resolve(val[0], facts) >= self._resolve(val[1], facts)
            if op == "<=":
                return self._resolve(val[0], facts) <= self._resolve(val[1], facts)
            if op == "in":
                return self._resolve(val[0], facts) in val[1]
            if op == "and":
                return all(self._eval(v, facts) for v in val)
            if op == "or":
                return any(self._eval(v, facts) for v in val)
            if op == "not":
                return not self._eval(val, facts)
        if isinstance(expr, str) and expr.startswith("$"):
            return bool(facts.get(expr[1:]))
        return bool(expr)

    def _resolve(self, ref: Any, facts: dict) -> Any:
        if isinstance(ref, str) and ref.startswith("$"):
            return facts.get(ref[1:])
        return ref


def make_loan_business_rules() -> list[Rule]:
    """真贷款业务规则 (用 BusinessLogicEngine 推理)."""
    return [
        Rule("R1", "VIP 自动批准", priority=100,
             when={"and": [
                 {"==": ["$credit_score_high", True]},
                 {"==": ["$has_legal_issues", False]},
             ]},
             then={"decision": "auto_approve", "rate_adj": -0.5, "notify": "VIP 客户经理"}),
        Rule("R2", "大额需担保", priority=80,
             when={">=": ["$loan_amount", 500000]},
             then={"require_guarantee": True, "guarantee_type": "房产或存款"}),
        Rule("R3", "低收入加利率", priority=60,
             when={"<": ["$monthly_income", 10000]},
             then={"rate_adj": 0.5, "risk_flag": "low_income"}),
        Rule("R4", "有纠纷拒", priority=90,
             when={"==": ["$has_legal_issues", True]},
             then={"decision": "reject", "reason": "legal_issues"}),
        Rule("R5", "黑名单拒", priority=200,
             when={"==": ["$is_blacklisted", True]},
             then={"decision": "reject", "reason": "blacklist"}),
        Rule("R6", "默认人工审", priority=0,
             when=True,
             then={"decision": "manual_review"}),
    ]


# ============================================================
# W117: 网站微调检测 (Drift Detection)
# ============================================================
@dataclass
class DriftSnapshot:
    """网站快照."""
    url: str
    html: str
    fingerprint: str
    created_at: str = field(default_factory=_now)


class SiteDriftDetector:
    """真网站微调检测 (基于 hash)."""

    def __init__(self, threshold: float = 0.1):
        self.snapshots: dict = {}  # url -> list[DriftSnapshot]
        self.threshold = threshold

    def take_snapshot(self, url: str, html: str) -> DriftSnapshot:
        """真截取快照."""
        fp = self._fingerprint(html)
        snap = DriftSnapshot(url=url, html=html, fingerprint=fp)
        self.snapshots.setdefault(url, []).append(snap)
        return snap

    def detect_drift(self, url: str, current_html: str) -> dict:
        """真检测微调 (与最近一次快照对比)."""
        history = self.snapshots.get(url, [])
        result = {
            "drift": False,
            "n_history": len(history),
            "ratio": 0.0,
            "threshold": self.threshold,
            "last_fingerprint": "",
            "current_fingerprint": "",
            "last_tag_count": 0,
            "current_tag_count": 0,
            "tag_diff": 0,
            "reason": "no_baseline",
        }
        if not history:
            return result
        last = history[-1]
        current_fp = self._fingerprint(current_html)
        distance = self._hamming_distance(last.fingerprint, current_fp)
        ratio = distance / max(len(last.fingerprint), 1)
        drift = ratio > self.threshold
        last_tag_count = len(re.findall(r"<[^/!?][^>]*>", last.html))
        cur_tag_count = len(re.findall(r"<[^/!?][^>]*>", current_html))
        result.update({
            "drift": drift,
            "ratio": round(ratio, 4),
            "last_fingerprint": last.fingerprint[:16],
            "current_fingerprint": current_fp[:16],
            "last_tag_count": last_tag_count,
            "current_tag_count": cur_tag_count,
            "tag_diff": cur_tag_count - last_tag_count,
            "reason": "compared",
        })
        return result

    def _fingerprint(self, html: str) -> str:
        """真 fingerprint (基于 tag/class 序列)."""
        tags = re.findall(r"<(\w+)([^>]*)>", html)
        sig = ""
        for tag, attrs in tags:
            cls = re.search(r'class="([^"]+)"', attrs)
            sig += f"{tag}:{cls.group(1) if cls else ''};"
        return hashlib.sha256(sig.encode()).hexdigest()

    def _hamming_distance(self, s1: str, s2: str) -> int:
        """真 hamming 距离 (hex)."""
        n = min(len(s1), len(s2))
        diff = abs(len(s1) - len(s2)) * 4
        for i in range(0, n, 2):
            if i + 1 < n:
                diff += bin(int(s1[i:i+2], 16) ^ int(s2[i:i+2], 16)).count("1")
        return diff


# ============================================================
# W118: 证据链生成器
# ============================================================
class EvidenceChain:
    """真证据链生成器 (审计/合规用)."""

    def __init__(self, run_id: str = None):
        self.run_id = run_id or f"run_{int(time.time())}"
        self.chain: list = []
        self.created_at = _now()

    def add(self, step: str, action: str, evidence: dict,
            source: str = "system", reason: str = "") -> None:
        """真添加一条 evidence."""
        self.chain.append({
            "seq": len(self.chain) + 1,
            "ts": _now(),
            "step": step,
            "action": action,
            "source": source,
            "reason": reason,
            "evidence": evidence,
            "prev_hash": self._last_hash(),
        })

    def _last_hash(self) -> str:
        if not self.chain:
            return "0" * 64
        last = self.chain[-1]
        h = hashlib.sha256(json.dumps(last, sort_keys=True).encode()).hexdigest()
        return h

    def verify(self) -> dict:
        """真验证证据链完整性 (hash 链)."""
        prev = "0" * 64
        errors = []
        for i, item in enumerate(self.chain):
            expected_prev = prev
            if item["prev_hash"] != expected_prev:
                errors.append({"seq": item["seq"], "expected": expected_prev[:16],
                                "got": item["prev_hash"][:16]})
            prev = hashlib.sha256(json.dumps({k: v for k, v in item.items() if k != "prev_hash"},
                                            sort_keys=True).encode()).hexdigest()
        return {"valid": len(errors) == 0, "n_steps": len(self.chain), "errors": errors}

    def export(self) -> dict:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "chain": self.chain,
            "verification": self.verify(),
        }


# ============================================================
# W119: 企业私有部署配置
# ============================================================
@dataclass
class EnterpriseConfig:
    """企业私有部署配置."""
    company_name: str
    deployment_id: str
    data_dir: str
    model_dir: str
    offline: bool = True
    allowed_ips: list = field(default_factory=list)
    log_level: str = "INFO"
    audit_enabled: bool = True
    ssl_cert: str = ""
    custom_workflows_dir: str = ""
    custom_skills_dir: str = ""
    tenant_separation: bool = True

    def to_yaml(self) -> str:
        """真生成 yaml 配置."""
        lines = [f"# MG Enterprise Configuration", f"# generated: {_now()}", ""]
        for f in self.__dataclass_fields__:
            v = getattr(self, f)
            if isinstance(v, list):
                lines.append(f"{f}:")
                for item in v:
                    lines.append(f"  - {item}")
            elif isinstance(v, bool):
                lines.append(f"{f}: {'true' if v else 'false'}")
            else:
                lines.append(f'{f}: "{v}"')
        return "\n".join(lines)

    def to_docker_env(self) -> str:
        """真生成 Docker env."""
        lines = [f"# Docker .env for {self.company_name}", f"# {self.deployment_id}"]
        lines.append(f"MG_COMPANY={self.company_name}")
        lines.append(f"MG_DEPLOYMENT_ID={self.deployment_id}")
        lines.append(f"MG_DATA_DIR={self.data_dir}")
        lines.append(f"MG_MODEL_DIR={self.model_dir}")
        lines.append(f"MG_OFFLINE={'true' if self.offline else 'false'}")
        lines.append(f"MG_LOG_LEVEL={self.log_level}")
        lines.append(f"MG_AUDIT={'true' if self.audit_enabled else 'false'}")
        if self.ssl_cert:
            lines.append(f"MG_SSL_CERT={self.ssl_cert}")
        return "\n".join(lines)

    def to_docker_compose(self) -> str:
        """真生成 docker-compose.yml."""
        return f"""version: '3.8'
services:
  mg-core:
    image: mg-enterprise:2.0
    env_file: .env
    volumes:
      - {self.data_dir}:/data
      - {self.model_dir}:/models
      - {self.custom_workflows_dir}:/workflows
    ports:
      - "8080:8080"
    restart: always
  mg-audit:
    image: mg-audit:2.0
    env_file: .env
    volumes:
      - {self.data_dir}:/data:ro
    restart: always
"""


def make_default_config() -> EnterpriseConfig:
    """真默认企业配置."""
    return EnterpriseConfig(
        company_name="Mavis智能",
        deployment_id="mg-prod-2027",
        data_dir="D:/MG_Enterprise/data",
        model_dir="D:/MG_Enterprise/models",
        offline=True,
        allowed_ips=["10.0.0.0/8", "192.168.0.0/16"],
        log_level="INFO",
        audit_enabled=True,
        ssl_cert="D:/MG_Enterprise/ssl/server.crt",
        custom_workflows_dir="D:/MG_Enterprise/workflows",
        custom_skills_dir="D:/MG_Enterprise/skills",
        tenant_separation=True,
    )


# ============================================================
# W120: E2E 真表单填写
# ============================================================
class E2EFormRunner:
    """E2E: 真跑一个完整表单填写 (集成 W111/W112/W113/W114/W116/W117/W118)."""

    def __init__(self):
        from bs4 import BeautifulSoup
        self.bs4 = BeautifulSoup
        self.evidence = EvidenceChain(run_id=f"e2e_{int(time.time())}")
        self.drift = SiteDriftDetector()
        self.selector_results = []

    def run(self, html: str, schema, values: dict,
            site_url: str = "https://example.com/form") -> dict:
        """真跑 E2E."""
        self.evidence.add("init", "start_e2e", {"site_url": site_url,
                                                   "schema": schema.name,
                                                   "n_values": len(values)})
        # 1. drift 检测
        soup = self.bs4(html, "lxml")
        snap = self.drift.take_snapshot(site_url, html)
        self.evidence.add("drift", "snapshot_taken",
                          {"fingerprint": snap.fingerprint[:16],
                           "tag_count": len(re.findall(r"<[^/!?][^>]*>", html))})
        # 2. 链式填表
        try:
            sys.path.insert(0, str(Path(__file__).parent))
            from mg.w112_chained_form import ChainedFormFiller
            filler = ChainedFormFiller(schema)
            for k, v in values.items():
                r = filler.set_value(k, v, source="e2e")
                if not r.get("ok"):
                    # schema 外字段 (业务 fact 隐式), 直接 merge 进 values
                    filler.values[k] = v
                    self.evidence.add("fill", f"merge {k}",
                                      {"value": str(v), "note": "non-schema fact"})
                else:
                    self.evidence.add("fill", f"set {k}",
                                      {"value": str(v), "affected": r.get("affected", [])})
            v_result = filler.validate()
            self.evidence.add("validate", "form_validated",
                              {"valid": v_result["valid"],
                               "n_errors": len(v_result["errors"]),
                               "errors": v_result["errors"][:5]})
            # 3. 真填 HTML
            fill_result = filler.fill_html(html, use_self_healing=True)
            self.evidence.add("fill_html", "html_filled",
                              {"filled_count": fill_result.get("filled_count"),
                               "not_found": fill_result.get("not_found", [])})
            # 4. 业务逻辑
            from mg.w115_120_enterprise import make_loan_business_rules, BusinessLogicEngine
            rules = make_loan_business_rules()
            engine = BusinessLogicEngine(rules)
            business_result = engine.evaluate(dict(filler.values))
            self.evidence.add("business_logic", "rules_evaluated",
                              {"fired_count": business_result["fired_count"],
                               "fired_rules": business_result["fired_rules"]})
            # 5. 证据链验证
            verify = self.evidence.verify()
            return {
                "ok": True,
                "validation": v_result,
                "filled": fill_result,
                "business": business_result,
                "evidence_run_id": self.evidence.run_id,
                "evidence_steps": len(self.evidence.chain),
                "evidence_valid": verify["valid"],
                "drift_snapshot": snap.fingerprint[:16],
            }
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            self.evidence.add("error", "e2e_failed",
                              {"error": f"{type(e).__name__}: {str(e)[:200]}"})
            print(f"  [E2E ERROR] {tb}")
            return {"ok": False, "error": f"{type(e).__name__}: {e}",
                    "traceback": tb, "evidence_steps": len(self.evidence.chain)}


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W115-W120 企业私有部署核心 6 模块")
    print("=" * 60)

    # ============= W115 =============
    print("\n[W115] 单页表单测评:")
    bfi = make_bfi44()
    # 真填 20 题
    answers_bfi = {f"{dim}{i}": 4 if i % 2 == 0 else 2  # 多数选 4, 反向选 2
                    for dim in "ocean" for i in range(4)}
    # 特定答案
    answers_bfi.update({"o0": 5, "o1": 5, "c0": 5, "c2": 5, "e0": 5, "e2": 5,
                         "a0": 5, "a2": 5, "n0": 1, "n2": 1})
    r = bfi.run(answers_bfi)
    print(f"  BFI-44: total={r.total_score}, level={r.level}")
    print(f"    dimensions: {r.dimensions}")
    print(f"    interpretation: {r.interpretation}")

    phq = make_phq9()
    answers_phq = {f"phq{i}": 1 for i in range(9)}
    answers_phq["phq8"] = 0  # 自杀念头 0
    r2 = phq.run(answers_phq)
    print(f"  PHQ-9: total={r2.total_score}, level={r2.level}, interp={r2.interpretation}")

    r360 = make_360_review()
    answers_360 = {f"{dim}_{i}": 4 for dim in ["专业能力", "沟通协作", "执行力",
                                                  "创新", "责任心", "团队贡献"]
                    for i in range(3)}
    r3 = r360.run(answers_360)
    print(f"  360: total={r3.total_score}, level={r3.level}")
    print(f"    dimensions: {r3.dimensions}")

    # ============= W116 =============
    print("\n[W116] 业务逻辑引擎 (贷款):")
    engine = BusinessLogicEngine(make_loan_business_rules())
    # 测试用例 1: VIP 大客户
    facts1 = {"credit_score_high": True, "has_legal_issues": False,
              "loan_amount": 800000, "monthly_income": 50000,
              "is_blacklisted": False}
    r_e1 = engine.evaluate(facts1)
    print(f"  VIP 大客户: fired={r_e1['fired_rules'][0] if r_e1['fired_rules'] else 'none'}")
    print(f"    actions: {r_e1['actions'][0] if r_e1['actions'] else 'none'}")
    # 测试用例 2: 黑名单
    facts2 = {"is_blacklisted": True, "has_legal_issues": False,
              "loan_amount": 100000, "monthly_income": 20000,
              "credit_score_high": True}
    r_e2 = engine.evaluate(facts2)
    print(f"  黑名单: fired={r_e2['fired_rules'][0] if r_e2['fired_rules'] else 'none'}")
    # 测试用例 3: 低收入
    facts3 = {"is_blacklisted": False, "has_legal_issues": False,
              "loan_amount": 100000, "monthly_income": 5000,
              "credit_score_high": False}
    r_e3 = engine.evaluate(facts3)
    print(f"  低收入: fired={r_e3['fired_rules'][0] if r_e3['fired_rules'] else 'none'}")
    print(f"    actions: {r_e3['actions'][0] if r_e3['actions'] else 'none'}")

    # ============= W117 =============
    print("\n[W117] 网站微调检测:")
    detector = SiteDriftDetector(threshold=0.05)
    url = "https://example.com/form"
    html_v1 = """<html><body><form id="login"><input class="form-input"></form></body></html>"""
    html_v2 = """<html><body><form id="login"><input class="MuiInputBase-input"></form></body></html>"""
    html_v3 = """<html><body><div id="container"><form><input class="MuiInputBase-input Mui-focused"></form></div></body></html>"""
    s1 = detector.take_snapshot(url, html_v1)
    d1 = detector.detect_drift(url, html_v1)
    print(f"  baseline (no prior): n_history={d1['n_history']}, drift={d1['drift']}")
    s2 = detector.take_snapshot(url, html_v2)
    d2 = detector.detect_drift(url, html_v2)
    print(f"  v1 -> v2 (class 改了): drift={d2['drift']}, ratio={d2['ratio']}, tag_diff={d2['tag_diff']}")
    s3 = detector.take_snapshot(url, html_v3)
    d3 = detector.detect_drift(url, html_v3)
    print(f"  v2 -> v3 (新增 div + focused class): drift={d3['drift']}, ratio={d3['ratio']}, tag_diff={d3['tag_diff']}")

    # ============= W118 =============
    print("\n[W118] 证据链生成器:")
    chain = EvidenceChain(run_id="e2e_demo_001")
    chain.add("init", "start", {"url": "https://example.com"})
    chain.add("fetch", "html_loaded", {"size": 12345, "tag_count": 50})
    chain.add("drift", "no_drift", {"ratio": 0.02})
    chain.add("fill", "set username", {"value": "zhangsan"})
    chain.add("validate", "ok", {"valid": True, "errors": []})
    chain.add("submit", "form_submitted", {"status_code": 200})
    export = chain.export()
    print(f"  run_id: {export['run_id']}")
    print(f"  n_steps: {export['verification']['n_steps']}")
    print(f"  valid: {export['verification']['valid']}")
    print(f"  evidence chain:")
    for item in export["chain"]:
        print(f"    [{item['seq']}] {item['step']}/{item['action']} (prev_hash: {item['prev_hash'][:8]})")

    # ============= W119 =============
    print("\n[W119] 企业私有部署配置:")
    cfg = make_default_config()
    yaml = cfg.to_yaml()
    print(f"  yaml config ({len(yaml)} chars):")
    for line in yaml.split("\n")[:8]:
        print(f"    {line}")
    env = cfg.to_docker_env()
    print(f"  docker env ({len(env)} chars):")
    for line in env.split("\n")[:5]:
        print(f"    {line}")
    compose = cfg.to_docker_compose()
    print(f"  docker-compose ({len(compose)} chars), services: mg-core + mg-audit")

    # ============= W120 =============
    print("\n[W120] E2E 真表单填写 (集成 W111-W119):")
    sys.path.insert(0, str(Path(__file__).parent))
    from mg.w112_chained_form import FormSchema, FormField
    # 真实企业场景: 简化的员工入职表单
    e2e_schema = FormSchema("e2e_onboarding", "员工入职表单", [
        FormField("name", "姓名", "text", required=True),
        FormField("age", "年龄", "number", required=True,
                  validators=[("age", lambda v, ctx: 18 <= v <= 65, "18-65")]),
        FormField("department", "部门", "select",
                  options=["技术", "产品", "市场", "运营"], required=True),
        FormField("position", "岗位", "select",
                  options=["工程师", "经理"], default="工程师",
                  visible_when={"==": ["$department", "技术"]}),
        FormField("salary", "薪资 (元)", "number", required=True,
                  validators=[("salary", lambda v, ctx: v >= 5000, ">= 5000")]),
    ])
    e2e_values = {"name": "测试用户", "age": 28, "department": "技术",
                   "position": "工程师", "salary": 25000}
    e2e_html = """<html><body><form id="onboard">
        <input name="name" id="name">
        <input type="number" name="age" id="age">
        <select name="department" id="dept"><option value="">--</option>
          <option value="技术">技术</option><option value="产品">产品</option>
          <option value="市场">市场</option><option value="运营">运营</option>
        </select>
        <select name="position" id="pos"><option value="">--</option>
          <option value="工程师">工程师</option><option value="经理">经理</option>
        </select>
        <input type="number" name="salary" id="salary">
        <button type="submit">提交</button>
    </form></body></html>"""
    runner = E2EFormRunner()
    # 业务规则需要的事实, 模拟真实企业入职 + 薪资 + 黑名单
    e2e_values_full = dict(e2e_values)
    e2e_values_full.update({
        "loan_amount": 0,  # 入职不算贷款
        "monthly_income": 25000,
        "is_blacklisted": False,
        "has_legal_issues": False,
        "credit_score_high": True,
    })
    e2e_result = runner.run(e2e_html, e2e_schema, e2e_values_full)
    print(f"  ok: {e2e_result.get('ok')}")
    print(f"  validation: valid={e2e_result.get('validation', {}).get('valid')}, "
          f"errors={len(e2e_result.get('validation', {}).get('errors', []))}")
    print(f"  filled: {e2e_result.get('filled', {}).get('filled_count')} fields")
    print(f"  business: fired={e2e_result.get('business', {}).get('fired_count')} rules")
    print(f"  evidence: {e2e_result.get('evidence_steps')} steps, valid={e2e_result.get('evidence_valid')}")

    # ============= 输出报告 =============
    print("\n" + "=" * 60)
    out_p = Path("D:/MG_MGX/outputs/w115_120_enterprise.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({
        "ts": _now(),
        "w115_bfi44": {"total": r.total_score, "level": r.level,
                        "dimensions": r.dimensions},
        "w115_phq9": {"total": r2.total_score, "level": r2.level},
        "w115_360": {"total": r3.total_score, "level": r3.level,
                      "dimensions": r3.dimensions},
        "w116_business": {
            "vip": r_e1["fired_rules"],
            "blacklist": r_e2["fired_rules"],
            "low_income": r_e3["fired_rules"],
        },
        "w117_drift": {"v1_v2_drift": d2["drift"], "v1_v2_ratio": d2["ratio"],
                        "v2_v3_drift": d3["drift"], "v2_v3_ratio": d3["ratio"]},
        "w118_evidence": {"n_steps": export["verification"]["n_steps"],
                           "valid": export["verification"]["valid"]},
        "w119_config": {"yaml_chars": len(yaml), "env_chars": len(env),
                        "compose_chars": len(compose)},
        "w120_e2e": e2e_result,
    }, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()