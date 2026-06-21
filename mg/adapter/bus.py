"""
W27 D4: Adapter Bus - 对接预留 (OCR/人脸/天网/...).
面向企业私有云: 任何外部能力都用统一 Adapter 接入, 业务层不直接调 SDK.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


class AdapterCapability(str, Enum):
    """能力分类."""
    OCR = "ocr"                  # 文字识别
    FACE = "face"                # 人脸识别
    VIDEO = "video"              # 视频分析
    SKYNET = "skynet"            # 天网/安防
    FINGERPRINT = "fingerprint"  # 指纹
    VOICEPRINT = "voiceprint"    # 声纹
    PLATE = "plate"               # 车牌
    OBJECT = "object"             # 通用物体识别
    DOCUMENT = "document"         # 文档解析
    CUSTOM = "custom"


@dataclass
class AdapterRequest:
    """Adapter 请求."""
    capability: AdapterCapability
    payload: dict[str, Any] = field(default_factory=dict)
    timeout_ms: int = 30_000
    request_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "capability": self.capability.value,
            "payload": self.payload,
            "timeout_ms": self.timeout_ms,
            "request_id": self.request_id,
        }


@dataclass
class AdapterResponse:
    """Adapter 响应."""
    ok: bool
    data: Any = None
    error: str = ""
    adapter_name: str = ""
    duration_ms: int = 0
    request_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "data": self.data,
            "error": self.error,
            "adapter_name": self.adapter_name,
            "duration_ms": self.duration_ms,
            "request_id": self.request_id,
            "metadata": self.metadata,
        }


class Adapter:
    """Adapter 基类 - 业务层只用这个接口."""

    name: str = "base"
    capabilities: list[AdapterCapability] = []

    def is_configured(self) -> bool:
        """是否已配置 (有 API key 等)."""
        return True

    def handle(self, req: AdapterRequest) -> AdapterResponse:
        """处理请求 (子类实现)."""
        raise NotImplementedError


class AdapterBus:
    """Adapter 总线 - 路由 + fallback."""

    def __init__(self) -> None:
        self.adapters: dict[str, Adapter] = {}
        # capability -> [adapter_name] (按优先级)
        self.routing: dict[AdapterCapability, list[str]] = {}

    def register(self, adapter: Adapter) -> None:
        self.adapters[adapter.name] = adapter
        for cap in adapter.capabilities:
            self.routing.setdefault(cap, [])
            if adapter.name not in self.routing[cap]:
                self.routing[cap].append(adapter.name)

    def unregister(self, name: str) -> bool:
        if name not in self.adapters:
            return False
        for cap, lst in self.routing.items():
            if name in lst:
                lst.remove(name)
        del self.adapters[name]
        return True

    def call(self, req: AdapterRequest) -> AdapterResponse:
        """按 capability 路由, 失败自动 fallback."""
        t0 = time.time()
        adapters = self.routing.get(req.capability, [])
        if not adapters:
            return AdapterResponse(
                ok=False, error=f"no adapter for capability {req.capability.value}",
                request_id=req.request_id, duration_ms=int((time.time() - t0) * 1000),
            )
        last_err = ""
        for name in adapters:
            adapter = self.adapters[name]
            if not adapter.is_configured():
                last_err = f"{name} not configured"
                continue
            try:
                resp = adapter.handle(req)
                resp.adapter_name = name
                resp.request_id = req.request_id
                if resp.duration_ms == 0:
                    resp.duration_ms = int((time.time() - t0) * 1000)
                if resp.ok:
                    return resp
                last_err = resp.error
            except Exception as e:
                last_err = f"{name}: {e}"
        return AdapterResponse(
            ok=False, error=last_err or "all adapters failed",
            request_id=req.request_id, duration_ms=int((time.time() - t0) * 1000),
        )

    def list_capabilities(self) -> list[AdapterCapability]:
        return list(self.routing.keys())

    def adapters_for(self, cap: AdapterCapability) -> list[str]:
        return list(self.routing.get(cap, []))

    def stats(self) -> dict[str, Any]:
        return {
            "total_adapters": len(self.adapters),
            "capabilities": len(self.routing),
            "adapters_per_cap": {c.value: len(a) for c, a in self.routing.items()},
        }
