"""配置系统 (基于 pydantic-settings).

设计:
    - 三层配置: defaults < config.toml < 环境变量 < 命令行参数
    - 用 pydantic-settings 自动加载 .env 和 env vars
    - 配置项强类型 + 校验 (启动时 fail-fast)
    - 支持 profile (dev / prod / test)
    - 敏感配置 (API key) 不写日志
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import os
import sys
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from mg import PROJECT_ROOT, DATA_DIR


class Environment(str, Enum):
    """运行环境."""

    DEVELOPMENT = "dev"
    PRODUCTION = "prod"
    TEST = "test"


class LogConfig(BaseSettings):
    """日志配置."""

    level: str = Field(default="INFO", description="DEBUG / INFO / WARNING / ERROR / CRITICAL")
    format: str = Field(default="json", description="json (结构化) / text (人读)")
    output: str = Field(default="both", description="stdout / file / both")
    file_path: Path = Field(default=PROJECT_ROOT / "logs" / "mg.log")
    rotation: str = Field(default="100MB", description="按大小 / 时间轮转")
    retention: str = Field(default="30 days", description="日志保留期")

    @field_validator("level")
    @classmethod
    def _check_level(cls, v: str) -> str:
        v = v.upper()
        if v not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ValueError(f"Invalid log level: {v}")
        return v


class LLMConfig(BaseSettings):
    """本地 LLM 配置 (基于 LM Studio OpenAI 兼容协议)."""

    enabled: bool = Field(default=True)
    base_url: str = Field(default="http://localhost:1234/v1")
    api_key: SecretStr = Field(default=SecretStr("not-needed"))
    default_model: str = Field(default="qwen2.5-0.5b-instruct")
    fallback_models: list[str] = Field(
        default_factory=lambda: ["qwen2.5-3b-instruct", "qwen2.5-7b-instruct"]
    )
    timeout_seconds: float = Field(default=30.0, gt=0)
    max_retries: int = Field(default=3, ge=0)
    context_window: int = Field(default=32768, ge=1024)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)

    model_config = SettingsConfigDict(
        env_prefix="MG_LLM_",
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


class BrowserConfig(BaseSettings):
    """浏览器配置 (Playwright)."""

    default_browser: str = Field(default="msedge", description="msedge / chrome / chromium")
    headless: bool = Field(default=False)
    user_data_dir: Path = Field(default=PROJECT_ROOT / ".cache" / "browser")
    viewport_width: int = Field(default=1920, ge=800)
    viewport_height: int = Field(default=1080, ge=600)
    timeout_ms: int = Field(default=30000, ge=1000)

    model_config = SettingsConfigDict(env_prefix="MG_BROWSER_", extra="ignore")


class DetectiveConfig(BaseSettings):
    """侦探模块配置."""

    default_stealth_level: int = Field(default=2, ge=0, le=4)
    max_stealth_level: int = Field(default=4, ge=0, le=4)
    cooldown_min_seconds: float = Field(default=3.0, ge=0)
    cooldown_max_seconds: float = Field(default=10.0, ge=0)
    proxy_enabled: bool = Field(default=False)
    proxy_rotate_interval: int = Field(default=10, ge=1)
    mouse_curve_points: int = Field(default=20, ge=5)
    keyboard_min_delay_ms: int = Field(default=50, ge=10)
    keyboard_max_delay_ms: int = Field(default=300, ge=10)

    @field_validator("cooldown_max_seconds")
    @classmethod
    def _check_cooldown(cls, v: float, info: Any) -> float:
        if "cooldown_min_seconds" in info.data and v < info.data["cooldown_min_seconds"]:
            raise ValueError("cooldown_max_seconds must be >= cooldown_min_seconds")
        return v

    model_config = SettingsConfigDict(env_prefix="MG_DETECTIVE_", extra="ignore")


class SecretaryConfig(BaseSettings):
    """秘书层配置."""

    enabled: bool = Field(default=True)
    max_parallel_tasks: int = Field(default=4, ge=1, le=16)
    max_steps_per_task: int = Field(default=50, ge=1)
    task_timeout_minutes: int = Field(default=30, ge=1)
    auto_recover: bool = Field(default=True)
    auto_recover_max_attempts: int = Field(default=3, ge=1)
    notification_channels: list[str] = Field(
        default_factory=lambda: ["terminal", "log_file"]
    )

    model_config = SettingsConfigDict(env_prefix="MG_SECRETARY_", extra="ignore")


class RenderConfig(BaseSettings):
    """渲染输出配置."""

    terminal_theme: str = Field(default="dark", description="dark / light / auto")
    markdown_default_style: str = Field(default="github")
    map_provider: str = Field(default="osm", description="osm (无 key) / amap (高德, 需 key)")
    html_template_dir: Path = Field(default=PROJECT_ROOT / "mg" / "render" / "templates")

    model_config = SettingsConfigDict(env_prefix="MG_RENDER_", extra="ignore")


class PathConfig(BaseSettings):
    """路径配置."""

    project_root: Path = Field(default=PROJECT_ROOT)
    logs_dir: Path = Field(default=PROJECT_ROOT / "logs")
    outputs_dir: Path = Field(default=PROJECT_ROOT / "outputs")
    cache_dir: Path = Field(default=PROJECT_ROOT / ".cache")
    data_dir: Path = Field(default=DATA_DIR)
    skills_dir: Path = Field(default=PROJECT_ROOT / "mg" / "skills")
    plugins_dir: Path = Field(default=PROJECT_ROOT / "mg" / "plugins")

    model_config = SettingsConfigDict(env_prefix="MG_PATH_", extra="ignore")


class MGSettings(BaseSettings):
    """MG 全局配置 (根)."""

    environment: Environment = Field(default=Environment.DEVELOPMENT)
    debug: bool = Field(default=False)
    locale: str = Field(default="zh-CN")

    # 子配置
    log: LogConfig = Field(default_factory=LogConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    browser: BrowserConfig = Field(default_factory=BrowserConfig)
    detective: DetectiveConfig = Field(default_factory=DetectiveConfig)
    secretary: SecretaryConfig = Field(default_factory=SecretaryConfig)
    render: RenderConfig = Field(default_factory=RenderConfig)
    path: PathConfig = Field(default_factory=PathConfig)

    model_config = SettingsConfigDict(
        env_prefix="MG_",
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    def to_safe_dict(self) -> dict[str, Any]:
        """导出为 dict (敏感字段脱敏)."""
        d = self.model_dump()
        # 脱敏 API key
        if "llm" in d and "api_key" in d["llm"]:
            d["llm"]["api_key"] = "***REDACTED***"
        return d


# 全局配置单例
_settings: Optional[MGSettings] = None


def get_settings() -> MGSettings:
    """获取全局配置 (懒加载单例).

    用法:
        from mg.config.settings import get_settings
        cfg = get_settings()
        print(cfg.llm.base_url)
    """
    global _settings
    if _settings is None:
        _settings = MGSettings()
    return _settings


def reload_settings() -> MGSettings:
    """重新加载配置 (用于测试或配置热更新)."""
    global _settings
    _settings = MGSettings()
    return _settings


__all__ = [
    "Environment",
    "LogConfig",
    "LLMConfig",
    "BrowserConfig",
    "DetectiveConfig",
    "SecretaryConfig",
    "RenderConfig",
    "PathConfig",
    "MGSettings",
    "get_settings",
    "reload_settings",
]
