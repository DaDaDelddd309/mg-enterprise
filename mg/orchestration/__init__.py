"""MG_MGX 天机 OS 调度 (明星机制 #3) 统一导出.

使用:
    from mg.orchestration import TianjiOrchestrator, LuoshuPosition, MGProject

    orch = TianjiOrchestrator()

    # 调度单个 workflow
    result = orch.dispatch("weather_query", "shell")
    print(f"位置: {result['position']}, 配额: {result['quota']:.2f}, 跑: {result['should_run']}")

    # 批量 + 8 轴守恒验证
    workflows = [
        {"name": "weather_query", "operator": "shell"},
        {"name": "github_repo", "operator": "browser"},
        {"name": "audio_transcribe", "operator": "audio"},
        {"name": "image_ocr", "operator": "vision"},
    ]
    validation = orch.validate_workflow_dispatch(workflows)
    print(f"\\n8 轴守恒: {validation['conservation']['summary']}")
"""

# noqa: A-G01 (god module by design)

from mg.orchestration.tianji import (
    LUOSHU_WEIGHT,
    OPERATOR_ROLE_MAP,
    ConservationState,
    ConstraintValidator,
    LuoshuPosition,
    MGProject,
    OperatorRole,
    QuotaCalculator,
    TianjiOrchestrator,
)

__all__ = [
    "LuoshuPosition",
    "LUOSHU_WEIGHT",
    "MGProject",
    "OperatorRole",
    "OPERATOR_ROLE_MAP",
    "ConservationState",
    "QuotaCalculator",
    "ConstraintValidator",
    "TianjiOrchestrator",
]
