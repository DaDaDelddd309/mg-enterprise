"""
MG Plugin Registry - 动态加载 + 热点插拔.
企业私有云核心: 每个能力 (审核/OCR/人脸/...) 都是独立 plugin, 可运行时注册/卸载.
"""
from __future__ import annotations

import importlib
import importlib.util
import inspect
import json
import sys
import time
import traceback
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable


class PluginType(str, Enum):
    AUDIT = "audit"           # 审核引擎
    REPORT = "report"         # 报告/PPT
    ADAPTER = "adapter"        # 对接适配器 (OCR/人脸/天网/...)
    JUDGE = "judge"            # LLM 裁判
    OPERATOR = "operator"      # 桌面/网络 操作
    WORKFLOW = "workflow"      # 工作流
    HOOK = "hook"              # 钩子
    CUSTOM = "custom"


class PluginStatus(str, Enum):
    REGISTERED = "registered"  # 已注册, 未初始化
    LOADED = "loaded"          # 已加载模块
    ACTIVE = "active"          # 已激活可调用
    ERROR = "error"            # 出错
    DISABLED = "disabled"      # 已禁用


@dataclass
class PluginManifest:
    """Plugin 元数据."""
    name: str
    version: str
    plugin_type: PluginType
    description: str = ""
    author: str = ""
    requires: list[str] = field(default_factory=list)  # 依赖
    config_schema: dict[str, Any] = field(default_factory=dict)  # 配置 schema
    entry_point: str = ""  # 模块路径:obj 名
    file_path: str = ""    # 源文件路径

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "plugin_type": self.plugin_type.value,
            "description": self.description,
            "author": self.author,
            "requires": self.requires,
            "config_schema": self.config_schema,
            "entry_point": self.entry_point,
            "file_path": self.file_path,
        }


@dataclass
class PluginInstance:
    """Plugin 运行时实例."""
    manifest: PluginManifest
    status: PluginStatus = PluginStatus.REGISTERED
    module: Any = None
    instance: Any = None
    config: dict[str, Any] = field(default_factory=dict)
    last_error: str = ""
    load_time_ms: int = 0
    call_count: int = 0
    last_call_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest": self.manifest.to_dict(),
            "status": self.status.value,
            "config": self.config,
            "last_error": self.last_error,
            "load_time_ms": self.load_time_ms,
            "call_count": self.call_count,
            "last_call_ms": self.last_call_ms,
        }


class PluginLoadError(Exception):
    pass


class PluginRegistry:
    """Plugin 注册表 - 动态加载 + 热点插拔核心."""

    def __init__(self) -> None:
        self.plugins: dict[str, PluginInstance] = {}
        self.type_index: dict[PluginType, set[str]] = {t: set() for t in PluginType}
        # Hook listeners: {event_name: [plugin_name, ...]}
        self.hooks: dict[str, list[str]] = {}
        self.history: list[dict[str, Any]] = []

    def register(self, manifest: PluginManifest, config: dict | None = None) -> PluginInstance:
        """注册 plugin (不立即 load)."""
        if manifest.name in self.plugins:
            raise PluginLoadError(f"plugin '{manifest.name}' already registered")
        inst = PluginInstance(
            manifest=manifest,
            status=PluginStatus.REGISTERED,
            config=config or {},
        )
        self.plugins[manifest.name] = inst
        self.type_index[manifest.plugin_type].add(manifest.name)
        self._record("register", manifest.name, {"type": manifest.plugin_type.value})
        return inst

    def register_from_file(
        self,
        file_path: str | Path,
        plugin_name: str,
        plugin_type: PluginType = PluginType.CUSTOM,
        config: dict | None = None,
    ) -> PluginInstance:
        """从 .py 文件注册 plugin (含 manifest_obj 变量)."""
        p = Path(file_path)
        if not p.exists():
            raise PluginLoadError(f"file not found: {p}")
        spec = importlib.util.spec_from_file_location(f"mg_plugin_{plugin_name}", p)
        if not spec or not spec.loader:
            raise PluginLoadError(f"cannot load spec: {p}")
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception as e:
            raise PluginLoadError(f"load failed: {e}\n{traceback.format_exc()}")
        # 找 MANIFEST: 先 module-level, 再遍历 class
        manifest_obj = getattr(mod, "MANIFEST", None)
        if manifest_obj is None:
            # 遍历 module 的 class, 找有 MANIFEST 的
            import inspect as _inspect
            for attr_name in dir(mod):
                attr = getattr(mod, attr_name, None)
                if (_inspect.isclass(attr)
                    and hasattr(attr, "MANIFEST")
                    and isinstance(getattr(attr, "MANIFEST", None), PluginManifest)
                    and getattr(attr.MANIFEST, "name", "") == plugin_name):
                    manifest_obj = attr.MANIFEST
                    break
        if manifest_obj is None:
            # 用传入的 plugin_name + 推测 type
            manifest = PluginManifest(
                name=plugin_name,
                version="0.0.1",
                plugin_type=plugin_type,
                description=getattr(mod, "__doc__", "") or "",
                file_path=str(p),
                entry_point=plugin_name,
            )
        elif isinstance(manifest_obj, PluginManifest):
            manifest = manifest_obj
            manifest.file_path = str(p)
        else:
            raise PluginLoadError(f"MANIFEST must be PluginManifest, got {type(manifest_obj)}")
        inst = self.register(manifest, config=config)
        inst.module = mod
        inst.status = PluginStatus.LOADED
        return inst

    def load(self, name: str) -> PluginInstance:
        """激活 plugin (实例化 entry_point)."""
        inst = self.plugins.get(name)
        if not inst:
            raise PluginLoadError(f"plugin '{name}' not registered")
        if inst.status == PluginStatus.ACTIVE:
            return inst
        t0 = time.time()
        try:
            cls_or_fn = None
            if inst.module is not None:
                # 已从文件加载过: 找 MANIFEST 装饰器注入的类
                # entry_point 默认是类名, 但用了 @plugin 后, cls.MANIFEST = ...
                # 遍历 module 找第一个有 MANIFEST 属性的 class
                for attr_name in dir(inst.module):
                    attr = getattr(inst.module, attr_name, None)
                    if (inspect.isclass(attr)
                        and hasattr(attr, "MANIFEST")
                        and getattr(attr, "MANIFEST", None) is not None
                        and getattr(attr.MANIFEST, "name", "") == name):
                        cls_or_fn = attr
                        break
                if cls_or_fn is None and inst.manifest.entry_point:
                    # 退路: 从 entry_point 名找
                    ep = inst.manifest.entry_point
                    cls_or_fn = getattr(inst.module, ep.rsplit(".", 1)[-1], None)
            else:
                # 从 import 路径加载
                m_path = inst.manifest.entry_point
                if m_path and "." in m_path:
                    mod_path, obj_name = m_path.rsplit(".", 1)
                    inst.module = importlib.import_module(mod_path)
                    cls_or_fn = getattr(inst.module, obj_name, None)
            if cls_or_fn:
                if inspect.isclass(cls_or_fn):
                    inst.instance = cls_or_fn(**inst.config)
                else:
                    inst.instance = cls_or_fn
            inst.status = PluginStatus.ACTIVE
            inst.load_time_ms = int((time.time() - t0) * 1000)
            inst.last_error = ""
        except Exception as e:
            inst.status = PluginStatus.ERROR
            inst.last_error = f"{e}\n{traceback.format_exc()}"
            raise
        self._record("load", name, {"ms": inst.load_time_ms})
        return inst

    def unload(self, name: str) -> bool:
        """卸载 plugin."""
        inst = self.plugins.get(name)
        if not inst:
            return False
        # 解除所有 hook
        for ev, listeners in list(self.hooks.items()):
            if name in listeners:
                listeners.remove(name)
        inst.status = PluginStatus.DISABLED
        inst.instance = None
        self._record("unload", name, {})
        return True

    def reload(self, name: str) -> PluginInstance:
        """重载 (卸载 + 加载)."""
        self.unload(name)
        return self.load(name)

    def get(self, name: str) -> PluginInstance | None:
        return self.plugins.get(name)

    def list_by_type(self, plugin_type: PluginType) -> list[PluginInstance]:
        names = self.type_index.get(plugin_type, set())
        return [self.plugins[n] for n in sorted(names) if n in self.plugins]

    def all_active(self) -> list[PluginInstance]:
        return [p for p in self.plugins.values() if p.status == PluginStatus.ACTIVE]

    def hook(self, event: str, plugin_name: str) -> None:
        """订阅事件."""
        self.hooks.setdefault(event, [])
        if plugin_name not in self.hooks[event]:
            self.hooks[event].append(plugin_name)

    def emit(self, event: str, *args: Any, **kwargs: Any) -> list[Any]:
        """触发事件, 调所有 listener."""
        results: list[Any] = []
        for name in self.hooks.get(event, []):
            inst = self.plugins.get(name)
            if not inst or inst.status != PluginStatus.ACTIVE or not inst.instance:
                continue
            t0 = time.time()
            try:
                if hasattr(inst.instance, "on_" + event):
                    r = getattr(inst.instance, "on_" + event)(*args, **kwargs)
                    results.append(r)
            except Exception as e:
                inst.last_error = f"hook {event}: {e}"
            inst.call_count += 1
            inst.last_call_ms = int((time.time() - t0) * 1000)
        return results

    def _record(self, action: str, name: str, extra: dict) -> None:
        self.history.append({
            "ts": int(time.time() * 1000),
            "action": action,
            "plugin": name,
            **extra,
        })

    def stats(self) -> dict[str, Any]:
        return {
            "total": len(self.plugins),
            "by_status": {
                s.value: sum(1 for p in self.plugins.values() if p.status == s)
                for s in PluginStatus
            },
            "by_type": {
                t.value: len(self.type_index[t]) for t in PluginType
            },
            "total_calls": sum(p.call_count for p in self.plugins.values()),
            "history_len": len(self.history),
        }

    def save(self, path: Path) -> None:
        data = {
            "plugins": {n: p.to_dict() for n, p in self.plugins.items()},
            "hooks": self.hooks,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def load_state(self, path: Path) -> bool:
        if not path.exists():
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return False
        for n, d in data.get("plugins", {}).items():
            m_d = d["manifest"]
            manifest = PluginManifest(
                name=m_d["name"],
                version=m_d["version"],
                plugin_type=PluginType(m_d["plugin_type"]),
                description=m_d.get("description", ""),
                author=m_d.get("author", ""),
                requires=m_d.get("requires", []),
                config_schema=m_d.get("config_schema", {}),
                entry_point=m_d.get("entry_point", ""),
                file_path=m_d.get("file_path", ""),
            )
            self.plugins[n] = PluginInstance(
                manifest=manifest,
                status=PluginStatus.DISABLED,  # 重启后要重新 load
                config=d.get("config", {}),
            )
            self.type_index[manifest.plugin_type].add(manifest.name)
        self.hooks = data.get("hooks", {})
        return True
