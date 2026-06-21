"""MG Pairing (W4 D3+D4).

人类用户友好的配对流程 - 跟 Anthropic 设备配对 / 微信扫码 一致.

设计原则:
    - 6 位配对码 (短小, 易输, 5 分钟过期)
    - 配对成功 -> 生成永久 token (用户可 revoke)
    - 配对失败 3 次 -> 锁 5 分钟
    - 配对信息全部本地, 不外发
    - 已配对设备列表 (可管理)

流程:
    1. Server 端 POST /v1/pair/init  -> {"code": "123456", "expires_at": "..."}
    2. Client (另一台电脑) 输码: POST /v1/pair/claim  -> {"token": "mg-...", "device_id": "..."}
    3. Client 拿 token 用 SDK 连接

远程控制:
    - WS /ws/control (已实现) -> 鼠标/键盘/截屏
    - 需 token 认证
    - 跟 pair 流程结合: 用户配对后, 可远程控制该 daemon
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.pairing")


@dataclass
class PairCode:
    """配对码."""
    code: str
    created_at: str
    expires_at: str
    attempts: int = 0
    max_attempts: int = 3
    used: bool = False
    device_name: str = ""

    def is_expired(self) -> bool:
        return datetime.now() > datetime.fromisoformat(self.expires_at)

    def is_valid(self) -> bool:
        return (
            not self.used
            and not self.is_expired()
            and self.attempts < self.max_attempts
        )


@dataclass
class Device:
    """已配对设备."""
    id: str
    name: str
    token: str
    created_at: str
    last_seen: Optional[str] = None
    ip: str = ""
    user_agent: str = ""
    revoked: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "created_at": self.created_at,
            "last_seen": self.last_seen,
            "ip": self.ip,
            "revoked": self.revoked,
        }


# ============================================================
# PairingManager
# ============================================================


@dataclass
class PairingManager:
    """配对管理器 (server side)."""

    db_path: Optional[Path] = None
    code_ttl_minutes: int = 5
    lockout_minutes: int = 5
    max_attempts: int = 3
    _lockout_until: Optional[datetime] = None
    _failed_attempts: int = 0

    def __post_init__(self) -> None:
        if self.db_path is None:
            from mg import DATA_DIR
            self.db_path = DATA_DIR / "pairing.sqlite"
        self.db_path = Path(self.db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pair_codes (
                    code TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    attempts INTEGER DEFAULT 0,
                    used INTEGER DEFAULT 0,
                    device_name TEXT DEFAULT ''
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    token TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL,
                    last_seen TEXT,
                    ip TEXT DEFAULT '',
                    user_agent TEXT DEFAULT '',
                    revoked INTEGER DEFAULT 0
                )
            """)
            conn.commit()

    def is_locked(self) -> bool:
        if self._lockout_until and datetime.now() < self._lockout_until:
            return True
        return False

    def lockout_remaining_sec(self) -> int:
        if not self.is_locked():
            return 0
        return int((self._lockout_until - datetime.now()).total_seconds())  # type: ignore[operator]

    def init_pair(self, device_name: str = "") -> dict[str, Any]:
        """初始化配对 (server 端)."""
        if self.is_locked():
            return {
                "success": False,
                "error": f"Too many failed attempts. Try again in {self.lockout_remaining_sec()}s",
            }
        # 6 位数字码 (易读易输)
        code = f"{secrets.randbelow(1000000):06d}"
        now = datetime.now()
        expires = now + timedelta(minutes=self.code_ttl_minutes)
        # 清旧的
        with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
            conn.execute("DELETE FROM pair_codes WHERE used = 0")
            conn.execute(
                "INSERT INTO pair_codes (code, created_at, expires_at, attempts, used, device_name) VALUES (?, ?, ?, 0, 0, ?)",
                (code, now.isoformat(), expires.isoformat(), device_name),
            )
            conn.commit()
        log.info(f"Pair code generated: {code} (device={device_name or 'unknown'})")
        return {
            "success": True,
            "code": code,
            "expires_at": expires.isoformat(),
            "ttl_minutes": self.code_ttl_minutes,
        }

    def claim_pair(
        self,
        code: str,
        device_name: str = "",
        ip: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        """配对 (client 端, 输码)."""
        if self.is_locked():
            return {
                "success": False,
                "error": f"Locked. Try again in {self.lockout_remaining_sec()}s",
            }
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                row = conn.execute(
                    "SELECT code, expires_at, used, attempts FROM pair_codes WHERE code = ?",
                    (code,),
                ).fetchone()
                if row is None:
                    self._failed_attempts += 1
                    if self._failed_attempts >= self.max_attempts:
                        self._lockout_until = datetime.now() + timedelta(minutes=self.lockout_minutes)
                    return {"success": False, "error": "Invalid code"}
                _code, expires_at, used, attempts = row
                pc = PairCode(
                    code=code,
                    created_at="",
                    expires_at=expires_at,
                    used=bool(used),
                    attempts=attempts,
                )
                if not pc.is_valid():
                    self._failed_attempts += 1
                    if self._failed_attempts >= self.max_attempts:
                        self._lockout_until = datetime.now() + timedelta(minutes=self.lockout_minutes)
                    reason = "expired" if pc.is_expired() else "used" if pc.used else "max attempts"
                    return {"success": False, "error": f"Code {reason}"}
                # 标记 used
                conn.execute("UPDATE pair_codes SET used = 1 WHERE code = ?", (code,))
                conn.commit()
        except Exception as e:
            return {"success": False, "error": str(e)}
        # 生成 device + token
        device_id = uuid.uuid4().hex[:12]
        token = "mg-" + secrets.token_urlsafe(32)
        now = datetime.now()
        device = Device(
            id=device_id,
            name=device_name or f"device-{device_id[:4]}",
            token=token,
            created_at=now.isoformat(),
            ip=ip,
            user_agent=user_agent,
        )
        with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
            conn.execute(
                "INSERT INTO devices (id, name, token, created_at, ip, user_agent, revoked) VALUES (?, ?, ?, ?, ?, ?, 0)",
                (device.id, device.name, device.token, device.created_at, device.ip, device.user_agent),
            )
            conn.commit()
        self._failed_attempts = 0
        log.info(f"Device paired: {device.id} ({device.name})")
        return {
            "success": True,
            "device_id": device.id,
            "device_name": device.name,
            "token": token,
            "expires_in_days": 365,  # 1 年
        }

    def list_devices(self) -> list[dict[str, Any]]:
        """列出已配对设备."""
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                rows = conn.execute(
                    "SELECT id, name, created_at, last_seen, ip, revoked FROM devices ORDER BY created_at DESC"
                ).fetchall()
            return [
                {
                    "id": r[0], "name": r[1], "created_at": r[2],
                    "last_seen": r[3], "ip": r[4], "revoked": bool(r[5]),
                }
                for r in rows
            ]
        except Exception as e:
            log.warning(f"list_devices failed: {e}")
            return []

    def revoke_device(self, device_id: str) -> bool:
        """撤销设备 (删 token)."""
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                conn.execute("DELETE FROM devices WHERE id = ?", (device_id,))
                conn.commit()
            log.info(f"Device revoked: {device_id}")
            return True
        except Exception:
            return False

    def verify_token(self, token: str) -> Optional[Device]:
        """验证 token -> 返回 device 或 None."""
        try:
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                row = conn.execute(
                    "SELECT id, name, token, created_at, last_seen, ip, user_agent, revoked FROM devices WHERE token = ?",
                    (token,),
                ).fetchone()
            if row is None:
                return None
            if bool(row[7]):  # revoked
                return None
            # 更新 last_seen
            now = datetime.now().isoformat()
            with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
                conn.execute("UPDATE devices SET last_seen = ? WHERE id = ?", (now, row[0]))
                conn.commit()
            return Device(
                id=row[0], name=row[1], token=row[2], created_at=row[3],
                last_seen=now, ip=row[5], user_agent=row[6], revoked=False,
            )
        except Exception:
            return None


# ============================================================
# Convenience
# ============================================================

_default_pairing: Optional[PairingManager] = None


def get_pairing() -> PairingManager:
    global _default_pairing
    if _default_pairing is None:
        _default_pairing = PairingManager()
    return _default_pairing


__all__ = [
    "PairingManager",
    "PairCode",
    "Device",
    "get_pairing",
]
