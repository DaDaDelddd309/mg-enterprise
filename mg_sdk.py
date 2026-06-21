"""MG Python SDK (W4 D1).

设计目标 (国际第一梯队):
    - 跟 OpenAI / Anthropic SDK 一致的设计模式
    - 同步 / 异步 双 API
    - 自动重试 + 连接池
    - 类型提示 (mypy 友好)
    - 流式响应 (SSE)
    - 错误类型化
    - 上下文管理器 (with)

用法:
    from mg_sdk import MGClient, AsyncMGClient
    client = MGClient(base_url="http://localhost:7890", token="...")
    result = client.operators.run("shell", command=["ls"])
    print(result.stdout)

    # Async
    async with AsyncMGClient(...) as client:
        result = await client.operators.run("shell", command=["ls"])

    # 流式
    with client.workflows.stream("deploy") as stream:
        for event in stream:
            print(event)
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, AsyncIterator, Iterator, Optional, Union

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]

try:
    import websockets
except ImportError:
    websockets = None  # type: ignore[assignment]


# ============================================================
# Errors
# ============================================================


class MGError(Exception):
    """SDK 基础错误."""
    def __init__(self, message: str, status_code: Optional[int] = None, response: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class MGAuthError(MGError):
    """认证错误 (401/403)."""


class MGRateLimitError(MGError):
    """限流 (429)."""


class MGNotFoundError(MGError):
    """未找到 (404)."""


class MGServerError(MGError):
    """服务器错误 (5xx)."""


class MGTimeoutError(MGError):
    """超时."""


# ============================================================
# Response types
# ============================================================


@dataclass
class OperatorResult:
    """Operator 执行结果."""
    success: bool
    data: Any = None
    error: Optional[str] = None
    duration_ms: float = 0.0
    operator: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "OperatorResult":
        return cls(
            success=d.get("success", False),
            data=d.get("data"),
            error=d.get("error"),
            duration_ms=d.get("duration_ms", 0.0),
            operator=d.get("operator", ""),
        )


@dataclass
class WorkflowResult:
    """Workflow 执行结果."""
    success: bool
    plan_id: str = ""
    data: Any = None
    error: Optional[str] = None
    duration_ms: float = 0.0
    steps: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ServerInfo:
    """服务器信息."""
    name: str
    version: str
    operators: list[str] = field(default_factory=list)
    protocol: str = ""
    stats: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ServerInfo":
        return cls(
            name=d.get("name", ""),
            version=d.get("version", ""),
            operators=d.get("operators", []),
            protocol=d.get("protocol", ""),
            stats=d.get("stats", {}),
        )


# ============================================================
# Sync client
# ============================================================


class _OperatorsAPI:
    """Operators 子 API."""

    def __init__(self, client: "MGClient") -> None:
        self._client = client

    def list(self) -> list[dict[str, Any]]:
        """列出所有 operator."""
        r = self._client._request("GET", "/v1/operators")
        return r.get("tools", [])

    def get(self, name: str) -> dict[str, Any]:
        """获取单个 operator."""
        for op in self.list():
            if op.get("name") == name:
                return op
        raise MGNotFoundError(f"Operator not found: {name}")

    def run(self, name: str, **kwargs: Any) -> OperatorResult:
        """执行 operator."""
        r = self._client._request("POST", f"/v1/operators/{name}/run", json=kwargs)
        return OperatorResult.from_dict(r)

    def schema(self, name: str) -> dict[str, Any]:
        """获取 operator schema (input/output)."""
        return self._client._request("GET", f"/v1/operators/{name}/schema")


class _WorkflowsAPI:
    """Workflows 子 API."""

    def __init__(self, client: "MGClient") -> None:
        self._client = client

    def list(self) -> list[dict[str, Any]]:
        return self._client._request("GET", "/v1/workflows").get("workflows", [])

    def run(self, name: str, **kwargs: Any) -> WorkflowResult:
        r = self._client._request("POST", f"/v1/workflows/{name}/run", json=kwargs)
        return WorkflowResult(
            success=r.get("success", False),
            plan_id=r.get("plan_id", ""),
            data=r.get("data"),
            error=r.get("error"),
            duration_ms=r.get("duration_ms", 0.0),
            steps=r.get("steps", []),
        )

    def create_plan(self, steps: list[dict[str, Any]], name: str = "", auto_approve: bool = False) -> dict[str, Any]:
        return self._client._request("POST", "/v1/workflows/plan", json={
            "name": name, "steps": steps, "auto_approve": auto_approve,
        })

    def decide_plan(self, plan_id: str, decision: str, reason: str = "") -> dict[str, Any]:
        return self._client._request("POST", f"/v1/workflows/plan/{plan_id}/decide", json={
            "decision": decision, "reason": reason,
        })


class _SkillsAPI:
    """Skills 子 API."""

    def __init__(self, client: "MGClient") -> None:
        self._client = client

    def list(self) -> list[dict[str, Any]]:
        return self._client._request("GET", "/v1/skills").get("skills", [])

    def run(self, name: str, input_data: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        return self._client._request("POST", f"/v1/skills/{name}/run", json={"input": input_data or {}})


class _FeedbackAPI:
    """Feedback 子 API."""

    def __init__(self, client: "MGClient") -> None:
        self._client = client

    def submit(
        self,
        operator: str,
        rating: int = 5,
        comment: str = "",
        task_id: str = "",
    ) -> dict[str, Any]:
        return self._client._request("POST", "/v1/feedback", json={
            "operator": operator, "rating": rating, "comment": comment, "task_id": task_id,
        })

    def stats(self) -> dict[str, Any]:
        return self._client._request("GET", "/v1/feedback/stats")


class MGClient:
    """MG 同步 SDK 客户端."""

    def __init__(
        self,
        base_url: str = "http://localhost:7890",
        token: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        retry_delay: float = 0.5,
    ) -> None:
        if httpx is None:
            raise ImportError("httpx required: pip install httpx")
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._client = httpx.Client(timeout=timeout)
        # 子 API
        self.operators = _OperatorsAPI(self)
        self.workflows = _WorkflowsAPI(self)
        self.skills = _SkillsAPI(self)
        self.feedback = _FeedbackAPI(self)

    def __enter__(self) -> "MGClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def info(self) -> ServerInfo:
        """获取服务器信息."""
        r = self._request("GET", "/v1/server/info")
        return ServerInfo.from_dict(r)

    def health(self) -> dict[str, Any]:
        """健康检查."""
        return self._request("GET", "/health")

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: Optional[dict[str, Any]] = None,
        params: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """HTTP 请求 + 自动重试 + 错误类型化."""
        url = f"{self.base_url}{path}"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                r = self._client.request(
                    method, url,
                    json=json, params=params, headers=headers,
                )
                if r.status_code == 401 or r.status_code == 403:
                    raise MGAuthError(f"Auth failed: {r.text}", r.status_code, r)
                if r.status_code == 404:
                    raise MGNotFoundError(f"Not found: {path}", r.status_code, r)
                if r.status_code == 429:
                    if attempt < self.max_retries - 1:
                        time.sleep(self.retry_delay * (2 ** attempt))
                        continue
                    raise MGRateLimitError(f"Rate limited: {r.text}", r.status_code, r)
                if r.status_code >= 500:
                    if attempt < self.max_retries - 1:
                        time.sleep(self.retry_delay * (2 ** attempt))
                        continue
                    raise MGServerError(f"Server error: {r.text}", r.status_code, r)
                if r.status_code >= 400:
                    raise MGError(f"HTTP {r.status_code}: {r.text}", r.status_code, r)
                if r.headers.get("content-type", "").startswith("application/json"):
                    return r.json()
                return {"_text": r.text}
            except (httpx.ConnectError, httpx.TimeoutException) as e:
                last_err = e
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay * (2 ** attempt))
                    continue
                raise MGTimeoutError(f"Network error: {e}") from e
        if last_err:
            raise MGTimeoutError(f"Network error: {last_err}") from last_err
        return {}


# ============================================================
# Async client
# ============================================================


class _AsyncOperatorsAPI:
    def __init__(self, client: "AsyncMGClient") -> None:
        self._client = client

    async def list(self) -> list[dict[str, Any]]:
        r = await self._client._request("GET", "/v1/operators")
        return r.get("tools", [])

    async def run(self, name: str, **kwargs: Any) -> OperatorResult:
        r = await self._client._request("POST", f"/v1/operators/{name}/run", json=kwargs)
        return OperatorResult.from_dict(r)


class _AsyncWorkflowsAPI:
    def __init__(self, client: "AsyncMGClient") -> None:
        self._client = client

    async def run(self, name: str, **kwargs: Any) -> WorkflowResult:
        r = await self._client._request("POST", f"/v1/workflows/{name}/run", json=kwargs)
        return WorkflowResult(success=r.get("success", False), data=r.get("data"))


class AsyncMGClient:
    """MG 异步 SDK 客户端."""

    def __init__(
        self,
        base_url: str = "http://localhost:7890",
        token: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 3,
    ) -> None:
        if httpx is None:
            raise ImportError("httpx required: pip install httpx")
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.max_retries = max_retries
        self._client = httpx.AsyncClient(timeout=timeout)
        self.operators = _AsyncOperatorsAPI(self)
        self.workflows = _AsyncWorkflowsAPI(self)

    async def __aenter__(self) -> "AsyncMGClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()

    async def close(self) -> None:
        await self._client.aclose()

    async def info(self) -> ServerInfo:
        r = await self._request("GET", "/v1/server/info")
        return ServerInfo.from_dict(r)

    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/health")

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                r = await self._client.request(method, url, json=json, headers=headers)
                if r.status_code in (401, 403):
                    raise MGAuthError(f"Auth: {r.text}", r.status_code, r)
                if r.status_code == 404:
                    raise MGNotFoundError(f"404: {path}", r.status_code, r)
                if r.status_code == 429:
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(0.5 * (2 ** attempt))
                        continue
                    raise MGRateLimitError(f"429: {r.text}", r.status_code, r)
                if r.status_code >= 500:
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(0.5 * (2 ** attempt))
                        continue
                    raise MGServerError(f"5xx: {r.text}", r.status_code, r)
                if r.status_code >= 400:
                    raise MGError(f"HTTP {r.status_code}: {r.text}", r.status_code, r)
                return r.json()
            except (httpx.ConnectError, httpx.TimeoutException) as e:
                last_err = e
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                raise MGTimeoutError(f"Network: {e}") from e
        if last_err:
            raise MGTimeoutError(f"Network: {last_err}") from last_err
        return {}


# ============================================================
# Convenience
# ============================================================


def connect(base_url: str = "http://localhost:7890", token: Optional[str] = None) -> MGClient:
    """快速连接."""
    return MGClient(base_url=base_url, token=token)


__all__ = [
    "MGClient",
    "AsyncMGClient",
    "connect",
    "ServerInfo",
    "OperatorResult",
    "WorkflowResult",
    "MGError",
    "MGAuthError",
    "MGRateLimitError",
    "MGNotFoundError",
    "MGServerError",
    "MGTimeoutError",
]
