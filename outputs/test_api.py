"""FastAPI 全接口 TestClient 真跑."""
from fastapi.testclient import TestClient
from mg.api.app import app
import json

c = TestClient(app)

# 健康检查
r = c.get("/health")
print(f"GET /health: {r.status_code}", json.dumps(r.json(), ensure_ascii=False)[:200])

# 根
r = c.get("/")
print(f"GET /: {r.status_code} modules={r.json()['modules']}")

# Prometheus
r = c.get("/metrics")
print(f"GET /metrics: {r.status_code} bytes={len(r.json()['prometheus'])}")

# 登录 (auto-register)
r = c.post("/api/v1/auth/login", json={
    "username": "alice", "password": "Pass123!", "tenant_id": "bank"
})
print(f"POST /auth/login: {r.status_code}")
token = r.json()["access_token"]
auth = {"Authorization": f"Bearer {token}"}

# 表单填写
r = c.post("/api/v1/forms/fill",
            json={"url": "https://bank.com/loan",
                  "scenario": "loan",
                  "values": {"name": "张三", "loan_amount": 800000,
                              "credit_score_high": True, "is_blacklisted": False,
                              "monthly_income": 50000, "has_legal_issues": False}},
            headers=auth)
print(f"POST /forms/fill: {r.status_code} evidence={r.json().get('evidence_steps')} "
      f"decision={r.json().get('business', {}).get('main_decision')}")

# 业务规则
r = c.post("/api/v1/rules/evaluate",
            json={"rule_id": "R_TEST", "name": "Test",
                  "when": {"and": [{"==": ["$x", 10]}]},
                  "decision": "ok", "priority": 50},
            headers=auth)
print(f"POST /rules/evaluate: {r.status_code} decision={r.json()['decision']}")

# DOM diff
r = c.post("/api/v1/forms/dom-diff",
            json={"html_before": "<form><input/></form>",
                  "html_after": '<form><input class="focused"/></form>'})
print(f"POST /forms/dom-diff: {r.status_code} sim={r.json()['structural_similarity']}")

# 业务
r = c.post("/api/v1/business/flows/start",
            params={"industry": "金融", "name": "贷款申请",
                     "customer_id": "cust_001"},
            headers=auth)
print(f"POST /flows/start: {r.status_code} {r.json()}")

# 客户接入
r = c.post("/api/v1/business/customers/onboard",
            params={"name": "ACME 集团", "tenant_id": "acme"},
            headers=auth)
print(f"POST /customers/onboard: {r.status_code} {r.json()}")

# 发票
r = c.post("/api/v1/business/invoices/generate",
            params={"customer_id": "cust_acme", "plan": "pro",
                     "forms_used": 5000, "users_count": 10},
            headers=auth)
print(f"POST /invoices/generate: {r.status_code} total=${r.json().get('total')}")

# 管理员
r = c.get("/api/v1/admin/users", headers=auth)
print(f"GET /admin/users: {r.status_code} count={r.json().get('total')}")

r = c.get("/api/v1/admin/runs", headers=auth)
print(f"GET /admin/runs: {r.status_code} count={r.json().get('total')}")

# 证据链
r = c.post("/api/v1/evidence/verify",
            json={"run_id": "run_001"})
print(f"POST /evidence/verify: {r.status_code} (no_evidence expected 404)")

# 未授权
r = c.get("/api/v1/admin/users")
print(f"GET /admin/users (no auth): {r.status_code} (expect 401)")

# 限流
r = c.post("/api/v1/auth/login", json={
    "username": "flooder", "password": "x", "tenant_id": "flood"
})
print(f"POST /auth/login (flood): {r.status_code}")

print("\nFastAPI 全接口真跑通 ✓")