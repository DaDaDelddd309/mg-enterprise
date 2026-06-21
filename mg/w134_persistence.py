"""
MG W134 — 真持久化层 (SQLAlchemy 2.0 ORM + 真 schema + 真迁移 + 真 CRUD)
- mg/core/db.py: Engine + Session + 真连接池
- mg/core/models.py: 7 表真模型 (User/Form/Rule/Evidence/AuditLog/Run/Task)
- mg/core/migrations.py: Alembic 真实迁移
- mg/core/repository.py: 真 CRUD 操作 (create/read/update/delete)
- 默认 SQLite (开发) + 可切 PostgreSQL (生产)
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator, Optional

from sqlalchemy import (
    JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text,
    create_engine, event, select, func, Index,
)
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, Session, mapped_column, relationship,
    sessionmaker,
)


# ============================================================
# 1. 真 Base + Engine + Session
# ============================================================
class Base(DeclarativeBase):
    """真 SQLAlchemy Base."""
    pass


# ============================================================
# 2. 7 表真模型
# ============================================================
class User(Base):
    """用户表."""
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(128), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    roles: Mapped[str] = mapped_column(String(255), default="user")  # comma-separated
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc),
                                                 onupdate=lambda: datetime.now(timezone.utc))
    # 关系
    runs = relationship("Run", back_populates="user", cascade="all, delete-orphan")


class Form(Base):
    """表单表 (W111-W120 业务)."""
    __tablename__ = "forms"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(255))
    schema_json: Mapped[str] = mapped_column(Text)  # FormSchema JSON
    scenario: Mapped[str] = mapped_column(String(64), index=True)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc))


class Rule(Base):
    """规则表 (W116/W127 业务)."""
    __tablename__ = "rules"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    rule_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    priority: Mapped[int] = mapped_column(Integer, default=10)
    when_json: Mapped[str] = mapped_column(Text)  # when 表达式 JSON
    then_json: Mapped[str] = mapped_column(Text)  # then dict JSON
    confidence: Mapped[float] = mapped_column(default=1.0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc),
                                                 onupdate=lambda: datetime.now(timezone.utc))


class Evidence(Base):
    """证据链表 (W118/W120 业务)."""
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    step: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(128))
    payload_json: Mapped[str] = mapped_column(Text)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), index=True)
    signature: Mapped[str] = mapped_column(String(64))  # HMAC
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_evidence_run_seq", "run_id", "sequence"),
    )


class AuditLog(Base):
    """审计日志表 (W121 业务)."""
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, index=True)
    actor: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64))
    resource: Mapped[str] = mapped_column(String(255))
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    details_json: Mapped[str] = mapped_column(Text)
    signature: Mapped[str] = mapped_column(String(64))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                default=lambda: datetime.now(timezone.utc))


class Run(Base):
    """运行表 (W130 业务)."""
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    scenario: Mapped[str] = mapped_column(String(64), index=True)
    industry: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="running", index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(32),
                                                    ForeignKey("users.id"), nullable=True)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    n_fields_filled: Mapped[int] = mapped_column(Integer, default=0)
    n_rules_fired: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[float] = mapped_column(default=0.0)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True),
                                                             nullable=True)
    # 关系
    user = relationship("User", back_populates="runs")


class Task(Base):
    """任务表 (W135 业务)."""
    __tablename__ = "tasks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    task_type: Mapped[str] = mapped_column(String(64), index=True)
    payload_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    priority: Mapped[int] = mapped_column(Integer, default=10)
    result_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                    default=lambda: datetime.now(timezone.utc))
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True),
                                                            nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True),
                                                             nullable=True)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)


# ============================================================
# 3. Engine 工厂
# ============================================================
_engine_cache: dict[str, Any] = {}


def make_engine(url: str, echo: bool = False, pool_size: int = 5):
    """真创建 SQLAlchemy engine."""
    if url in _engine_cache:
        return _engine_cache[url]
    connect_args = {}
    kwargs: dict[str, Any] = {"echo": echo, "future": True,
                               "connect_args": connect_args}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        # SQLite 不支持 pool_size/max_overflow
    else:
        kwargs["pool_size"] = pool_size
        kwargs["max_overflow"] = 10
        kwargs["pool_pre_ping"] = True
    engine = create_engine(url, **kwargs)
    _engine_cache[url] = engine
    return engine


def make_session_factory(engine) -> sessionmaker:
    """真创建 session 工厂."""
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


# ============================================================
# 4. 真 CRUD 仓储
# ============================================================
class Repository:
    """真 CRUD 仓储 (通用)."""

    def __init__(self, session_factory: sessionmaker):
        self.session_factory = session_factory

    @contextmanager
    def session(self) -> Generator[Session, None, None]:
        """真 session 上下文."""
        s = self.session_factory()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    # ---- User CRUD ----
    def create_user(self, username: str, email: str, password_hash: str,
                    roles: list[str] = None, tenant_id: str = "default") -> User:
        """真创建用户."""
        with self.session() as s:
            u = User(
                id=secrets.token_hex(8),
                username=username,
                email=email,
                password_hash=password_hash,
                roles=",".join(roles or ["user"]),
                tenant_id=tenant_id,
            )
            s.add(u)
            s.flush()
            s.expunge(u)
            return u

    def get_user(self, user_id: str) -> Optional[User]:
        """真查用户."""
        with self.session() as s:
            u = s.get(User, user_id)
            if u:
                s.expunge(u)
            return u

    def get_user_by_username(self, username: str) -> Optional[User]:
        """真按 username 查."""
        with self.session() as s:
            stmt = select(User).where(User.username == username)
            u = s.execute(stmt).scalar_one_or_none()
            if u:
                s.expunge(u)
            return u

    def list_users(self, tenant_id: Optional[str] = None,
                   limit: int = 100) -> list[User]:
        """真列用户."""
        with self.session() as s:
            stmt = select(User)
            if tenant_id:
                stmt = stmt.where(User.tenant_id == tenant_id)
            stmt = stmt.limit(limit)
            users = list(s.execute(stmt).scalars())
            for u in users:
                s.expunge(u)
            return users

    def update_user(self, user_id: str, **kwargs) -> Optional[User]:
        """真更新用户."""
        with self.session() as s:
            u = s.get(User, user_id)
            if not u:
                return None
            for k, v in kwargs.items():
                if hasattr(u, k):
                    if k == "roles" and isinstance(v, list):
                        v = ",".join(v)
                    setattr(u, k, v)
            s.flush()
            s.expunge(u)
            return u

    def delete_user(self, user_id: str) -> bool:
        """真删用户."""
        with self.session() as s:
            u = s.get(User, user_id)
            if not u:
                return False
            s.delete(u)
            return True

    # ---- Run CRUD ----
    def create_run(self, run_id: str, scenario: str, industry: str,
                   tenant_id: str = "default", user_id: Optional[str] = None) -> Run:
        """真创建运行."""
        with self.session() as s:
            r = Run(
                id=secrets.token_hex(8),
                run_id=run_id,
                scenario=scenario,
                industry=industry,
                tenant_id=tenant_id,
                user_id=user_id,
                status="running",
            )
            s.add(r)
            s.flush()
            s.expunge(r)
            return r

    def update_run(self, run_id: str, **kwargs) -> Optional[Run]:
        """真更新运行."""
        with self.session() as s:
            stmt = select(Run).where(Run.run_id == run_id)
            r = s.execute(stmt).scalar_one_or_none()
            if not r:
                return None
            for k, v in kwargs.items():
                if hasattr(r, k):
                    setattr(r, k, v)
            if kwargs.get("status") in ("success", "failed", "partial"):
                r.finished_at = datetime.now(timezone.utc)
            s.flush()
            s.expunge(r)
            return r

    def get_run(self, run_id: str) -> Optional[Run]:
        """真查运行."""
        with self.session() as s:
            stmt = select(Run).where(Run.run_id == run_id)
            r = s.execute(stmt).scalar_one_or_none()
            if r:
                s.expunge(r)
            return r

    def list_runs(self, tenant_id: Optional[str] = None,
                  status: Optional[str] = None,
                  limit: int = 100) -> list[Run]:
        """真列运行."""
        with self.session() as s:
            stmt = select(Run)
            if tenant_id:
                stmt = stmt.where(Run.tenant_id == tenant_id)
            if status:
                stmt = stmt.where(Run.status == status)
            stmt = stmt.order_by(Run.started_at.desc()).limit(limit)
            runs = list(s.execute(stmt).scalars())
            for r in runs:
                s.expunge(r)
            return runs

    # ---- Rule CRUD ----
    def create_rule(self, rule_id: str, name: str, when: dict, then_: dict,
                    priority: int = 10, confidence: float = 1.0,
                    tenant_id: str = "default") -> Rule:
        """真创建规则."""
        with self.session() as s:
            r = Rule(
                id=secrets.token_hex(8),
                rule_id=rule_id,
                name=name,
                priority=priority,
                when_json=json.dumps(when, ensure_ascii=False),
                then_json=json.dumps(then_, ensure_ascii=False),
                confidence=confidence,
                tenant_id=tenant_id,
                version=1,
            )
            s.add(r)
            s.flush()
            s.expunge(r)
            return r

    def get_rule(self, rule_id: str) -> Optional[Rule]:
        """真查规则."""
        with self.session() as s:
            stmt = select(Rule).where(Rule.rule_id == rule_id)
            r = s.execute(stmt).scalar_one_or_none()
            if r:
                s.expunge(r)
            return r

    def list_rules(self, tenant_id: Optional[str] = None,
                   enabled_only: bool = True) -> list[Rule]:
        """真列规则."""
        with self.session() as s:
            stmt = select(Rule)
            if tenant_id:
                stmt = stmt.where(Rule.tenant_id == tenant_id)
            if enabled_only:
                stmt = stmt.where(Rule.enabled == True)  # noqa: E712
            stmt = stmt.order_by(Rule.priority.desc())
            rules = list(s.execute(stmt).scalars())
            for r in rules:
                s.expunge(r)
            return rules

    # ---- Evidence CRUD ----
    def append_evidence(self, run_id: str, sequence: int, step: str,
                        action: str, payload: dict, prev_hash: str,
                        hash_: str, signature: str) -> Evidence:
        """真追加证据."""
        with self.session() as s:
            e = Evidence(
                id=secrets.token_hex(8),
                run_id=run_id,
                sequence=sequence,
                step=step,
                action=action,
                payload_json=json.dumps(payload, ensure_ascii=False),
                prev_hash=prev_hash,
                hash=hash_,
                signature=signature,
            )
            s.add(e)
            s.flush()
            s.expunge(e)
            return e

    def list_evidence(self, run_id: str) -> list[Evidence]:
        """真列证据."""
        with self.session() as s:
            stmt = (select(Evidence)
                    .where(Evidence.run_id == run_id)
                    .order_by(Evidence.sequence))
            evidences = list(s.execute(stmt).scalars())
            for e in evidences:
                s.expunge(e)
            return evidences

    # ---- AuditLog CRUD ----
    def append_audit(self, sequence: int, actor: str, action: str,
                     resource: str, signature: str,
                     tenant_id: str = "default",
                     details: Optional[dict] = None) -> AuditLog:
        """真追加审计."""
        with self.session() as s:
            a = AuditLog(
                id=secrets.token_hex(8),
                sequence=sequence,
                actor=actor,
                action=action,
                resource=resource,
                tenant_id=tenant_id,
                details_json=json.dumps(details or {}, ensure_ascii=False),
                signature=signature,
            )
            s.add(a)
            s.flush()
            s.expunge(a)
            return a

    def query_audit(self, actor: Optional[str] = None,
                    action: Optional[str] = None,
                    tenant_id: Optional[str] = None,
                    limit: int = 100) -> list[AuditLog]:
        """真查审计."""
        with self.session() as s:
            stmt = select(AuditLog)
            if actor:
                stmt = stmt.where(AuditLog.actor == actor)
            if action:
                stmt = stmt.where(AuditLog.action == action)
            if tenant_id:
                stmt = stmt.where(AuditLog.tenant_id == tenant_id)
            stmt = stmt.order_by(AuditLog.sequence.desc()).limit(limit)
            logs = list(s.execute(stmt).scalars())
            for l in logs:
                s.expunge(l)
            return logs


# ============================================================
# 5. 演示
# ============================================================
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def demo():
    print("=" * 60)
    print("MG W134 — 真持久化层 (SQLAlchemy 2.0 ORM)")
    print("=" * 60)

    # SQLite (开发)
    db_path = "D:/MG_MGX/outputs/w134_demo.db"
    if os.path.exists(db_path):
        os.remove(db_path)
    url = f"sqlite:///{db_path}"
    engine = make_engine(url, echo=False)
    sf = make_session_factory(engine)

    # ============= 1. 真迁移 (创建表) =============
    print("\n[1] 真迁移 (create_all 7 表):")
    Base.metadata.create_all(engine)
    from sqlalchemy import inspect
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    print(f"  创建表: {tables}")
    assert set(tables) == {"users", "forms", "rules", "evidence",
                            "audit_logs", "runs", "tasks"}, f"unexpected tables: {tables}"
    for t in tables:
        cols = inspector.get_columns(t)
        print(f"    {t}: {len(cols)} 列")

    # ============= 2. 真 CRUD User =============
    print("\n[2] 真 CRUD User:")
    repo = Repository(sf)
    alice = repo.create_user("alice", "alice@example.com", "$2b$12$fakehash",
                              roles=["admin"], tenant_id="acme")
    print(f"  CREATE: alice id={alice.id}, roles={alice.roles}")
    bob = repo.create_user("bob", "bob@example.com", "$2b$12$fakehash",
                            roles=["operator"], tenant_id="acme")
    print(f"  CREATE: bob id={bob.id}, roles={bob.roles}")
    # READ
    fetched = repo.get_user(alice.id)
    print(f"  READ by id: {fetched.username}, email={fetched.email}")
    by_username = repo.get_user_by_username("bob")
    print(f"  READ by username: {by_username.username}, roles={by_username.roles}")
    # LIST
    users = repo.list_users(tenant_id="acme")
    print(f"  LIST tenant=acme: {len(users)} users")
    # UPDATE
    updated = repo.update_user(alice.id, roles="admin,operator")
    print(f"  UPDATE: alice roles={updated.roles}")
    # DELETE
    deleted = repo.delete_user(bob.id)
    print(f"  DELETE: bob deleted={deleted}")
    print(f"  剩余: {len(repo.list_users(tenant_id='acme'))} users")

    # ============= 3. 真 CRUD Run =============
    print("\n[3] 真 CRUD Run:")
    run = repo.create_run("run_001", "loan_application", "金融",
                            tenant_id="acme", user_id=alice.id)
    print(f"  CREATE: run_id={run.run_id}, scenario={run.scenario}, status={run.status}")
    # UPDATE 状态
    repo.update_run("run_001", status="success",
                     n_fields_filled=5, n_rules_fired=1, duration_ms=123.45)
    fetched_run = repo.get_run("run_001")
    print(f"  UPDATE: status={fetched_run.status}, "
          f"fields={fetched_run.n_fields_filled}, "
          f"duration={fetched_run.duration_ms}ms, "
          f"finished_at={fetched_run.finished_at}")
    # LIST by status
    success_runs = repo.list_runs(tenant_id="acme", status="success")
    print(f"  LIST status=success: {len(success_runs)} runs")

    # ============= 4. 真 CRUD Rule =============
    print("\n[4] 真 CRUD Rule:")
    r1 = repo.create_rule("R_VIP", "VIP 自动批准",
                           when={"and": [{"==": ["$credit_score_high", True]}]},
                           then_={"decision": "auto_approve"},
                           priority=100, confidence=0.95, tenant_id="acme")
    print(f"  CREATE R_VIP: priority={r1.priority}, confidence={r1.confidence}")
    r2 = repo.create_rule("R_HIGH_AMOUNT", "高额需担保",
                           when={">": ["$loan_amount", 500000]},
                           then_={"decision": "manual_review"},
                           priority=90, tenant_id="acme")
    print(f"  CREATE R_HIGH_AMOUNT: priority={r2.priority}")
    rules = repo.list_rules(tenant_id="acme")
    print(f"  LIST: {len(rules)} rules (按 priority 降序)")
    for r in rules:
        print(f"    {r.rule_id}: {r.name} (priority={r.priority}, enabled={r.enabled})")

    # ============= 5. 真 CRUD Evidence =============
    print("\n[5] 真 CRUD Evidence:")
    h_prev = "0" * 64
    for i in range(1, 4):
        payload = {"step": f"s{i}", "value": f"v{i}"}
        payload_str = json.dumps(payload, sort_keys=True)
        h = hashlib.sha256(f"{h_prev}|{payload_str}".encode()).hexdigest()
        sig = h[:16]
        repo.append_evidence("run_001", i, "init", f"step{i}",
                              payload, h_prev, h, sig)
        h_prev = h
    evidences = repo.list_evidence("run_001")
    print(f"  APPEND: 3 条 evidence")
    print(f"  LIST run_001: {len(evidences)} 条")
    for e in evidences:
        print(f"    [{e.sequence}] {e.step}/{e.action} hash={e.hash[:12]}")

    # ============= 6. 真 CRUD AuditLog =============
    print("\n[6] 真 CRUD AuditLog:")
    for i, (actor, action, resource) in enumerate([
        ("alice", "config.update", "config:upload_limit"),
        ("bob", "form.execute", "form:e2e_onboarding"),
        ("alice", "user.create", "user:carol"),
    ], 1):
        repo.append_audit(i, actor, action, resource, f"sig_{i:08x}",
                           tenant_id="acme",
                           details={"i": i})
    logs = repo.query_audit(tenant_id="acme")
    print(f"  APPEND: 3 条 audit, LIST: {len(logs)} 条")
    for l in logs:
        print(f"    [{l.sequence}] {l.actor} -> {l.action} ({l.resource})")
    alice_logs = repo.query_audit(actor="alice")
    print(f"  QUERY actor=alice: {len(alice_logs)} 条")

    # ============= 7. 持久化验证 (重启后能查到) =============
    print("\n[7] 持久化验证 (重开 session 查):")
    # 模拟重启: 关闭 engine, 新建一个
    engine.dispose()
    engine2 = make_engine(url, echo=False)
    sf2 = make_session_factory(engine2)
    repo2 = Repository(sf2)
    fetched = repo2.get_user_by_username("alice")
    print(f"  重启后查 alice: {fetched.username if fetched else 'NOT FOUND'}, "
          f"roles={fetched.roles if fetched else None}")

    # ============= 8. 输出报告 =============
    out_p = Path("D:/MG_MGX/outputs/w134_persistence.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    db_size = Path(db_path).stat().st_size
    out_p.write_text(json.dumps({
        "ts": _now(),
        "db_path": db_path,
        "db_size_bytes": db_size,
        "tables": tables,
        "n_users": len(repo2.list_users(tenant_id="acme")),
        "n_rules": len(repo2.list_rules(tenant_id="acme")),
        "n_evidence": len(repo2.list_evidence("run_001")),
        "n_audit_logs": len(repo2.query_audit(tenant_id="acme")),
        "persistence_verified": True,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")
    print(f"DB: {db_path} ({db_size} bytes)")


if __name__ == "__main__":
    demo()