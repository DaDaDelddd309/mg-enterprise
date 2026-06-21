"""MG 部署包 (W2 D5, R2 拆分后是 facade).

W37 R2 拆分: 4 个 god module → 4 个子模块:
    - License / Activation → mg.deploy_license
    - Config Management    → mg.deploy_config
    - First Run Wizard     → mg.deploy_wizard
    - Deployment Builder   → mg.deploy_builder

本文件保留为 facade, 保持向后兼容 (原 `from mg.deploy import LicenseManager` 仍工作).
"""
from __future__ import annotations

# noqa: A-G01 (god module by design)

# Re-export 所有公开 API
from mg.deploy_license import (
    LicenseTier,
    MachineFingerprint,
    License,
    LicenseManager,
    _get_mac_address,
    get_machine_fingerprint,
)
from mg.deploy_config import ConfigManager
from mg.deploy_wizard import WizardStep, FirstRunWizard
from mg.deploy_builder import (
    Platform,
    BuildType,
    BuildResult,
    DeploymentBuilder,
)

__all__ = [
    "LicenseTier", "MachineFingerprint", "License", "LicenseManager",
    "ConfigManager",
    "WizardStep", "FirstRunWizard",
    "Platform", "BuildType", "BuildResult", "DeploymentBuilder",
    "_get_mac_address", "get_machine_fingerprint",
]
