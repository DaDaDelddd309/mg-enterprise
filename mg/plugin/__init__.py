"""
mg.plugin - 企业级 Plugin 框架 (面向私有云 + 模块化接入).
"""
from __future__ import annotations

from .registry import (
    PluginRegistry,
    PluginManifest,
    PluginInstance,
    PluginType,
    PluginStatus,
    PluginLoadError,
)


def plugin(
    name: str,
    plugin_type: PluginType = PluginType.CUSTOM,
    version: str = "0.1.0",
    description: str = "",
    author: str = "",
    requires: list[str] | None = None,
    config_schema: dict | None = None,
    entry_point: str | None = None,
):
    """装饰器: 把类注册为 plugin 模板."""
    def deco(cls):
        cls.MANIFEST = PluginManifest(
            name=name,
            version=version,
            plugin_type=plugin_type,
            description=description or (cls.__doc__ or ""),
            author=author,
            requires=requires or [],
            config_schema=config_schema or {},
            entry_point=entry_point or cls.__name__,
        )
        return cls
    return deco


__all__ = [
    "PluginRegistry",
    "PluginManifest",
    "PluginInstance",
    "PluginType",
    "PluginStatus",
    "PluginLoadError",
    "plugin",
]
