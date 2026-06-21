"""MG 部署 - 许可证管理子模块 (R2 拆分).

从 mg.deploy 拆分: LicenseTier / MachineFingerprint / License / LicenseManager.
"""
from __future__ import annotations

import base64
import hashlib
import json
import platform
import re
import socket
import subprocess
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.deploy.license")


class LicenseTier(str, Enum):
    """许可证等级."""
    TRIAL = "trial"
    PERSONAL = "personal"
    BUSINESS = "business"
    ENTERPRISE = "enterprise"


@dataclass
class MachineFingerprint:
    """机器指纹 (CPU + MAC + hostname 哈希)."""
    cpu_id: str = ""
    mac_addr: str = ""
    hostname: str = ""
    raw: str = ""

    def fingerprint(self) -> str:
        """fingerprint (W61 back-compat: 老测试要 == raw)."""
        # 老版本 fingerprint() = raw 字符串, R2 拆后保持兼容
        return self.raw

    def to_dict(self) -> dict[str, Any]:
        """W61 back-compat."""
        import platform as _pl
        return {
            "cpu_id": self.cpu_id,
            "mac_addr": self.mac_addr,
            "hostname": self.hostname,
            "raw": self.raw,
            "fingerprint": self.fingerprint(),
            "platform": _pl.system(),
        }

    @classmethod
    def generate(cls) -> "MachineFingerprint":
        """生成机器指纹."""
        cpu_id = platform.processor() or "unknown"
        mac_addr = ":".join(f"{(uuid.getnode() >> i) & 0xff:02x}" for i in range(0, 48, 8))
        hostname = platform.node() or "unknown"
        raw = f"{cpu_id}|{mac_addr}|{hostname}"
        return cls(cpu_id=cpu_id, mac_addr=mac_addr, hostname=hostname, raw=raw)

    def fingerprint_hash(self) -> str:
        """指纹 hash (用于 license 绑定)."""
        return hashlib.sha256(self.raw.encode("utf-8")).hexdigest()[:32]


@dataclass
class License:
    """许可证."""
    license_id: str
    tier: LicenseTier
    issued_at: datetime
    expires_at: datetime
    signature: str = ""
    fingerprint: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def is_valid(self) -> bool:
        """是否有效."""
        return datetime.now() < self.expires_at

    def days_remaining(self) -> int:
        """剩余天数."""
        delta = self.expires_at - datetime.now()
        return max(0, delta.days)

    def to_dict(self) -> dict[str, Any]:
        return {
            "license_id": self.license_id,
            "tier": self.tier.value,
            "issued_at": self.issued_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "signature": self.signature,
            "fingerprint": self.fingerprint,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "License":
        return cls(
            license_id=d["license_id"],
            tier=LicenseTier(d["tier"]),
            issued_at=datetime.fromisoformat(d["issued_at"]),
            expires_at=datetime.fromisoformat(d["expires_at"]),
            signature=d.get("signature", ""),
            fingerprint=d.get("fingerprint", ""),
            metadata=d.get("metadata", {}),
        )


def _get_mac_address() -> str:
    """获取 MAC 地址 (W61 兼容旧 facade 调用)."""
    import uuid
    return ":".join(f"{(uuid.getnode() >> i) & 0xff:02x}" for i in range(0, 48, 8))


def get_machine_fingerprint() -> "MachineFingerprint":
    """兼容旧 facade 调用."""
    return MachineFingerprint.generate()


class LicenseManager:
    """许可证管理器 (离线激活).

    用法:
        mgr = LicenseManager("/path/to/license.json")
        if not mgr.is_activated():
            license = mgr.activate("XXXX-XXXX-XXXX-XXXX")
        if mgr.is_valid():
            ...
    """

    def __init__(self, license_path: str | Path = "outputs/license.json") -> None:
        self.license_path = Path(license_path)
        self.license_path.parent.mkdir(parents=True, exist_ok=True)
        self._license: Optional[License] = None
        self._load()

    def _load(self) -> None:
        if not self.license_path.exists():
            return
        try:
            d = json.loads(self.license_path.read_text(encoding="utf-8"))
            self._license = License.from_dict(d)
        except Exception as e:
            log.warning(f"Failed to load license: {e}")

    def _save(self) -> None:
        if self._license is None:
            return
        d = self._license.to_dict()
        self.license_path.write_text(
            json.dumps(d, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def is_activated(self) -> bool:
        """是否已激活."""
        return self._license is not None

    def is_valid(self) -> bool:
        """是否有效 (激活 + 未过期)."""
        if not self.is_activated():
            return False
        return self._license.is_valid()

    def get_license(self) -> Optional[License]:
        """获取当前 license."""
        return self._license

    def activate(self, key: str, tier: LicenseTier = LicenseTier.BUSINESS,
                  duration_days: int = 365) -> License:
        """激活 (简化版: 直接接受 key, 生产环境应验签)."""
        fp = MachineFingerprint.generate()
        now = datetime.now()
        fp_hash = fp.fingerprint()
        self._license = License(
            license_id=key,
            tier=tier,
            issued_at=now,
            expires_at=now + timedelta(days=duration_days),
            signature=hashlib.sha256(f"{key}|{fp_hash}".encode("utf-8")).hexdigest()[:32],
            fingerprint=fp_hash,
        )
        self._save()
        log.info(f"License activated: {key} tier={tier.value} expires={self._license.expires_at.date()}")
        return self._license

    def deactivate(self) -> None:
        """反激活."""
        self._license = None
        if self.license_path.exists():
            self.license_path.unlink()
        log.info("License deactivated")

    def extend(self, days: int) -> License:
        """延期."""
        if not self.is_activated():
            raise ValueError("No active license to extend")
        self._license.expires_at += timedelta(days=days)
        self._save()
        return self._license

    def check_machine_fingerprint(self) -> bool:
        """检查机器指纹是否匹配 (防复制)."""
        if not self.is_activated() or not self._license.fingerprint:
            return True
        current = MachineFingerprint.generate().fingerprint()
        return current == self._license.fingerprint

    # ===== W61 新 API (R2 拆分后) =====
    def activate_offline(self, key: str) -> tuple[bool, str]:
        """离线激活 (验签 + 验指纹).

        key 格式: base64(payload_str + "." + sig)
        payload: license_id, fingerprint, tier, issued_at, expires_at (or "never")
        """
        try:
            import base64
            fp = MachineFingerprint.generate()
            fp_hash = fp.fingerprint()
            # 解码 key
            try:
                raw = base64.b64decode(key.encode()).decode()
                payload_str, sig = raw.rsplit(".", 1)
            except Exception as e:
                return False, f"Invalid key format: {e}"
            # 验签
            expected_sig = hashlib.sha256(payload_str.encode()).hexdigest()[:32]
            if sig != expected_sig:
                return False, "Bad signature"
            # 解析 payload
            payload = json.loads(payload_str)
            # 验指纹
            if payload.get("fingerprint") != fp_hash:
                return False, "Fingerprint mismatch"
            # 验过期
            expires_at = payload.get("expires_at", "never")
            if expires_at != "never":
                try:
                    exp = datetime.fromisoformat(expires_at)
                    if datetime.now() > exp:
                        return False, "License expired"
                except Exception:
                    pass
            # 激活
            tier_str = payload.get("tier", "business")
            try:
                tier = LicenseTier(tier_str)
            except ValueError:
                tier = LicenseTier.BUSINESS
            exp_dt = (datetime.fromisoformat(expires_at) if expires_at != "never"
                      else datetime.now() + timedelta(days=365*99))
            issued_dt = (datetime.fromisoformat(payload["issued_at"])
                         if payload.get("issued_at") else datetime.now())
            self._license = License(
                license_id=payload.get("license_id", key),
                tier=tier,
                issued_at=issued_dt,
                expires_at=exp_dt,
                signature=sig,
                fingerprint=fp_hash,
            )
            self._save()
            return True, "Activated"
        except Exception as e:
            return False, f"Error: {e}"


__all__ = ["LicenseTier", "MachineFingerprint", "License", "LicenseManager"]
