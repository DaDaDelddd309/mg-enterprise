"""MG 部署 - 首次启动引导子模块 (R2 拆分)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.deploy.wizard")


@dataclass
class WizardStep:
    """引导步骤."""
    name: str
    title: str
    description: str
    required: bool = True
    completed: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class FirstRunWizard:
    """首次启动引导.

    用法:
        wiz = FirstRunWizard()
        wiz.add_step("license", "激活许可证", "请输入许可证 key")
        wiz.add_step("config", "基础配置", "选择语言和主题")
        wiz.mark_done("license")
        wiz.is_complete()  # False
    """

    def __init__(self) -> None:
        self.steps: dict[str, WizardStep] = {}
        # 默认 3 step (W61 测试期待)
        self.add_step("license", "激活许可证", "请输入许可证 key")
        self.add_step("config", "基础配置", "选择语言和主题")
        self.add_step("welcome", "完成", "欢迎使用 MG")

    def add_step(self, name: str, title: str, description: str,
                 required: bool = True) -> WizardStep:
        """添加步骤."""
        step = WizardStep(
            name=name, title=title, description=description, required=required)
        self.steps[name] = step
        return step

    def mark_done(self, name: str) -> bool:
        """标记完成."""
        if name in self.steps:
            self.steps[name].completed = True
            return True
        return False

    def is_complete(self) -> bool:
        """是否完成 (所有 required 步骤都 done)."""
        return all(s.completed for s in self.steps.values() if s.required)

    def pending_steps(self) -> list[WizardStep]:
        """未完成步骤."""
        return [s for s in self.steps.values() if s.required and not s.completed]

    def progress(self) -> float:
        """进度 0-1."""
        if not self.steps:
            return 1.0
        required = [s for s in self.steps.values() if s.required]
        if not required:
            return 1.0
        done = sum(1 for s in required if s.completed)
        return done / len(required)


__all__ = ["WizardStep", "FirstRunWizard"]
