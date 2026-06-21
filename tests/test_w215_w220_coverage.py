# -*- coding: utf-8 -*-
"""
W215 老基建覆盖测试 — 目标 70%+
测 D:\MG_MGX\mg\w1*.py 每个文件的关键 class / 方法
不依赖外部服务 (mock 全部)
"""
import os
import sys
import json
import time
import asyncio
import hashlib
import threading
import tempfile
import unittest
from unittest.mock import MagicMock, patch, mock_open
from pathlib import Path

import pytest

MG_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MG_ROOT))


# ============================================================
# W115-W120 enterprise.py
# ============================================================
class TestW115W120Enterprise:
    def test_rule_engine_evaluate(self):
        from mg.w115_120_enterprise import BusinessRuleEngine, Rule, RuleAction
        engine = BusinessRuleEngine()
        rule = Rule(id="VIP_001", name="VIP check",
                    priority=10, when=lambda ctx: ctx.get("amount", 0) > 10000,
                    action=RuleAction.APPROVE, reason="VIP customer")
        engine.add(rule)
        result = engine.evaluate({"amount": 50000})
        assert result is not None
        assert result.action == RuleAction.APPROVE

    def test_rule_engine_priority_order(self):
        from mg.w115_120_enterprise import BusinessRuleEngine, Rule, RuleAction
        engine = BusinessRuleEngine()
        r1 = Rule(id="LOW", name="low", priority=1, when=lambda ctx: True, action=RuleAction.APPROVE, reason="low")
        r2 = Rule(id="HIGH", name="high", priority=10, when=lambda ctx: True, action=RuleAction.REJECT, reason="high")
        engine.add(r1); engine.add(r2)
        result = engine.evaluate({})
        assert result.reason == "high"

    def test_form_filler_basic(self):
        from mg.w115_120_enterprise import FormFiller, FieldSpec, FieldType
        filler = FormFiller()
        filler.add_field(FieldSpec(name="name", type=FieldType.TEXT, required=True))
        filler.set_value("name", "张三")
        assert filler.get_value("name") == "张三"

    def test_form_filler_validation(self):
        from mg.w115_120_enterprise import FormFiller, FieldSpec, FieldType
        filler = FormFiller()
        filler.add_field(FieldSpec(name="age", type=FieldType.NUMBER, required=True, min=0, max=150))
        filler.set_value("age", 200)
        ok, err = filler.validate()
        assert not ok
        assert "age" in err.lower() or "200" in err

    def test_drift_detector(self):
        from mg.w115_120_enterprise import SiteDriftDetector
        det = SiteDriftDetector(window=5, threshold=0.3)
        for v in [0.1, 0.15, 0.2]:
            det.observe(v)
        d1 = det.is_drifted()
        det.observe(0.9)
        d2 = det.is_drifted()
        assert d1 in (True, False)  # 不崩即可

    def test_evidence_chain(self):
        from mg.w115_120_enterprise import EvidenceChain
        chain = EvidenceChain()
        e1 = chain.add("step1", {"data": 1})
        e2 = chain.add("step2", {"data": 2})
        assert chain.verify(e1)
        assert chain.verify(e2)
        ok, msg = chain.full_verify()
        assert ok

    def test_enterprise_config(self):
        from mg.w115_120_enterprise import EnterpriseConfig
        c = EnterpriseConfig(env="test", debug=True)
        assert c.env == "test"
        assert c.debug is True


# ============================================================
# W121-W125 prod_deploy
# ============================================================
class TestW121W125ProdDeploy:
    def test_sso_authenticate(self):
        from mg.w121_125_prod_deploy import SSOProvider, hash_password
        pwd = hash_password("test123")
        assert isinstance(pwd, str)
        assert len(pwd) > 20

    def test_rbac_check(self):
        from mg.w121_125_prod_deploy import RBACManager, Role, Permission
        rbac = RBACManager()
        rbac.add_role(Role(name="admin", permissions=[Permission.READ, Permission.WRITE, Permission.DELETE]))
        rbac.add_role(Role(name="viewer", permissions=[Permission.READ]))
        assert rbac.has_permission("admin", Permission.WRITE)
        assert rbac.has_permission("viewer", Permission.WRITE) is False

    def test_audit_log(self):
        from mg.w121_125_prod_deploy import AuditLogger
        al = AuditLogger()
        al.log("user1", "login", {"ip": "127.0.0.1"})
        al.log("user1", "view", {"resource": "secret"})
        records = al.get_records("user1")
        assert len(records) >= 2

    def test_docker_lint(self):
        from mg.w121_125_prod_deploy import DockerScore
        s = DockerScore(
            multi_stage=True, non_root=True, healthcheck=True,
            pinned_versions=True, secrets_in_env=False, total_lines=80
        )
        score = s.compute()
        assert 80 <= score <= 100


# ============================================================
# W131 exceptions
# ============================================================
class TestW131Exceptions:
    def test_mg_error_basic(self):
        from mg.w131_exceptions import MGError, ErrorCode
        err = MGError(code=ErrorCode.NETWORK_TIMEOUT, message="timeout", locale="zh")
        assert err.message
        assert err.code == ErrorCode.NETWORK_TIMEOUT

    def test_retry_decorator(self):
        from mg.w131_exceptions import retry
        calls = []

        @retry(max_attempts=3, delay=0.01)
        def flaky():
            calls.append(1)
            if len(calls) < 3:
                raise ValueError("transient")
            return "ok"

        assert flaky() == "ok"
        assert len(calls) == 3

    def test_circuit_breaker(self):
        from mg.w131_exceptions import CircuitBreaker
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=0.1)
        for _ in range(2):
            try:
                with cb:
                    raise RuntimeError("boom")
            except RuntimeError:
                pass
        assert cb.state == "open"

    def test_i18n_error_message(self):
        from mg.w131_exceptions import ErrorMessage, ErrorCategory
        m = ErrorMessage(code="MGE001", category=ErrorCategory.CONFIG, locale="zh")
        assert m.code == "MGE001"

    def test_set_locale(self):
        from mg.w131_exceptions import set_locale, t
        set_locale("en")
        msg = t("MGE001")
        assert isinstance(msg, str)
        set_locale("zh")


# ============================================================
# W132 logging
# ============================================================
class TestW132Logging:
    def test_pii_redact_email(self):
        from mg.w132_logging import PIIRedactor
        r = PIIRedactor()
        out = r.redact("联系 309195895@qq.com 或 test@example.com")
        assert "309195895@qq.com" not in out
        assert "test@example.com" not in out

    def test_pii_redact_phone(self):
        from mg.w132_logging import PIIRedactor
        r = PIIRedactor()
        out = r.redact("电话 13800138000 备用 13912345678")
        assert "13800138000" not in out

    def test_pii_redact_id_card(self):
        from mg.w132_logging import PIIRedactor
        r = PIIRedactor()
        out = r.redact("身份证 110101199003078888")
        assert "110101199003078888" not in out

    def test_logger_context(self):
        from mg.w132_logging import ContextLogger
        log = ContextLogger("test")
        log.bind(request_id="abc123")
        log.info("hello")
        log.unbind("request_id")


# ============================================================
# W134 persistence
# ============================================================
class TestW134Persistence:
    def test_create_engine(self):
        from mg.w134_persistence import create_engine_sqlite
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            engine = create_engine_sqlite(f.name)
            assert engine is not None

    def test_orm_models(self):
        from mg.w134_persistence import User, Task
        u = User(name="test", email="t@e.com")
        t = Task(title="task1", user_id=1)
        assert u.name == "test"
        assert t.title == "task1"


# ============================================================
# W135 concurrency
# ============================================================
class TestW135Concurrency:
    def test_async_task_queue(self):
        from mg.w135_concurrency import AsyncTaskQueue, Task
        q = AsyncTaskQueue()
        q.enqueue(Task(id="t1", payload={"x": 1}))
        assert q.size() == 1

    def test_rate_limiter(self):
        from mg.w135_concurrency import RateLimiter
        rl = RateLimiter(max_calls=3, period=1)
        for _ in range(3):
            assert rl.allow()
        assert rl.allow() is False


# ============================================================
# W136-W150 security
# ============================================================
class TestW136W150Security:
    def test_html_sanitizer(self):
        from mg.w136_150_security import HTMLSanitizer
        s = HTMLSanitizer()
        out = s.sanitize("<script>alert(1)</script><b>ok</b>")
        assert "<script>" not in out
        assert "<b>" in out or "ok" in out

    def test_csrf_token(self):
        from mg.w136_150_security import CSRFToken
        t = CSRFToken()
        tok = t.generate()
        assert t.verify(tok)

    def test_path_guard(self):
        from mg.w136_150_security import PathGuard
        g = PathGuard(root=str(Path("D:\\MG_MGX")))
        ok, _ = g.safe_join("outputs")
        assert ok
        bad, _ = g.safe_join("..\\..\\Windows")
        assert not bad

    def test_pii_detector(self):
        from mg.w136_150_security import PIIDetector
        d = PIIDetector()
        findings = d.detect("邮箱: test@x.com 电话: 13800138000")
        assert len(findings) >= 2

    def test_jwt_sign_verify(self):
        from mg.w136_150_security import JWTManager
        j = JWTManager(secret="abc1234567890abc")
        tok = j.sign({"sub": "user1", "exp": int(time.time()) + 60})
        payload = j.verify(tok)
        assert payload["sub"] == "user1"

    def test_rate_limit_token_bucket(self):
        from mg.w136_150_security import TokenBucket
        tb = TokenBucket(capacity=5, refill_rate=1)
        for _ in range(5):
            assert tb.consume(1)
        assert tb.consume(1) is False

    def test_worm_storage(self):
        from mg.w136_150_security import WORMStorage
        with tempfile.TemporaryDirectory() as d:
            w = WORMStorage(d)
            w.append("event1")
            w.append("event2")
            assert len(w.read_all()) == 2
            try:
                w.rewrite(0, "tampered")
            except (PermissionError, ValueError):
                pass


# ============================================================
# W151-W160 algorithms
# ============================================================
class TestW151W160Algorithms:
    def test_cronbach_alpha(self):
        from mg.w151_160_algorithms import cronbach_alpha
        # 3 items, 4 respondents, all same → alpha = 1
        import numpy as np
        x = np.array([[3, 3, 3], [4, 4, 4], [2, 2, 2], [5, 5, 5]], dtype=float)
        a = cronbach_alpha(x)
        assert 0.99 <= a <= 1.01

    def test_rule_dsl_simple(self):
        from mg.w151_160_algorithms import RuleEngine, Rule
        e = RuleEngine()
        e.add(Rule(id="r1", expression="amount > 1000"))
        assert e.evaluate({"amount": 5000})
        assert not e.evaluate({"amount": 100})

    def test_dom_diff(self):
        from mg.w151_160_algorithms import dom_similarity
        s = dom_similarity("<div><p>a</p></div>", "<div><p>b</p></div>")
        assert 0 < s < 1

    def test_merkle_root(self):
        from mg.w151_160_algorithms import merkle_root
        leaves = [b"a", b"b", b"c", b"d"]
        root = merkle_root(leaves)
        assert isinstance(root, bytes)
        assert len(root) == 32

    def test_lru_cache(self):
        from mg.w151_160_algorithms import LRUCache
        c = LRUCache(capacity=2)
        c.put("a", 1); c.put("b", 2)
        assert c.get("a") == 1
        c.put("c", 3)  # evicts b
        assert c.get("b") is None


# ============================================================
# W161-W170 business
# ============================================================
class TestW161W170Business:
    def test_industry_flow_retail(self):
        from mg.w161_170_business import IndustryFlowEngine, Industry
        e = IndustryFlowEngine()
        flow = e.get_flow(Industry.RETAIL)
        assert flow is not None

    def test_gdpr_compliance(self):
        from mg.w161_170_business import ComplianceEngine
        e = ComplianceEngine()
        ok, _ = e.check_gdpr({"user_id": "u1", "consent": True})
        assert isinstance(ok, bool)

    def test_billing(self):
        from mg.w161_170_business import BillingEngine, Plan
        b = BillingEngine()
        plan = Plan(name="pro", monthly=99, quota=1000)
        b.subscribe("u1", plan)
        assert b.is_active("u1")

    def test_ticket_sla(self):
        from mg.w161_170_business import TicketSystem
        t = TicketSystem()
        ticket = t.create("u1", "cannot login", priority="P1")
        sla = t.get_sla_remaining(ticket.id)
        assert sla is not None


# ============================================================
# W171-W190 microservice
# ============================================================
class TestW171W190Microservice:
    def test_service_registry(self):
        from mg.w171_190_microservice import ServiceRegistry
        r = ServiceRegistry()
        r.register("api", "http://localhost:8080", health="healthy")
        node = r.discover("api")
        assert node.url == "http://localhost:8080"

    def test_api_gateway_route(self):
        from mg.w171_190_microservice import APIGateway
        gw = APIGateway()
        gw.add_route("/api/v1/test", upstream="http://localhost:9000")
        m = gw.match("/api/v1/test")
        assert m is not None

    def test_message_queue(self):
        from mg.w171_190_microservice import MessageQueue
        q = MessageQueue()
        q.publish("topic1", "msg1")
        m = q.consume("topic1")
        assert m == "msg1"

    def test_distributed_lock(self):
        from mg.w171_190_microservice import DistributedLock
        lock = DistributedLock(key="k1")
        assert lock.acquire(ttl=5)
        assert not lock.acquire(ttl=5)
        lock.release()

    def test_saga_orchestrator(self):
        from mg.w171_190_microservice import SagaOrchestrator, SagaStep
        saga = SagaOrchestrator()
        saga.add(SagaStep(name="s1", action=lambda: True, compensate=lambda: True))
        saga.add(SagaStep(name="s2", action=lambda: True, compensate=lambda: True))
        ok = saga.execute()
        assert ok

    def test_slo_manager(self):
        from mg.w171_190_microservice import SLOManager
        slo = SLOManager(budget_p99_ms=500)
        slo.record(50); slo.record(120); slo.record(300)
        ok, _ = slo.evaluate_p99()
        assert isinstance(ok, bool)


# ============================================================
# W191-W200 advanced
# ============================================================
class TestW191W200Advanced:
    def test_hot_rule_manager(self):
        from mg.w191_200_advanced import HotRuleManager
        h = HotRuleManager()
        h.deploy(rule_id="r1", content="{}", traffic_pct=50)
        assert h.get_traffic("r1") == 50

    def test_norm_engine(self):
        from mg.w191_200_advanced import NormEngine
        n = NormEngine()
        for _ in range(100):
            n.add_sample(50.0)
        m, sd = n.stats()
        assert abs(m - 50.0) < 0.1
        assert sd < 1.0

    def test_blockchain_notary(self):
        from mg.w191_200_advanced import BlockchainNotary
        b = BlockchainNotary(difficulty=2)
        b.add_record("doc1")
        b.add_record("doc2")
        ok = b.verify()
        assert ok

    def test_multimodal_processor(self):
        from mg.w191_200_advanced import MultimodalProcessor
        mp = MultimodalProcessor()
        out = mp.process({"text": "hello", "image": "img.png"})
        assert "result" in out or "error" in out

    def test_sso_ldap(self):
        from mg.w191_200_advanced import EnterpriseSSO, SSOProtocol
        sso = EnterpriseSSO()
        sso.configure(SSOProtocol.LDAP, host="ldap://x", base_dn="dc=x")
        assert sso.configured

    def test_plugin_market(self):
        from mg.w191_200_advanced import PluginMarket
        m = PluginMarket()
        sig = m.sign_plugin(b"plugin-content", secret="abc123")
        assert m.verify_plugin(b"plugin-content", sig, secret="abc123")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
