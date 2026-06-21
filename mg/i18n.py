"""MG i18n (W3 D3).

国际化 / 本地化 - 跟人类用户习惯对齐:
    - 自动检测系统语言 (Windows API / env / locale)
    - 中文 zh-CN 默认 (何总是中国用户)
    - 英文 en fallback
    - 支持 {var} 插值
    - 支持 plural (单复数)
    - 翻译放 JSON (社区可贡献)

用法:
    from mg.i18n import _, t, set_locale
    set_locale("zh-CN")
    print(_("hello"))  # 你好
    print(t("welcome", name="何总"))  # 欢迎, 何总
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import locale
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.i18n")


# 内置翻译 (避免启动时找不到文件)
_BUILTIN_TRANSLATIONS: dict[str, dict[str, str]] = {
    "zh-CN": {
        # 通用
        "hello": "你好",
        "welcome": "欢迎, {name}",
        "goodbye": "再见",
        "yes": "是",
        "no": "否",
        "ok": "确定",
        "cancel": "取消",
        "save": "保存",
        "delete": "删除",
        "edit": "编辑",
        "create": "创建",
        "update": "更新",
        "loading": "加载中...",
        "success": "成功",
        "failed": "失败",
        "error": "错误",
        "warning": "警告",
        "info": "提示",
        "confirm": "确认",
        "yes_or_no": "是否继续? [y/n]",
        # 错误
        "error.not_found": "未找到: {name}",
        "error.permission": "权限不足: {path}",
        "error.network": "网络错误: {msg}",
        "error.timeout": "超时: {op}",
        "error.invalid_params": "参数错误: {msg}",
        # 操作
        "op.start": "开始: {name}",
        "op.running": "执行中: {name}",
        "op.done": "完成: {name} ({duration})",
        "op.failed": "失败: {name} ({error})",
        "op.cancelled": "已取消: {name}",
        # Operator
        "operator.not_found": "操作员未找到: {name}",
        "operator.timeout": "操作员超时: {name}",
        # Skill
        "skill.added": "已添加技能: {name}",
        "skill.removed": "已删除技能: {name}",
        "skill.not_found": "技能未找到: {name}",
        # Hooks
        "hook.cancelled": "操作已取消: {reason}",
        # Plan Mode
        "plan.created": "计划已创建: {id}",
        "plan.approved": "计划已批准",
        "plan.rejected": "计划已拒绝",
        "plan.executing": "执行计划: {id}",
        # Feedback
        "feedback.thanks": "感谢反馈!",
        "feedback.skip": "已跳过",
        # 部署
        "deploy.first_run": "首次运行, 激活 30 天试用...",
        "deploy.activated": "已激活: {tier}",
        "deploy.expired": "许可证已过期",
        # 时间
        "time.just_now": "刚刚",
        "time.minutes_ago": "{n} 分钟前",
        "time.hours_ago": "{n} 小时前",
        "time.days_ago": "{n} 天前",
    },
    "en": {
        "hello": "Hello",
        "welcome": "Welcome, {name}",
        "goodbye": "Goodbye",
        "yes": "Yes",
        "no": "No",
        "ok": "OK",
        "cancel": "Cancel",
        "save": "Save",
        "delete": "Delete",
        "edit": "Edit",
        "create": "Create",
        "update": "Update",
        "loading": "Loading...",
        "success": "Success",
        "failed": "Failed",
        "error": "Error",
        "warning": "Warning",
        "info": "Info",
        "confirm": "Confirm",
        "yes_or_no": "Continue? [y/n]",
        "error.not_found": "Not found: {name}",
        "error.permission": "Permission denied: {path}",
        "error.network": "Network error: {msg}",
        "error.timeout": "Timeout: {op}",
        "error.invalid_params": "Invalid params: {msg}",
        "op.start": "Start: {name}",
        "op.running": "Running: {name}",
        "op.done": "Done: {name} ({duration})",
        "op.failed": "Failed: {name} ({error})",
        "op.cancelled": "Cancelled: {name}",
        "operator.not_found": "Operator not found: {name}",
        "operator.timeout": "Operator timeout: {name}",
        "skill.added": "Skill added: {name}",
        "skill.removed": "Skill removed: {name}",
        "skill.not_found": "Skill not found: {name}",
        "hook.cancelled": "Operation cancelled: {reason}",
        "plan.created": "Plan created: {id}",
        "plan.approved": "Plan approved",
        "plan.rejected": "Plan rejected",
        "plan.executing": "Executing plan: {id}",
        "feedback.thanks": "Thanks for your feedback!",
        "feedback.skip": "Skipped",
        "deploy.first_run": "First run, activating 30-day trial...",
        "deploy.activated": "Activated: {tier}",
        "deploy.expired": "License expired",
        "time.just_now": "just now",
        "time.minutes_ago": "{n} minutes ago",
        "time.hours_ago": "{n} hours ago",
        "time.days_ago": "{n} days ago",
    },
}


# ============================================================
# LocaleManager
# ============================================================


@dataclass
class LocaleManager:
    """Locale 管理器 (单例)."""

    _instance: Optional["LocaleManager"] = None
    _lock = threading.Lock()

    current_locale: str = "zh-CN"
    fallback_locale: str = "en"
    custom_translations: dict[str, dict[str, str]] = field(default_factory=dict)

    def __new__(cls) -> "LocaleManager":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance.current_locale = "zh-CN"
                    cls._instance.fallback_locale = "en"
                    cls._instance.custom_translations = {}
                    cls._instance._init_locale()
                    cls._instance._load_custom()
        return cls._instance

    def __init__(self) -> None:
        # 防止 dataclass 自动 __init__ 覆盖单例字段
        pass

    def _init_locale(self) -> None:
        """自动检测系统 locale."""
        # 1. env MG_LOCALE 优先
        env_locale = os.environ.get("MG_LOCALE")
        if env_locale:
            self.current_locale = env_locale
            return
        # 2. 系统 locale
        try:
            sys_locale = locale.getlocale()[0] or locale.getdefaultlocale()[0] or ""
            if sys_locale:
                if sys_locale.startswith("zh"):
                    self.current_locale = "zh-CN"
                elif sys_locale.startswith("en"):
                    self.current_locale = "en"
                else:
                    # 尝试直接匹配
                    if sys_locale in _BUILTIN_TRANSLATIONS:
                        self.current_locale = sys_locale
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        # 3. Windows API (更准)
        if os.name == "nt":
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                lang_id = kernel32.GetUserDefaultUILanguage()
                primary = lang_id & 0x3FF
                if primary == 0x04:  # zh
                    self.current_locale = "zh-CN"
                elif primary == 0x09:  # en
                    self.current_locale = "en"
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        log.info(f"Locale detected: {self.current_locale}")

    def _load_custom(self) -> None:
        """加载用户自定义翻译."""
        try:
            from mg import DATA_DIR
            i18n_dir = DATA_DIR / "i18n"
            if not i18n_dir.exists():
                return
            for f in i18n_dir.glob("*.json"):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    locale_name = f.stem
                    if locale_name not in self.custom_translations:
                        self.custom_translations[locale_name] = {}
                    self.custom_translations[locale_name].update(data)
                except Exception as e:
                    log.warning(f"Failed to load custom i18n {f}: {e}")
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
    def set_locale(self, locale_name: str) -> None:
        """切换 locale."""
        self.current_locale = locale_name
        log.info(f"Locale changed to: {locale_name}")

    def get(self, key: str, locale: Optional[str] = None, **kwargs: Any) -> str:
        """获取翻译."""
        loc = locale or self.current_locale
        # 1. 自定义优先
        if loc in self.custom_translations and key in self.custom_translations[loc]:
            text = self.custom_translations[loc][key]
        # 2. 内置
        elif loc in _BUILTIN_TRANSLATIONS and key in _BUILTIN_TRANSLATIONS[loc]:
            text = _BUILTIN_TRANSLATIONS[loc][key]
        # 3. fallback locale
        elif self.fallback_locale in _BUILTIN_TRANSLATIONS and key in _BUILTIN_TRANSLATIONS[self.fallback_locale]:
            text = _BUILTIN_TRANSLATIONS[self.fallback_locale][key]
        else:
            # 4. 返回 key
            return key
        # 插值
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError):
                return text
        return text

    def plural(self, key_singular: str, key_plural: str, n: int, **kwargs: Any) -> str:
        """复数 (n=1 -> singular, else plural)."""
        key = key_singular if n == 1 else key_plural
        kwargs["n"] = n
        return self.get(key, **kwargs)

    def available_locales(self) -> list[str]:
        """可用 locale 列表."""
        all_locales = set(_BUILTIN_TRANSLATIONS.keys())
        all_locales.update(self.custom_translations.keys())
        return sorted(all_locales)


# ============================================================
# 公共 API
# ============================================================


def get_locale_manager() -> LocaleManager:
    return LocaleManager()


def set_locale(locale_name: str) -> None:
    get_locale_manager().set_locale(locale_name)


def get_current_locale() -> str:
    return get_locale_manager().current_locale


def _(key: str, **kwargs: Any) -> str:
    """shorthand for get."""
    return get_locale_manager().get(key, **kwargs)


def t(key: str, **kwargs: Any) -> str:
    """shorthand for get (translate)."""
    return get_locale_manager().get(key, **kwargs)


__all__ = [
    "LocaleManager",
    "get_locale_manager",
    "set_locale",
    "get_current_locale",
    "_",
    "t",
]
