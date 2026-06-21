"""
mg.adapter - 对接总线 (OCR/人脸/天网/...).
"""
from .bus import (
    AdapterBus,
    Adapter,
    AdapterRequest,
    AdapterResponse,
    AdapterCapability,
)

__all__ = [
    "AdapterBus", "Adapter", "AdapterRequest", "AdapterResponse", "AdapterCapability",
]
