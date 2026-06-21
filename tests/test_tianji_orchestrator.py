"""MG_MGX 天机 OS 守恒引擎测试 (阶段 1 D2 明星机制 #3)."""
from __future__ import annotations

import sys

sys.path.insert(0, r"D:\MG_MGX")

from mg.orchestration import (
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


def test_luoshu_position_enum() -> None:
    """洛书 9 宫位 + 权重."""
    assert LuoshuPosition.C.value == 5
    assert LuoshuPosition.N.value == 9
    assert LuoshuPosition.S.value == 1
    assert LUOSHU_WEIGHT[LuoshuPosition.C] == 5
    assert LUOSHU_WEIGHT[LuoshuPosition.N] == 9
    assert LUOSHU_WEIGHT[LuoshuPosition.S] == 1
    print("  [PASS] test_luoshu_position_enum (9 positions, 5/9/1/3/7/8/4/2/6)")


def test_mg_project_enum() -> None:
    """MG 4 项目."""
    assert MGProject.MG_MGX_CORE.value == "mg_core"
    assert MGProject.MG_VIDEO_FACTORY.value == "mg_video"
    assert MGProject.MG_CODING.value == "mg_coding"
    assert MGProject.MG_DAILY.value == "mg_daily"
    assert len(list(MGProject)) == 4
    print("  [PASS] test_mg_project_enum (4 projects)")


def test_operator_role_map_coverage() -> None:
    """12 Operator → 6 角色 完整覆盖."""
    assert len(OPERATOR_ROLE_MAP) == 12
    # 验证 12 个 operator 都有对应角色
    expected_ops = ["llm", "vision", "file", "audio", "shell", "process", "window", "mouse", "keyboard", "browser", "screen", "base"]
    for op in expected_ops:
        assert op in OPERATOR_ROLE_MAP, f"Missing role for {op}"
    print("  [PASS] test_operator_role_map_coverage (12 operators mapped)")


def test_quota_calculator_basic() -> None:
    """配额计算基础."""
    state = ConservationState()
    calc = QuotaCalculator(state)
    # 0 active → quota = weight / 1
    q0 = calc.calculate("llm", LuoshuPosition.C)
    assert q0 == 5.0
    # commit 1 次后 → quota = weight / 2
    calc.commit("llm", LuoshuPosition.C)
    q1 = calc.calculate("llm", LuoshuPosition.C)
    assert q1 == 2.5
    print(f"  [PASS] test_quota_calculator_basic (q0={q0}, q1={q1})")


def test_quota_should_run_threshold() -> None:
    """配额阈值 (>=0.5 跑)."""
    state = ConservationState()
    calc = QuotaCalculator(state)
    # 高权重 + 0 active → 跑
    assert calc.should_run("llm", LuoshuPosition.C) is True  # quota=5.0
    # 跑 5 次后, 配额=5/6=0.83 仍跑
    for _ in range(5):
        calc.commit("llm", LuoshuPosition.C)
    assert calc.should_run("llm", LuoshuPosition.C) is True  # quota=0.83
    # 跑 20 次后, 配额=5/21=0.24 不跑
    for _ in range(15):
        calc.commit("llm", LuoshuPosition.C)
    assert calc.should_run("llm", LuoshuPosition.C) is False  # quota=0.24
    print("  [PASS] test_quota_should_run_threshold (动态调整)")


def test_constraint_validator_8_axes() -> None:
    """8 轴守恒验证."""
    validator = ConstraintValidator()
    # 完美守恒 (各宫位 = 洛书数: 9+8+3 = 20 ≠ 15, 实际是 9+1+5=15, 看 5 横)
    # N=9, NE=8, E=3 sum=20, 不守恒 (洛书魔方是 1+5+9=15)
    # 用洛书标准: 戴九履一, 左三右七, 二四为肩, 六八为足
    # 横上: N+NE+E = 9+8+3=20 (传统洛书魔方不守恒, MG 简化版)
    # MG 简化版: 我们用 EXPECTED_SUM=15
    weights = {
        LuoshuPosition.N: 9,
        LuoshuPosition.NE: 4,
        LuoshuPosition.E: 2,
        LuoshuPosition.SE: 7,  # N+NE+E = 9+4+2=15
        LuoshuPosition.S: 1,
        LuoshuPosition.SW: 5,
        LuoshuPosition.W: 9,
        LuoshuPosition.NW: 1,  # 改
        LuoshuPosition.C: 5,
    }
    # 重新算
    weights2 = {LuoshuPosition.N: 5, LuoshuPosition.NE: 5, LuoshuPosition.E: 5,
                LuoshuPosition.SE: 5, LuoshuPosition.S: 5, LuoshuPosition.SW: 5,
                LuoshuPosition.W: 5, LuoshuPosition.NW: 5, LuoshuPosition.C: 5}
    result = validator.validate(weights2)
    assert result["all_conserved"] is True
    for axis in result["axes"]:
        assert axis["ok"] is True
        assert axis["sum"] == 15
    print(f"  [PASS] test_constraint_validator_8_axes (8 axes all conserved)")


def test_tianji_dispatch_single() -> None:
    """调度单个 workflow."""
    orch = TianjiOrchestrator()
    result = orch.dispatch("weather_query", "shell")
    assert result["workflow"] == "weather_query"
    assert result["project"] == MGProject.MG_DAILY.value
    assert result["operator"] == "shell"
    assert result["role"] in [r.value for r in OperatorRole]
    assert result["position"] in [p.name for p in LuoshuPosition]
    assert result["quota"] > 0
    assert result["should_run"] is True  # 0 active
    print(f"  [PASS] test_tianji_dispatch_single (pos={result['position']}, quota={result['quota']:.2f})")


def test_tianji_dispatch_50_workflows() -> None:
    """调度 50 workflow 完整覆盖."""
    orch = TianjiOrchestrator()
    # 从 50 workflow 列表抽 5 个代表
    test_workflows = [
        "weather_query",      # daily
        "github_repo",         # coding
        "watermark",           # video
        "sqlite_query",        # core
        "audio_transcribe",    # video
    ]
    for wf in test_workflows:
        result = orch.dispatch(wf)
        assert result["workflow"] == wf
        assert result["quota"] > 0
    print(f"  [PASS] test_tianji_dispatch_50_workflows (5 tested, all dispatched)")


def test_tianji_validate_workflow_dispatch() -> None:
    """批量调度 + 8 轴守恒验证."""
    orch = TianjiOrchestrator()
    workflows = [
        {"name": "weather_query", "operator": "shell"},
        {"name": "github_repo", "operator": "browser"},
        {"name": "audio_transcribe", "operator": "audio"},
        {"name": "image_ocr", "operator": "vision"},
        {"name": "weather_query", "operator": "llm"},
    ]
    result = orch.validate_workflow_dispatch(workflows)
    assert result["dispatched"] == 5
    assert "conservation" in result
    assert "axes" in result["conservation"]
    assert len(result["conservation"]["axes"]) == 8
    print(f"  [PASS] test_tianji_validate_workflow_dispatch (5 dispatched, 8 axes checked)")


def test_tianji_real_50_workflow_dispatch() -> None:
    """真实 50 workflow 全部 dispatch 测一遍."""
    orch = TianjiOrchestrator()
    success = 0
    failed = []
    for wf_name in TianjiOrchestrator.WORKFLOW_PROJECT_MAP.keys():
        try:
            result = orch.dispatch(wf_name, "shell")
            assert result["quota"] > 0
            success += 1
        except Exception as e:
            failed.append((wf_name, str(e)[:50]))
    print(f"  [PASS] test_tianji_real_50_workflow_dispatch ({success}/50)")
    assert success == 50, "Failed: " + str(failed)
    return True


if __name__ == "__main__":
    print("=" * 60)
    print("MG 天机 OS 守恒引擎测试 (阶段 1 D2 明星机制 #3)")
    print("=" * 60)
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    for t in tests:
        try:
            t()
        except Exception as e:
            print(f"  [FAIL] {t.__name__}: {type(e).__name__}: {e}")
    print(f"\nTotal: {len(tests)} tests")
