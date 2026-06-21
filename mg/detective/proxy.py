"""ProxyPool - 代理池管理.

特性:
    - 公开代理 API 拉取
    - 代理验证 (HTTP/HTTPS/SOCKS5)
    - 速度测试
    - 健康检查 + 自动剔除
    - 轮询/随机选择
    - 持久化 (JSON)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
import urllib.request
import urllib.error
import socket

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

_log = get_logger(__name__)


@dataclass
class ProxyInfo:
    """代理信息."""
    host: str
    port: int
    protocol: str = "http"  # http/https/socks5
    username: str = ""
    password: str = ""
    country: str = ""
    anonymity: str = ""  # transparent/anonymous/elite
    speed_ms: float = 0.0
    last_check: str = ""
    success_count: int = 0
    fail_count: int = 0
    healthy: bool = True

    def to_url(self) -> str:
        """构造代理 URL."""
        auth = ""
        if self.username and self.password:
            auth = f"{self.username}:{self.password}@"
        return f"{self.protocol}://{auth}{self.host}:{self.port}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "host": self.host, "port": self.port, "protocol": self.protocol,
            "username": self.username, "password": self.password,
            "country": self.country, "anonymity": self.anonymity,
            "speed_ms": self.speed_ms, "last_check": self.last_check,
            "success_count": self.success_count, "fail_count": self.fail_count,
            "healthy": self.healthy,
        }


class ProxyPool:
    """代理池."""

    def __init__(
        self,
        store_path: Optional[str | Path] = None,
        test_url: str = "http://httpbin.org/ip",
        timeout: float = 5.0,
    ) -> None:
        self.store_path = Path(store_path) if store_path else None
        self.test_url = test_url
        self.timeout = timeout
        self.proxies: list[ProxyInfo] = []
        if self.store_path and self.store_path.exists():
            self.load()

    # ==========================================================
    # CRUD
    # ==========================================================

    def add(self, proxy: ProxyInfo) -> None:
        """添加代理."""
        for p in self.proxies:
            if p.host == proxy.host and p.port == proxy.port:
                return  # 重复
        self.proxies.append(proxy)

    def remove(self, host: str, port: int) -> bool:
        """移除代理."""
        for i, p in enumerate(self.proxies):
            if p.host == host and p.port == port:
                self.proxies.pop(i)
                return True
        return False

    def clear(self) -> None:
        self.proxies.clear()

    def count(self) -> int:
        return len(self.proxies)

    def healthy_count(self) -> int:
        return sum(1 for p in self.proxies if p.healthy)

    # ==========================================================
    # 选择
    # ==========================================================

    def get_random(self) -> Optional[ProxyInfo]:
        """随机选一个健康的代理."""
        healthy = [p for p in self.proxies if p.healthy]
        if not healthy:
            return None
        import random
        return random.choice(healthy)

    def get_fastest(self) -> Optional[ProxyInfo]:
        """选最快的健康代理."""
        healthy = [p for p in self.proxies if p.healthy]
        if not healthy:
            return None
        return min(healthy, key=lambda p: p.speed_ms or 99999)

    def get_round_robin(self) -> Optional[ProxyInfo]:
        """轮询."""
        healthy = [p for p in self.proxies if p.healthy]
        if not healthy:
            return None
        if not hasattr(self, "_rr_idx"):
            self._rr_idx = 0
        proxy = healthy[self._rr_idx % len(healthy)]
        self._rr_idx += 1
        return proxy

    # ==========================================================
    # 验证
    # ==========================================================

    def verify(self, proxy: ProxyInfo) -> bool:
        """验证代理可用性 + 测速."""
        start = time.perf_counter()
        try:
            proxy_handler = urllib.request.ProxyHandler({
                "http": proxy.to_url(),
                "https": proxy.to_url(),
            })
            opener = urllib.request.build_opener(proxy_handler)
            opener.addheaders = [("User-Agent", "Mozilla/5.0")]
            with opener.open(self.test_url, timeout=self.timeout) as resp:
                resp.read(1024)
            elapsed = (time.perf_counter() - start) * 1000
            proxy.speed_ms = elapsed
            proxy.last_check = datetime.now().isoformat()
            proxy.healthy = True
            proxy.success_count += 1
            return True
        except (urllib.error.URLError, socket.timeout, Exception) as e:
            proxy.healthy = False
            proxy.fail_count += 1
            proxy.last_check = datetime.now().isoformat()
            _log.debug(f"Proxy {proxy.host}:{proxy.port} failed: {e}")
            return False

    def verify_all(self) -> dict[str, int]:
        """验证所有代理."""
        results = {"ok": 0, "fail": 0}
        for p in self.proxies:
            if self.verify(p):
                results["ok"] += 1
            else:
                results["fail"] += 1
        return results

    # ==========================================================
    # 持久化
    # ==========================================================

    def save(self) -> None:
        if not self.store_path:
            return
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(
            json.dumps([p.to_dict() for p in self.proxies], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load(self) -> None:
        if not self.store_path or not self.store_path.exists():
            return
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            self.proxies = [ProxyInfo(**d) for d in data]
        except Exception as e:
            _log.warning(f"Failed to load proxies: {e}")


__all__ = ["ProxyPool", "ProxyInfo"]
