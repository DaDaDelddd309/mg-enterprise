"""IPWhoisWorkflow - IP 地址归属地查询 (ip.cn + ip-api.com)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class IPWhoisInput(BaseModel):
    ip: str = Field(default="", description="IP 地址 (空=查自己)")
    domain: str = Field(default="", description="域名 (会先解析)")


class IPWhoisOutput(BaseModel):
    ip: str
    country: str
    region: str
    city: str
    isp: str
    latitude: float = 0.0
    longitude: float = 0.0


class IPWhoisWorkflow(BaseWorkflow):
    name = "ip_whois"
    description = "IP 归属地查询"
    version = "1.0.0"
    category = "query"
    stealth = 0
    cache_ttl = 86400  # IP 归属很少变, 24h
    max_duration = 15.0

    def define_steps(self) -> list[WorkflowStep]:
        def resolve_ip(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            ip = inputs.get("ip", "")
            domain = inputs.get("domain", "")
            if not ip and domain:
                try:
                    import socket
                    ip = socket.gethostbyname(domain)
                except Exception as e:
                    raise OperatorError(
                        f"Cannot resolve domain {domain!r}: {e}",
                        code=ErrorCode.WORKFLOW_INVALID_INPUT,
                        cause=e,
                    )
            if not ip:
                # 查自己 (访问 ip.cn)
                import urllib.request
                try:
                    req = urllib.request.Request(
                        "https://ifconfig.me/ip",
                        headers={"User-Agent": "curl/7.0"},
                    )
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        ip = resp.read().decode("utf-8").strip()
                except Exception as e:
                    raise OperatorError(
                        f"Cannot get own IP: {e}",
                        code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                        cause=e,
                    )
            # 校验
            if not re.match(r"^(\d{1,3}\.){3}\d{1,3}$", ip):
                raise OperatorError(
                    f"Invalid IP: {ip!r}",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {"ip": ip}

        def query_ip(
            ctx: WorkflowContext,
            resolve_ip: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            import urllib.request
            ip = resolve_ip["ip"]
            # 优先 ip-api.com (免费, 无 key, JSON)
            url = f"http://ip-api.com/json/{ip}?lang=zh-CN"
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                raise OperatorError(
                    f"Query IP failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            if data.get("status") != "success":
                raise OperatorError(
                    f"IP query returned error: {data}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                )
            return {
                "country": data.get("country", "未知"),
                "region": data.get("regionName", "未知"),
                "city": data.get("city", "未知"),
                "isp": data.get("isp", "未知"),
                "latitude": data.get("lat", 0.0),
                "longitude": data.get("lon", 0.0),
            }

        def format_output(
            ctx: WorkflowContext,
            resolve_ip: dict[str, Any],
            query_ip: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "ip": resolve_ip["ip"],
                **query_ip,
            }

        return [
            WorkflowStep(name="resolve_ip", action=resolve_ip, max_retries=2),
            WorkflowStep(name="query_ip", action=query_ip, depends_on=["resolve_ip"], max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["resolve_ip", "query_ip"]),
        ]


__all__ = ["IPWhoisWorkflow", "IPWhoisInput", "IPWhoisOutput"]
