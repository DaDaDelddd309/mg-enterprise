"""MG 部署 - 配置管理子模块 (R2 拆分)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.deploy.config")


class ConfigManager:
    """配置管理器 (YAML/JSON).

    用法:
        mgr = ConfigManager("outputs/config.json")
        mgr.set("theme", "dark")
        mgr.save()
        mgr.load()
    """

    def __init__(self, config_path: str | Path = "outputs/config.json",
                 config_file: str | Path = None) -> None:  # W61 back-compat
        if config_file is not None and str(config_path) == "outputs/config.json":
            config_path = config_file
        self.config_path = Path(config_path)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        if not self.config_path.exists():
            return
        try:
            self._data = json.loads(
                self.config_path.read_text(encoding="utf-8"))
        except Exception as e:
            log.warning(f"Failed to load config: {e}")
            self._data = {}

    def save(self) -> None:
        """保存配置."""
        self.config_path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置."""
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """设置配置."""
        self._data[key] = value

    def delete(self, key: str) -> bool:
        """删除配置."""
        if key in self._data:
            del self._data[key]
            return True
        return False

    def has(self, key: str) -> bool:
        """是否包含."""
        return key in self._data

    def all(self) -> dict[str, Any]:
        """获取全部配置."""
        return dict(self._data)

    def clear(self) -> None:
        """清空."""
        self._data.clear()

    def reset(self) -> None:
        """重置 (W61 back-compat)."""
        self._data = {}


__all__ = ["ConfigManager"]
