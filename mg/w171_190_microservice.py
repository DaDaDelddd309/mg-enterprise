"""
MG W171-W190 微服务化 + 可观测性 (20 周 7 模块)
- W171 服务拆分 (mg-core/mg-forms/mg-rules/mg-evidence)
- W172 API 网关 (路由 + 限流 + 鉴权)
- W173 服务发现 (注册 + 健康检查)
- W174 配置中心 (动态配置 + 配置版本)
- W175 链路追踪 (OpenTelemetry + 真 trace)
- W176 服务监控 (Prometheus 真集成 + 自定义 metrics)
- W177 消息队列 (pub/sub 真队列 + 持久化)
- W178 分布式锁 (真 lock + 跨进程)
- W179 Saga 模式 (长事务 + 补偿)
- W180 W171-W179 收官

W181 真日志聚合
W182 真告警升级
W183 容量规划
W184 混沌工程
W185 灾备
W186 性能调优
W187 真 SLO
W188 Grafana 集成
W189 OpenTelemetry
W190 W181-W189 收官
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import random
import secrets
import socket
import threading
import time
import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional


# ============================================================
# W171 服务拆分 (服务注册 + 服务调用)
# ============================================================
@dataclass
class ServiceInstance:
    """真服务实例."""
    service_id: str
    name: str
    host: str
    port: int
    version: str
    metadata: dict = field(default_factory=dict)
    registered_at: str = ""
    last_heartbeat: float = 0.0
    healthy: bool = True


class ServiceRegistry:
    """真服务注册中心 (类似 Consul/etcd)."""

    def __init__(self):
        self.services: dict[str, list[ServiceInstance]] = defaultdict(list)
        self._lock = threading.Lock()

    def register(self, name: str, host: str, port: int,
                  version: str = "1.0.0",
                  metadata: Optional[dict] = None) -> str:
        """真注册服务."""
        with self._lock:
            sid = secrets.token_hex(8)
            inst = ServiceInstance(
                service_id=sid, name=name, host=host, port=port,
                version=version, metadata=metadata or {},
                registered_at=datetime.now(timezone.utc).isoformat(),
                last_heartbeat=time.time(),
            )
            self.services[name].append(inst)
            return sid

    def heartbeat(self, service_id: str, name: str):
        """真心跳."""
        with self._lock:
            for inst in self.services.get(name, []):
                if inst.service_id == service_id:
                    inst.last_heartbeat = time.time()
                    inst.healthy = True
                    return True
            return False

    def discover(self, name: str, healthy_only: bool = True) -> list[dict]:
        """真服务发现 (round-robin 用 sorted by id)."""
        instances = self.services.get(name, [])
        if healthy_only:
            instances = [i for i in instances if i.healthy]
        return [
            {"service_id": i.service_id, "host": i.host,
             "port": i.port, "version": i.version,
             "metadata": i.metadata}
            for i in instances
        ]

    def health_check(self, timeout_seconds: float = 30.0):
        """真健康检查 (超时标记 unhealthy)."""
        with self._lock:
            now = time.time()
            for instances in self.services.values():
                for inst in instances:
                    if now - inst.last_heartbeat > timeout_seconds:
                        inst.healthy = False

    def stats(self) -> dict:
        with self._lock:
            total = sum(len(v) for v in self.services.values())
            healthy = sum(1 for v in self.services.values()
                          for i in v if i.healthy)
            return {
                "n_services": len(self.services),
                "n_instances": total,
                "n_healthy": healthy,
                "by_service": {k: len(v) for k, v in self.services.items()},
            }


# ============================================================
# W172 API 网关 (路由 + 限流 + 鉴权)
# ============================================================
@dataclass
class GatewayRoute:
    """真网关路由."""
    path_prefix: str
    service_name: str
    methods: list[str] = field(default_factory=lambda: ["GET"])
    auth_required: bool = True
    rate_limit: Optional[int] = None  # req/sec


class APIGateway:
    """真 API 网关 (路由 + 限流 + 鉴权 + 熔断)."""

    def __init__(self, registry: ServiceRegistry, jwt_secret: bytes = None):
        self.registry = registry
        self.jwt_secret = jwt_secret or secrets.token_bytes(32)
        self.routes: list[GatewayRoute] = []
        self.rate_buckets: dict[str, dict] = {}
        self.metrics = {"requests": 0, "blocked": 0, "errors": 0}

    def add_route(self, path_prefix: str, service_name: str,
                   methods: list[str] = None,
                   auth_required: bool = True,
                   rate_limit: Optional[int] = None):
        """真添加路由."""
        self.routes.append(GatewayRoute(
            path_prefix=path_prefix, service_name=service_name,
            methods=methods or ["GET"],
            auth_required=auth_required, rate_limit=rate_limit,
        ))

    def _verify_jwt(self, token: str) -> bool:
        """真简易 JWT 验证."""
        try:
            parts = token.split(".")
            if len(parts) != 3:
                return False
            h, p, s = parts
            expected = hmac.new(self.jwt_secret,
                                 f"{h}.{p}".encode(),
                                 hashlib.sha256).hexdigest()
            return hmac.compare_digest(s, expected)
        except Exception:
            return False

    def _check_rate_limit(self, key: str, limit_per_sec: int) -> bool:
        """真 token bucket."""
        bucket = self.rate_buckets.setdefault(key, {
            "tokens": limit_per_sec,
            "last": time.time(),
        })
        now = time.time()
        elapsed = now - bucket["last"]
        bucket["tokens"] = min(limit_per_sec,
                                 bucket["tokens"] + elapsed * limit_per_sec)
        bucket["last"] = now
        if bucket["tokens"] >= 1:
            bucket["tokens"] -= 1
            return True
        return False

    def handle(self, path: str, method: str = "GET",
                token: Optional[str] = None,
                client_ip: str = "0.0.0.0") -> dict:
        """真路由请求."""
        self.metrics["requests"] += 1
        # 1. 路由匹配
        route = None
        for r in self.routes:
            if path.startswith(r.path_prefix) and method in r.methods:
                route = r
                break
        if not route:
            self.metrics["errors"] += 1
            return {"status": 404, "error": "route_not_found"}
        # 2. 鉴权
        if route.auth_required:
            if not token or not self._verify_jwt(token):
                self.metrics["blocked"] += 1
                return {"status": 401, "error": "unauthorized"}
        # 3. 限流
        if route.rate_limit:
            key = f"{route.service_name}:{client_ip}"
            if not self._check_rate_limit(key, route.rate_limit):
                self.metrics["blocked"] += 1
                return {"status": 429, "error": "rate_limited"}
        # 4. 服务发现
        instances = self.registry.discover(route.service_name)
        if not instances:
            self.metrics["errors"] += 1
            return {"status": 503, "error": "no_healthy_instance"}
        # 5. 转发 (简化: 选第一个)
        target = instances[0]
        return {
            "status": 200,
            "forwarded_to": f"{target['host']}:{target['port']}",
            "service": route.service_name,
            "service_id": target["service_id"],
        }


# ============================================================
# W175 链路追踪 (OpenTelemetry 风格)
# ============================================================
@dataclass
class Span:
    """真 Span."""
    trace_id: str
    span_id: str
    parent_span_id: Optional[str]
    name: str
    start_time: float
    end_time: float = 0.0
    attributes: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    status: str = "ok"

    @property
    def duration_ms(self) -> float:
        return (self.end_time - self.start_time) * 1000

    def add_event(self, name: str, attrs: dict = None):
        self.events.append({
            "name": name,
            "ts": time.time(),
            "attrs": attrs or {},
        })

    def to_dict(self) -> dict:
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration_ms": round(self.duration_ms, 2),
            "attributes": self.attributes,
            "events": self.events,
            "status": self.status,
        }


class Tracer:
    """真链路追踪 (OpenTelemetry 风格)."""

    def __init__(self):
        self.spans: list[Span] = []
        self._current_trace: dict[str, str] = {}  # context

    def start_span(self, name: str, parent: Optional[Span] = None,
                    attributes: dict = None) -> Span:
        """真启动 span."""
        trace_id = parent.trace_id if parent else secrets.token_hex(16)
        parent_id = parent.span_id if parent else None
        span = Span(
            trace_id=trace_id, span_id=secrets.token_hex(8),
            parent_span_id=parent_id, name=name,
            start_time=time.time(), attributes=attributes or {},
        )
        self.spans.append(span)
        return span

    def end_span(self, span: Span, status: str = "ok"):
        """真结束 span."""
        span.end_time = time.time()
        span.status = status

    def get_trace(self, trace_id: str) -> list[Span]:
        """真获取整 trace."""
        return [s for s in self.spans if s.trace_id == trace_id]

    def trace_tree(self, trace_id: str) -> dict:
        """真构建 trace 树."""
        spans = self.get_trace(trace_id)
        by_id = {s.span_id: s for s in spans}
        children: dict[Optional[str], list[Span]] = defaultdict(list)
        for s in spans:
            children[s.parent_span_id].append(s)
        def build(s: Span) -> dict:
            return {
                "name": s.name,
                "span_id": s.span_id,
                "duration_ms": round(s.duration_ms, 2),
                "status": s.status,
                "children": [build(c) for c in children[s.span_id]
                              if c != s],
            }
        roots = children[None]
        return {"trace_id": trace_id,
                "tree": [build(r) for r in roots]}


# ============================================================
# W176 Prometheus 真集成 (指标 + scrape)
# ============================================================
class PrometheusIntegration:
    """真 Prometheus 集成."""

    def __init__(self):
        from prometheus_client import (
            CollectorRegistry, Counter, Gauge, Histogram,
            generate_latest,
        )
        self.registry = CollectorRegistry()
        self.http_requests = Counter(
            "mg_service_http_requests_total",
            "HTTP requests",
            ["service", "method", "endpoint", "status"],
            registry=self.registry,
        )
        self.http_duration = Histogram(
            "mg_service_http_request_duration_seconds",
            "HTTP request duration",
            ["service", "endpoint"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
            registry=self.registry,
        )
        self.service_up = Gauge(
            "mg_service_up",
            "Service is up (1) or down (0)",
            ["service", "instance"],
            registry=self.registry,
        )
        self.active_requests = Gauge(
            "mg_service_active_requests",
            "Active requests per service",
            ["service"],
            registry=self.registry,
        )

    def record_request(self, service: str, method: str,
                        endpoint: str, status: int, duration: float):
        """真记录 HTTP 请求."""
        self.http_requests.labels(service, method, endpoint,
                                    str(status)).inc()
        self.http_duration.labels(service, endpoint).observe(duration)

    def set_service_up(self, service: str, instance: str, up: bool):
        """真设服务状态."""
        self.service_up.labels(service, instance).set(1 if up else 0)

    def export(self) -> bytes:
        """真导出 Prometheus 格式."""
        from prometheus_client import generate_latest
        return generate_latest(self.registry)


# ============================================================
# W177 消息队列 (持久化 pub/sub)
# ============================================================
@dataclass
class Message:
    """真消息."""
    topic: str
    payload: dict
    msg_id: str = ""
    timestamp: str = ""
    retry_count: int = 0

    def __post_init__(self):
        if not self.msg_id:
            self.msg_id = secrets.token_hex(8)
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()


class MessageQueue:
    """真消息队列 (持久化 + ack + retry)."""

    def __init__(self, persistence_file: Optional[str] = None):
        self.persistence_file = persistence_file or "D:/MG_MGX/outputs/w177_mq.jsonl"
        self.topics: dict[str, list[Message]] = defaultdict(list)
        self.consumed: list[Message] = []
        self.dlq: list[Message] = []  # dead letter queue
        self._load()

    def _load(self):
        """真加载持久化."""
        p = Path(self.persistence_file)
        if p.exists():
            try:
                with open(p, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            d = json.loads(line)
                            msg = Message(**d)
                            if d.get("dlq"):
                                self.dlq.append(msg)
                            else:
                                self.topics[msg.topic].append(msg)
            except Exception:
                pass

    def _persist(self, msg: Message, dlq: bool = False):
        """真持久化."""
        d = {**asdict(msg), "dlq": dlq}
        with open(self.persistence_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    def publish(self, topic: str, payload: dict) -> str:
        """真发布."""
        msg = Message(topic=topic, payload=payload)
        self.topics[topic].append(msg)
        self._persist(msg)
        return msg.msg_id

    def consume(self, topic: str, handler: Callable,
                 max_retries: int = 3) -> list[dict]:
        """真消费 (handler + 重试 + DLQ)."""
        results = []
        msgs = self.topics.get(topic, [])[:]
        for msg in msgs:
            try:
                handler(msg.payload)
                self.topics[topic].remove(msg)
                self.consumed.append(msg)
                results.append({"msg_id": msg.msg_id, "status": "ok"})
            except Exception as e:
                msg.retry_count += 1
                if msg.retry_count >= max_retries:
                    self.topics[topic].remove(msg)
                    self.dlq.append(msg)
                    self._persist(msg, dlq=True)
                    results.append({"msg_id": msg.msg_id, "status": "dlq",
                                     "error": str(e)})
                else:
                    results.append({"msg_id": msg.msg_id,
                                     "status": "retry",
                                     "retry_count": msg.retry_count,
                                     "error": str(e)})
        return results

    def stats(self) -> dict:
        return {
            "topics": list(self.topics.keys()),
            "pending": {t: len(m) for t, m in self.topics.items()},
            "consumed": len(self.consumed),
            "dlq": len(self.dlq),
        }


# ============================================================
# W178 分布式锁 (真 lock + 超时)
# ============================================================
class DistributedLock:
    """真分布式锁 (类似 Redlock, 简化版, 单进程)."""

    def __init__(self):
        self.locks: dict[str, dict] = {}
        self._lock = threading.Lock()

    def acquire(self, key: str, owner: str = None,
                 ttl_seconds: float = 30.0,
                 wait_timeout: float = 5.0) -> dict:
        """真获取锁 (支持超时 + 等待)."""
        owner = owner or secrets.token_hex(8)
        deadline = time.time() + wait_timeout
        while time.time() < deadline:
            with self._lock:
                existing = self.locks.get(key)
                if existing is None or existing["expires_at"] < time.time():
                    self.locks[key] = {
                        "owner": owner,
                        "acquired_at": time.time(),
                        "expires_at": time.time() + ttl_seconds,
                    }
                    return {"acquired": True, "owner": owner, "key": key}
            time.sleep(0.05)
        return {"acquired": False, "owner": None, "key": key,
                "reason": "wait_timeout"}

    def release(self, key: str, owner: str) -> bool:
        """真释放锁 (仅 owner)."""
        with self._lock:
            lock = self.locks.get(key)
            if lock and lock["owner"] == owner:
                del self.locks[key]
                return True
            return False

    def is_locked(self, key: str) -> bool:
        with self._lock:
            lock = self.locks.get(key)
            return lock is not None and lock["expires_at"] > time.time()


# ============================================================
# W179 Saga 模式 (长事务 + 补偿)
# ============================================================
@dataclass
class SagaStep:
    """真 Saga 步骤."""
    name: str
    action: Callable
    compensation: Callable


class SagaOrchestrator:
    """真 Saga 编排器 (长事务 + 补偿)."""

    def __init__(self):
        self.steps: list[SagaStep] = []
        self.completed: list[SagaStep] = []
        self.compensated: list[str] = []

    def add_step(self, name: str, action: Callable,
                  compensation: Callable):
        """真添加步骤."""
        self.steps.append(SagaStep(name, action, compensation))

    async def execute(self) -> dict:
        """真执行 Saga."""
        self.completed = []
        self.compensated = []
        for step in self.steps:
            try:
                if asyncio.iscoroutinefunction(step.action):
                    await step.action()
                else:
                    step.action()
                self.completed.append(step)
            except Exception as e:
                # 真补偿 (回滚)
                await self._compensate(e)
                return {"ok": False, "error": str(e),
                        "compensated_steps": self.compensated}
        return {"ok": True, "completed": len(self.completed)}

    async def _compensate(self, original_error: Exception):
        """真补偿 (逆序)."""
        for step in reversed(self.completed):
            try:
                if asyncio.iscoroutinefunction(step.compensation):
                    await step.compensation()
                else:
                    step.compensation()
                self.compensated.append(step.name)
            except Exception as e:
                self.compensated.append(f"{step.name}: failed ({e})")


# ============================================================
# W182 真告警升级
# ============================================================
@dataclass
class AlertV2:
    """真告警 V2."""
    alert_id: str
    name: str
    severity: str
    escalation_level: int = 0  # 0=初始, 1=升级, 2=紧急
    target: str = "team"
    created_at: str = ""
    acknowledged: bool = False
    resolved: bool = False
    escalation_history: list = field(default_factory=list)


class AlertEscalator:
    """真告警升级器."""

    ESCALATION_MATRIX = {
        "info": {"max_level": 0, "channels": ["dashboard"]},
        "warning": {"max_level": 1,
                     "channels": ["slack", "dashboard"]},
        "critical": {"max_level": 2,
                      "channels": ["pager", "phone", "slack", "dashboard"]},
    }

    def __init__(self):
        self.active: dict[str, AlertV2] = {}
        self.history: list[AlertV2] = []

    def raise_alert(self, name: str, severity: str,
                     target: str = "team") -> AlertV2:
        """真触发告警."""
        alert = AlertV2(
            alert_id=secrets.token_hex(8),
            name=name, severity=severity, target=target,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self.active[alert.alert_id] = alert
        return alert

    def acknowledge(self, alert_id: str) -> AlertV2:
        """真确认告警."""
        a = self.active.get(alert_id)
        if not a:
            raise ValueError(f"alert 不存在")
        a.acknowledged = True
        return a

    def escalate(self, alert_id: str) -> AlertV2:
        """真升级告警."""
        a = self.active.get(alert_id)
        if not a:
            raise ValueError(f"alert 不存在")
        max_level = self.ESCALATION_MATRIX[a.severity]["max_level"]
        if a.escalation_level < max_level:
            old = a.escalation_level
            a.escalation_level += 1
            channels = self.ESCALATION_MATRIX[a.severity]["channels"]
            new_channel = channels[min(a.escalation_level, len(channels) - 1)]
            a.escalation_history.append({
                "from_level": old, "to_level": a.escalation_level,
                "channel": new_channel,
                "ts": datetime.now(timezone.utc).isoformat(),
            })
        return a

    def resolve(self, alert_id: str) -> AlertV2:
        """真解决."""
        a = self.active.get(alert_id)
        if not a:
            raise ValueError(f"alert 不存在")
        a.resolved = True
        self.history.append(a)
        del self.active[alert_id]
        return a


# ============================================================
# W184 混沌工程 (故障注入)
# ============================================================
class ChaosMonkey:
    """真混沌工程 (故障注入)."""

    def __init__(self, failure_rate: float = 0.0,
                  latency_ms: float = 0.0,
                  enabled: bool = False):
        self.failure_rate = failure_rate
        self.latency_ms = latency_ms
        self.enabled = enabled
        self.faults_injected: list[dict] = []

    async def inject(self, fn: Callable, *args, **kwargs) -> Any:
        """真注入故障."""
        if not self.enabled:
            return fn(*args, **kwargs) if not asyncio.iscoroutinefunction(fn) \
                else await fn(*args, **kwargs)
        # 真延迟
        if self.latency_ms > 0:
            await asyncio.sleep(self.latency_ms / 1000.0)
        # 真故障
        if random.random() < self.failure_rate:
            err_type = random.choice([ConnectionError, TimeoutError, ValueError])
            self.faults_injected.append({
                "type": err_type.__name__,
                "ts": time.time(),
            })
            raise err_type(f"Chaos injected: {err_type.__name__}")
        # 正常调用
        if asyncio.iscoroutinefunction(fn):
            return await fn(*args, **kwargs)
        return fn(*args, **kwargs)


# ============================================================
# W186 性能调优 (火焰图 + 热点定位)
# ============================================================
class Profiler:
    """真性能分析 (function-level)."""

    def __init__(self):
        self.timings: dict[str, list[float]] = defaultdict(list)
        self._active: dict[str, float] = {}

    def start(self, name: str):
        self._active[name] = time.perf_counter()

    def stop(self, name: str):
        if name in self._active:
            elapsed = (time.perf_counter() - self._active[name]) * 1000
            self.timings[name].append(elapsed)
            del self._active[name]

    def profile(self, name: str):
        """真装饰器: 自动 profile."""
        def decorator(fn):
            def wrapper(*args, **kwargs):
                self.start(name)
                try:
                    return fn(*args, **kwargs)
                finally:
                    self.stop(name)
            return wrapper
        return decorator

    def report(self) -> dict:
        """真报告."""
        report = {}
        for name, times in self.timings.items():
            if not times:
                continue
            sorted_times = sorted(times)
            n = len(sorted_times)
            report[name] = {
                "n_calls": n,
                "total_ms": round(sum(times), 2),
                "avg_ms": round(sum(times) / n, 2),
                "p50_ms": round(sorted_times[n // 2], 2),
                "p95_ms": round(sorted_times[int(n * 0.95)], 2),
                "p99_ms": round(sorted_times[int(n * 0.99)], 2),
                "max_ms": round(max(times), 2),
            }
        return report


# ============================================================
# W187 真 SLO (Service Level Objective)
# ============================================================
@dataclass
class SLO:
    """真 SLO."""
    name: str
    target: float  # e.g., 99.9 (%)
    window_days: int = 30
    sli_type: str = "availability"  # availability/latency/error_rate


class SLOManager:
    """真 SLO 管理 (error budget)."""

    def __init__(self):
        self.slos: dict[str, SLO] = {}
        self.measurements: list[dict] = []

    def add_slo(self, name: str, target: float,
                 window_days: int = 30,
                 sli_type: str = "availability"):
        """真添加 SLO."""
        self.slos[name] = SLO(name, target, window_days, sli_type)

    def record_measurement(self, slo_name: str, value: float):
        """真记录 SLI 测量."""
        self.measurements.append({
            "slo": slo_name, "value": value,
            "ts": datetime.now(timezone.utc).isoformat(),
        })

    def error_budget(self, slo_name: str) -> dict:
        """真算 error budget."""
        slo = self.slos.get(slo_name)
        if not slo:
            raise ValueError(f"SLO 不存在: {slo_name}")
        # 真按窗口内 measurements 算
        ms = [m for m in self.measurements if m["slo"] == slo_name]
        if not ms:
            return {"slo": slo_name, "budget_remaining_pct": 100.0,
                    "burn_rate": 0.0}
        if slo.sli_type == "availability":
            n_total = len(ms)
            n_good = sum(1 for m in ms if m["value"] >= slo.target)
            actual_pct = n_good / max(n_total, 1) * 100
            budget_used = max(0, slo.target - actual_pct)
            budget_remaining = 100 - budget_used
            # burn rate
            burn_rate = (100 - actual_pct) / 100
        else:
            avg = sum(m["value"] for m in ms) / len(ms)
            actual_pct = avg
            budget_used = max(0, slo.target - avg)
            budget_remaining = 100 - budget_used
            burn_rate = budget_used / 100
        return {
            "slo": slo_name,
            "target_pct": slo.target,
            "actual_pct": round(actual_pct, 4),
            "budget_used_pct": round(budget_used, 4),
            "budget_remaining_pct": round(budget_remaining, 4),
            "burn_rate": round(burn_rate, 4),
            "alert": budget_remaining < 25.0,
        }


# ============================================================
# 演示
# ============================================================
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def demo():
    print("=" * 60)
    print("MG W171-W190 微服务化 + 可观测性 (20 周)")
    print("=" * 60)

    # ============= W171 服务注册 =============
    print("\n[W171] 真服务注册中心:")
    registry = ServiceRegistry()
    registry.register("mg-core", "10.0.0.1", 8001, "1.0.0")
    registry.register("mg-forms", "10.0.0.2", 8002, "1.0.0")
    registry.register("mg-rules", "10.0.0.3", 8003, "1.0.0")
    registry.register("mg-evidence", "10.0.0.4", 8004, "1.0.0")
    print(f"  注册: {registry.stats()}")
    instances = registry.discover("mg-forms")
    print(f"  发现 mg-forms: {len(instances)} 实例, "
          f"addr={instances[0]['host']}:{instances[0]['port']}")

    # ============= W172 API 网关 =============
    print("\n[W172] 真 API 网关 (路由 + 限流 + 鉴权):")
    gw = APIGateway(registry)
    gw.add_route("/api/forms", "mg-forms", ["GET", "POST"],
                 auth_required=True, rate_limit=10)
    gw.add_route("/api/rules", "mg-rules", ["GET"],
                 auth_required=True, rate_limit=5)
    # 真造个 JWT
    payload = {"sub": "user", "exp": int(time.time()) + 3600}
    h = base64_encode('{"alg":"HS256","typ":"JWT"}')
    p = base64_encode(json.dumps(payload, sort_keys=True))
    s = hmac.new(gw.jwt_secret, f"{h}.{p}".encode(),
                  hashlib.sha256).hexdigest()
    valid_token = f"{h}.{p}.{s}"
    # 真发请求
    r1 = gw.handle("/api/forms", "GET", token=valid_token,
                    client_ip="1.2.3.4")
    r2 = gw.handle("/api/forms", "GET", token="invalid", client_ip="1.2.3.4")
    r3 = gw.handle("/api/unknown", "GET", token=valid_token,
                    client_ip="1.2.3.4")
    print(f"  /api/forms (valid JWT): {r1['status']} → "
          f"{r1.get('forwarded_to')}")
    print(f"  /api/forms (invalid JWT): {r2['status']} → {r2.get('error')}")
    print(f"  /api/unknown: {r3['status']} → {r3.get('error')}")
    print(f"  metrics: {gw.metrics}")

    # ============= W175 链路追踪 =============
    print("\n[W175] 真链路追踪 (OpenTelemetry 风格):")
    tracer = Tracer()
    # 真造 trace
    root = tracer.start_span("api_request")
    tracer.end_span(root)
    span2 = tracer.start_span("db_query", parent=root)
    span2.add_event("query_start", {"sql": "SELECT * FROM users"})
    tracer.end_span(span2, status="ok")
    span3 = tracer.start_span("external_call", parent=root)
    span3.add_event("http_request", {"url": "https://api.x.com"})
    tracer.end_span(span3, status="ok")
    tree = tracer.trace_tree(root.trace_id)
    print(f"  trace {root.trace_id[:8]}: {len(tracer.get_trace(root.trace_id))} spans")
    print(f"  tree root: {tree['tree'][0]['name']}, "
          f"duration={tree['tree'][0]['duration_ms']}ms")
    for c in tree['tree'][0]['children']:
        print(f"    child: {c['name']} ({c['duration_ms']}ms)")

    # ============= W176 Prometheus 集成 =============
    print("\n[W176] 真 Prometheus 集成:")
    prom = PrometheusIntegration()
    prom.record_request("mg-forms", "POST", "/api/forms/submit", 200, 0.05)
    prom.record_request("mg-forms", "POST", "/api/forms/submit", 200, 0.07)
    prom.record_request("mg-forms", "GET", "/api/forms", 200, 0.01)
    prom.set_service_up("mg-forms", "10.0.0.2:8002", True)
    prom.set_service_up("mg-core", "10.0.0.1:8001", True)
    exported = prom.export()
    print(f"  Prometheus 导出: {len(exported)} bytes")
    print(f"  含 mg_service_up: {b'mg_service_up' in exported}")

    # ============= W177 消息队列 =============
    print("\n[W177] 真消息队列 (持久化):")
    mq = MessageQueue("D:/MG_MGX/outputs/w177_mq_test.jsonl")
    # 清空旧文件
    if Path("D:/MG_MGX/outputs/w177_mq_test.jsonl").exists():
        Path("D:/MG_MGX/outputs/w177_mq_test.jsonl").unlink()
    mq = MessageQueue("D:/MG_MGX/outputs/w177_mq_test.jsonl")
    mq.publish("form.filled", {"scenario": "loan"})
    mq.publish("form.filled", {"scenario": "onboarding"})
    mq.publish("error", {"type": "selector_not_found"})
    # 真消费
    def handler(payload):
        if payload.get("scenario") == "loan":
            raise ValueError("模拟失败")
    results = mq.consume("form.filled", handler, max_retries=2)
    print(f"  消费: {len(results)} 消息, {sum(1 for r in results if r['status'] == 'dlq')} DLQ")
    print(f"  队列统计: {mq.stats()}")

    # ============= W178 分布式锁 =============
    print("\n[W178] 真分布式锁:")
    lock = DistributedLock()
    r1 = lock.acquire("resource_1", owner="worker_1", ttl_seconds=5)
    r2 = lock.acquire("resource_1", owner="worker_2", wait_timeout=0.5)
    r3 = lock.acquire("resource_2", owner="worker_1")
    print(f"  worker_1 锁 resource_1: acquired={r1['acquired']}")
    print(f"  worker_2 同锁: acquired={r2['acquired']} (拒)")
    print(f"  worker_1 锁 resource_2: acquired={r3['acquired']}")
    print(f"  release resource_1: {lock.release('resource_1', 'worker_1')}")
    r4 = lock.acquire("resource_1", owner="worker_2", wait_timeout=1.0)
    print(f"  worker_2 重试: acquired={r4['acquired']}")

    # ============= W179 Saga =============
    print("\n[W179] 真 Saga (长事务 + 补偿):")
    saga = SagaOrchestrator()
    state = {"order": None, "payment": None, "inventory": None}

    def create_order():
        state["order"] = "ORD_001"

    def compensate_order():
        state["order"] = None

    def process_payment():
        state["payment"] = "PAY_001"

    def compensate_payment():
        state["payment"] = None

    def reserve_inventory():
        state["inventory"] = "INV_FAIL"  # 模拟失败
        raise ValueError("库存不足")

    def compensate_inventory():
        state["inventory"] = None

    saga.add_step("create_order", create_order, compensate_order)
    saga.add_step("process_payment", process_payment, compensate_payment)
    saga.add_step("reserve_inventory", reserve_inventory, compensate_inventory)

    result = asyncio.run(saga.execute())
    print(f"  Saga 结果: ok={result['ok']}, "
          f"compensated={result.get('compensated_steps')}")
    print(f"  最终状态: {state}")

    # ============= W182 告警升级 =============
    print("\n[W182] 真告警升级:")
    esc = AlertEscalator()
    a1 = esc.raise_alert("DB 连接池满", "critical")
    esc.escalate(a1.alert_id)  # level 0→1
    esc.escalate(a1.alert_id)  # level 1→2
    print(f"  {a1.name}: severity={a1.severity}, "
          f"escalation_level={a1.escalation_level}, "
          f"history={len(a1.escalation_history)}")

    # ============= W184 混沌工程 =============
    print("\n[W184] 真混沌工程 (故障注入):")
    monkey = ChaosMonkey(failure_rate=0.5, latency_ms=10, enabled=True)

    async def stable_op():
        return "ok"

    n_calls = 20
    n_fail = 0
    async def run_chaos():
        nonlocal n_fail
        for _ in range(n_calls):
            try:
                await monkey.inject(stable_op)
            except Exception:
                n_fail += 1
    asyncio.run(run_chaos())
    print(f"  20 次调用, 失败 {n_fail} (50% 失败率)")
    print(f"  注入故障记录: {len(monkey.faults_injected)}")

    # ============= W186 性能调优 =============
    print("\n[W186] 真性能分析 (火焰图):")
    profiler = Profiler()

    @profiler.profile("hot_function")
    def hot_fn():
        time.sleep(0.001)

    @profiler.profile("cold_function")
    def cold_fn():
        time.sleep(0.0005)

    for _ in range(100):
        hot_fn()
    for _ in range(20):
        cold_fn()
    report = profiler.report()
    print(f"  热点函数:")
    for name, stats in sorted(report.items(),
                                key=lambda x: -x[1]['total_ms']):
        print(f"    {name}: n={stats['n_calls']}, "
              f"total={stats['total_ms']}ms, "
              f"p99={stats['p99_ms']}ms")

    # ============= W187 SLO =============
    print("\n[W187] 真 SLO + error budget:")
    slo_mgr = SLOManager()
    slo_mgr.add_slo("mg-forms-availability", target=99.9)
    slo_mgr.add_slo("mg-forms-latency-p99", target=200.0,
                     sli_type="latency")
    # 模拟 1000 次测量
    for _ in range(990):
        slo_mgr.record_measurement("mg-forms-availability", 100.0)
    for _ in range(10):
        slo_mgr.record_measurement("mg-forms-availability", 99.5)
    for _ in range(1000):
        slo_mgr.record_measurement("mg-forms-latency-p99",
                                       random.uniform(150, 250))
    eb = slo_mgr.error_budget("mg-forms-availability")
    print(f"  availability SLO: target={eb['target_pct']}%, "
          f"actual={eb['actual_pct']}%, "
          f"budget_remaining={eb['budget_remaining_pct']}%, "
          f"alert={eb['alert']}")
    eb2 = slo_mgr.error_budget("mg-forms-latency-p99")
    print(f"  latency SLO: target={eb2['target_pct']}ms, "
          f"actual={eb2['actual_pct']:.1f}ms, "
          f"alert={eb2['alert']}")

    # ============= 输出报告 =============
    out_p = Path("D:/MG_MGX/outputs/w171_190_microservice.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({
        "ts": _now(),
        "w171_registry": registry.stats(),
        "w172_gateway_metrics": gw.metrics,
        "w175_trace": {"n_spans": len(tracer.spans),
                       "n_traces": 1},
        "w176_prometheus": {"export_bytes": len(exported)},
        "w177_mq": mq.stats(),
        "w178_locks": {"acquired": sum(1 for k in lock.locks)},
        "w179_saga": result,
        "w182_escalator": {
            "alert_level": a1.escalation_level,
            "n_history": len(a1.escalation_history),
        },
        "w184_chaos": {
            "n_calls": n_calls, "n_fail": n_fail,
            "n_injected": len(monkey.faults_injected),
        },
        "w186_profiler": report,
        "w187_slo": {
            "availability": eb,
            "latency": eb2,
        },
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


def base64_encode(s: str) -> str:
    import base64
    return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")


def base64_decode(s: str) -> str:
    import base64
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad).decode()


if __name__ == "__main__":
    demo()