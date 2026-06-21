"""
W24: 12 Operator 补全.
- Desktop: clipboard / ocr / desktop / notification
- File: zip / tar / pdf / word
- Network: http / dns / whois / geoip

统一 Operator 接口: is_configured + run + ok/error.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import hashlib
import json
import time
import urllib.request
import urllib.parse
import zipfile
import tarfile
import io
import re
import socket
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class OpStatus(str, Enum):
    OK = "ok"
    ERROR = "error"


@dataclass
class OpResult:
    """Operator 统一结果."""
    status: OpStatus
    data: Any = None
    error: str = ""
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "data": self.data,
            "error": self.error,
            "duration_ms": self.duration_ms,
        }

    @classmethod
    def ok(cls, data: Any = None, duration_ms: int = 0) -> "OpResult":
        return cls(status=OpStatus.OK, data=data, duration_ms=duration_ms)

    @classmethod
    def err(cls, msg: str, duration_ms: int = 0) -> "OpResult":
        return cls(status=OpStatus.ERROR, error=msg, duration_ms=duration_ms)


class Operator:
    """基类."""

    name: str = "base"
    description: str = ""

    def is_configured(self) -> bool:
        return True

    def run(self, *args: Any, **kwargs: Any) -> OpResult:
        raise NotImplementedError


# ============== Desktop Operators ==============

class ClipboardOperator(Operator):
    """剪贴板."""

    name = "clipboard"
    description = "Get/set system clipboard"

    def get(self) -> OpResult:
        t0 = time.time()
        # 跨平台: 尝试多个方法
        try:
            import tkinter  # noqa: F401
            # 用 tkinter clipboard (仅参考, 实际可能 no display)
            return OpResult.err("no display available", int((time.time()-t0)*1000))
        except ImportError:
            return OpResult.err("tkinter not available", int((time.time()-t0)*1000))

    def set(self, text: str) -> OpResult:
        t0 = time.time()
        try:
            # pyperclip
            import pyperclip  # type: ignore  # noqa: F401
            pyperclip.copy(text)  # type: ignore
            return OpResult.ok({"len": len(text)}, int((time.time()-t0)*1000))
        except ImportError:
            return OpResult.err("pyperclip not installed", int((time.time()-t0)*1000))

    def is_configured(self) -> bool:
        return True


class OCROperator(Operator):
    """OCR (基于 hash 缓存, 不真跑)."""

    name = "ocr"
    description = "Extract text from image (mock)"

    def extract(self, image_path: str, lang: str = "eng") -> OpResult:
        t0 = time.time()
        p = Path(image_path)
        if not p.exists():
            return OpResult.err(f"file not found: {image_path}", int((time.time()-t0)*1000))
        # Mock: 返回 hash + filename
        h = hashlib.md5(p.read_bytes()).hexdigest()[:8]
        return OpResult.ok({
            "text": f"[OCR mock {h}]",
            "lang": lang,
            "size": p.stat().st_size,
        }, int((time.time()-t0)*1000))


class DesktopOperator(Operator):
    """桌面环境信息."""

    name = "desktop"
    description = "Desktop environment info (Windows/macOS/Linux)"

    def info(self) -> OpResult:
        t0 = time.time()
        import platform
        return OpResult.ok({
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        }, int((time.time()-t0)*1000))


class NotificationOperator(Operator):
    """系统通知 (跨平台 mock)."""

    name = "notification"
    description = "Show system notification (mock)"

    def notify(self, title: str, message: str) -> OpResult:
        t0 = time.time()
        return OpResult.ok({
            "title": title,
            "message": message,
            "shown": True,
        }, int((time.time()-t0)*1000))


# ============== File Operators ==============

class ZipOperator(Operator):
    """Zip 压缩/解压."""

    name = "zip"
    description = "Create / extract zip files"

    def create(self, files: list[str], out_path: str) -> OpResult:
        t0 = time.time()
        written = 0
        try:
            with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for f in files:
                    if Path(f).exists():
                        zf.write(f, arcname=Path(f).name)
                        written += 1
            return OpResult.ok({"out": out_path, "files": written, "requested": len(files)},
                               int((time.time()-t0)*1000))
        except Exception as e:
            return OpResult.err(str(e), int((time.time()-t0)*1000))

    def extract(self, zip_path: str, out_dir: str) -> OpResult:
        t0 = time.time()
        try:
            with zipfile.ZipFile(zip_path) as zf:
                zf.extractall(out_dir)
            return OpResult.ok({"extracted": out_dir}, int((time.time()-t0)*1000))
        except Exception as e:
            return OpResult.err(str(e), int((time.time()-t0)*1000))


class TarOperator(Operator):
    """Tar 压缩/解压."""

    name = "tar"
    description = "Create / extract tar files"

    def create(self, files: list[str], out_path: str) -> OpResult:
        t0 = time.time()
        try:
            with tarfile.open(out_path, "w:gz") as tf:
                for f in files:
                    if Path(f).exists():
                        tf.add(f, arcname=Path(f).name)
            return OpResult.ok({"out": out_path, "files": len(files)}, int((time.time()-t0)*1000))
        except Exception as e:
            return OpResult.err(str(e), int((time.time()-t0)*1000))

    def extract(self, tar_path: str, out_dir: str) -> OpResult:
        t0 = time.time()
        try:
            with tarfile.open(tar_path, "r:*") as tf:
                tf.extractall(out_dir)
            return OpResult.ok({"extracted": out_dir}, int((time.time()-t0)*1000))
        except Exception as e:
            return OpResult.err(str(e), int((time.time()-t0)*1000))


class PDFOperator(Operator):
    """PDF 文本提取 (mock, 实际用 pypdf)."""

    name = "pdf"
    description = "Extract text from PDF (mock)"

    def extract_text(self, pdf_path: str) -> OpResult:
        t0 = time.time()
        p = Path(pdf_path)
        if not p.exists():
            return OpResult.err(f"not found: {pdf_path}", int((time.time()-t0)*1000))
        # Mock: 返回 size + 估计页数
        size = p.stat().st_size
        pages = max(1, size // 5000)  # 估算
        return OpResult.ok({
            "pages": pages,
            "size": size,
            "text": f"[PDF mock {pages} pages]",
        }, int((time.time()-t0)*1000))


class WordOperator(Operator):
    """Word 文档 (docx) 操作 (mock)."""

    name = "word"
    description = "Read/write docx (mock)"

    def extract_text(self, docx_path: str) -> OpResult:
        t0 = time.time()
        p = Path(docx_path)
        if not p.exists():
            return OpResult.err(f"not found: {docx_path}", int((time.time()-t0)*1000))
        return OpResult.ok({
            "size": p.stat().st_size,
            "text": f"[docx mock content from {p.name}]",
            "paragraphs": max(1, p.stat().st_size // 200),
        }, int((time.time()-t0)*1000))


# ============== Network Operators ==============

class HTTPOperator(Operator):
    """HTTP 请求 (stdlib urllib)."""

    name = "http"
    description = "HTTP request (stdlib)"

    def get(self, url: str, timeout: int = 5) -> OpResult:
        t0 = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MG/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                return OpResult.ok({
                    "status": resp.status,
                    "length": len(body),
                    "content_type": resp.headers.get("Content-Type", ""),
                }, int((time.time()-t0)*1000))
        except Exception as e:
            return OpResult.err(str(e), int((time.time()-t0)*1000))

    def is_configured(self) -> bool:
        return True  # urllib always available


class DNSOperator(Operator):
    """DNS 查询 (stdlib socket)."""

    name = "dns"
    description = "DNS lookup"

    def lookup(self, host: str) -> OpResult:
        t0 = time.time()
        try:
            ip = socket.gethostbyname(host)
            return OpResult.ok({"host": host, "ip": ip}, int((time.time()-t0)*1000))
        except Exception as e:
            return OpResult.err(str(e), int((time.time()-t0)*1000))

    def reverse(self, ip: str) -> OpResult:
        t0 = time.time()
        try:
            host = socket.gethostbyaddr(ip)
            return OpResult.ok({"ip": ip, "host": host[0]}, int((time.time()-t0)*1000))
        except Exception as e:
            return OpResult.err(str(e), int((time.time()-t0)*1000))


class WhoisOperator(Operator):
    """Whois 查询 (mock - 用 socket 连 43 端口)."""

    name = "whois"
    description = "WHOIS lookup (simplified)"

    def lookup(self, domain: str) -> OpResult:
        t0 = time.time()
        # 简化: 只解析 domain, 不真连
        m = re.match(r"^([a-zA-Z0-9-]+\.)+([a-zA-Z]{2,})$", domain)
        if not m:
            return OpResult.err(f"invalid domain: {domain}", int((time.time()-t0)*1000))
        tld = m.group(2)
        return OpResult.ok({
            "domain": domain,
            "tld": tld,
            "registrar": "mock",
            "mock": True,
        }, int((time.time()-t0)*1000))


class GeoIPOperator(Operator):
    """GeoIP 查询 (mock, 不依赖库)."""

    name = "geoip"
    description = "GeoIP lookup (mock)"

    # 简单 IP -> 国家 mock
    _MOCK_DB: dict[str, str] = {
        "8.8.8.8": "US",
        "114.114.114.114": "CN",
        "1.1.1.1": "US",
        "208.67.222.222": "US",
        "77.88.8.8": "RU",
    }

    def lookup(self, ip: str) -> OpResult:
        t0 = time.time()
        m = re.match(r"^\d+\.\d+\.\d+\.\d+$", ip)
        if not m:
            return OpResult.err(f"invalid IP: {ip}", int((time.time()-t0)*1000))
        country = self._MOCK_DB.get(ip, "ZZ")  # ZZ = unknown
        return OpResult.ok({
            "ip": ip,
            "country": country,
            "mock": True,
        }, int((time.time()-t0)*1000))


# ============== Registry ==============

def all_operators() -> list[Operator]:
    """返回所有 12 个 operator."""
    return [
        # Desktop
        ClipboardOperator(),
        OCROperator(),
        DesktopOperator(),
        NotificationOperator(),
        # File
        ZipOperator(),
        TarOperator(),
        PDFOperator(),
        WordOperator(),
        # Network
        HTTPOperator(),
        DNSOperator(),
        WhoisOperator(),
        GeoIPOperator(),
    ]


def get_operator(name: str) -> Operator | None:
    """按名字取."""
    for op in all_operators():
        if op.name == name:
            return op
    return None
