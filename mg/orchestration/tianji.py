"""MG_MGX 天机 OS 守恒引擎 (明星机制 #3) - 阶段 1 D2 续.

设计:
- 复用天机 OS Conservation Engine v12 (洛书 9 宫位 + 6 角色 + 4 项目)
- 把 50 workflow 映射到 9 宫位, 6 角色 (12 Operator 对应)
- 守恒引擎自动平衡负载 + 触发因果传播
- 比 Claude Code/OpenClaw 的简单 DAG 强在: 基于洛书守恒约束, 不是线性

天机 OS 真有 (F:\\HeZong\\tianji_os\\tianji_conservation_engine.py):
- LuoshuPosition (9 宫位): C/N/NE/E/SE/S/SW/W/NW
- Role (6 角色): DIRECTOR/ART_DIRECTOR/EDITOR/MUSIC_DIRECTOR/SCRIPTWRITER/Default
- Project (4 项目): VIDEO_FACTORY/CC_VOICE/...
- ConstraintValidation (8 轴): 横/竖/对角守恒
- QuotaCalculator: 配额 = LUOSHU_WEIGHT[pos] / (active_count + 1)

MG 版: 简化到本地可跑, 5 个核心类
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class LuoshuPosition(Enum):
    """洛书 9 宫位.

    N=北, NE=东北, E=东, SE=东南, S=南, SW=西南, W=西, NW=西北, C=中宫
    洛书数: 戴九履一, 左三右七, 二四为肩, 六八为足, 五居中央
    """
    C = 5   # 中宫 (5)
    N = 9   # 北 (9)
    NE = 8  # 东北 (8)
    E = 3   # 东 (3)
    SE = 4  # 东南 (4)
    S = 1   # 南 (1)
    SW = 2  # 西南 (2)
    W = 7   # 西 (7)
    NW = 6  # 西北 (6)


# 洛书魔方权重 (每宫位的"份量")
LUOSHU_WEIGHT = {
    LuoshuPosition.C: 5,    # 中宫最重
    LuoshuPosition.N: 9,    # 戴九
    LuoshuPosition.NE: 8,   # 左三右七 -> NE=8 (但传统洛书 E=3 W=7, 我们简化 NE=8)
    LuoshuPosition.E: 3,
    LuoshuPosition.SE: 4,
    LuoshuPosition.S: 1,    # 履一
    LuoshuPosition.SW: 2,
    LuoshuPosition.W: 7,
    LuoshuPosition.NW: 6,
}


class MGProject(Enum):
    """MG_MGX 4 大项目 (替代天机的 4 项目)."""
    MG_MGX_CORE = "mg_core"            # 中宫: 核心 Operator/Workflow
    MG_VIDEO_FACTORY = "mg_video"      # 视频工厂方向
    MG_CODING = "mg_coding"            # 编程方向
    MG_DAILY = "mg_daily"              # 日常助手方向


# 12 Operator → 6 角色 映射
class OperatorRole(Enum):
    """Operator 对应 6 角色."""
    DIRECTOR = "director"          # 指挥: LLM Operator
    ART_DIRECTOR = "art"          # 视觉: Vision Operator
    SCRIPTWRITER = "script"        # 文本: File Operator (读)
    MUSIC_DIRECTOR = "music"       # 音频: Audio Operator
    EDITOR = "editor"              # 编辑: Shell Operator
    PRODUCER = "producer"          # 综合: Process/Window/Mouse/Keyboard/Browser/Screen


# 12 Operator → 6 角色 映射表
OPERATOR_ROLE_MAP = {
    "llm": OperatorRole.DIRECTOR,
    "vision": OperatorRole.ART_DIRECTOR,
    "file": OperatorRole.SCRIPTWRITER,
    "audio": OperatorRole.MUSIC_DIRECTOR,
    "shell": OperatorRole.EDITOR,
    "process": OperatorRole.PRODUCER,
    "window": OperatorRole.PRODUCER,
    "mouse": OperatorRole.PRODUCER,
    "keyboard": OperatorRole.PRODUCER,
    "browser": OperatorRole.PRODUCER,
    "screen": OperatorRole.ART_DIRECTOR,
    "base": OperatorRole.DIRECTOR,
}


@dataclass
class ConservationState:
    """守恒状态."""
    active_count: dict[str, int] = field(default_factory=dict)  # operator_name -> active count
    quota: dict[str, float] = field(default_factory=dict)  # operator_name -> quota
    last_committed: list[str] = field(default_factory=list)  # 最近 commit 顺序


class QuotaCalculator:
    """配额计算器 - 天机 OS Conservation Engine v12 核心.

    公式: quota = LUOSHU_WEIGHT[pos] / (active_count + 1)
    越活跃的 operator 配额越低, 越不活跃的配额越高 (平衡)
    """

    def __init__(self, state: ConservationState) -> None:
        self.state = state

    def calculate(self, operator_name: str, position: LuoshuPosition) -> float:
        """计算 operator 的当前配额."""
        active = self.state.active_count.get(operator_name, 0)
        return LUOSHU_WEIGHT[position] / (active + 1)

    def should_run(self, operator_name: str, position: LuoshuPosition, threshold: float = 0.5) -> bool:
        """operator 是否应该跑 (配额超过阈值)."""
        quota = self.calculate(operator_name, position)
        return quota >= threshold

    def commit(self, operator_name: str, position: LuoshuPosition) -> None:
        """提交后更新状态."""
        self.state.active_count[operator_name] = self.state.active_count.get(operator_name, 0) + 1
        self.state.last_committed.append(operator_name)
        # 限制历史长度
        if len(self.state.last_committed) > 100:
            self.state.last_committed = self.state.last_committed[-50:]

    def balance_report(self) -> dict[str, Any]:
        """平衡报告: 各 operator 配额和活跃度."""
        report = {}
        for op_name, active in self.state.active_count.items():
            pos_name = "C"  # 默认中宫
            # 找 operator 对应的角色, 角色映射到位置
            role = OPERATOR_ROLE_MAP.get(op_name, OperatorRole.DIRECTOR)
            pos = self._role_to_position(role)
            quota = self.calculate(op_name, pos)
            report[op_name] = {
                "role": role.value,
                "position": pos.name,
                "active_count": active,
                "quota": quota,
                "balance": "balanced" if quota >= 1.0 else ("underused" if quota > 5 else "overloaded"),
            }
        return report

    def _role_to_position(self, role: OperatorRole) -> LuoshuPosition:
        # 6 角色 → 9 宫位 (每个角色有"主宫位")
        return {
            OperatorRole.DIRECTOR: LuoshuPosition.C,        # 指挥在中宫
            OperatorRole.ART_DIRECTOR: LuoshuPosition.N,    # 视觉在北 (上)
            OperatorRole.SCRIPTWRITER: LuoshuPosition.W,   # 文本在西
            OperatorRole.MUSIC_DIRECTOR: LuoshuPosition.E,  # 音频在东
            OperatorRole.EDITOR: LuoshuPosition.S,          # 编辑在南
            OperatorRole.PRODUCER: LuoshuPosition.NW,       # 综合在西北
        }.get(role, LuoshuPosition.C)


class ConstraintValidator:
    """8 轴守恒验证器 (天机 OS 核心约束).

    8 轴 = 3 横 + 3 竖 + 2 对角 = 8 组, 每组 sum 应该相等 (=15, 洛书魔方守恒和)
    """
    # 8 轴的成员 (9 宫位的 3 横 3 竖 2 对角)
    AXES = [
        ("横_上", [LuoshuPosition.N, LuoshuPosition.NE, LuoshuPosition.E]),
        ("横_中", [LuoshuPosition.NW, LuoshuPosition.C, LuoshuPosition.SE]),
        ("横_下", [LuoshuPosition.W, LuoshuPosition.SW, LuoshuPosition.S]),
        ("竖_左", [LuoshuPosition.N, LuoshuPosition.NW, LuoshuPosition.W]),
        ("竖_中", [LuoshuPosition.NE, LuoshuPosition.C, LuoshuPosition.SW]),
        ("竖_右", [LuoshuPosition.E, LuoshuPosition.SE, LuoshuPosition.S]),
        ("对角1", [LuoshuPosition.N, LuoshuPosition.C, LuoshuPosition.S]),
        ("对角2", [LuoshuPosition.E, LuoshuPosition.C, LuoshuPosition.W]),
    ]
    EXPECTED_SUM = 15  # 洛书守恒和

    def validate(self, weights: dict[LuoshuPosition, float]) -> dict[str, Any]:
        """验证各轴守恒. weights[pos] = 该宫位的当前权重."""
        results = []
        all_ok = True
        for axis_name, members in self.AXES:
            total = sum(weights.get(p, 0) for p in members)
            ok = abs(total - self.EXPECTED_SUM) < 0.1
            if not ok:
                all_ok = False
            results.append({
                "axis": axis_name,
                "members": [p.name for p in members],
                "sum": total,
                "expected": self.EXPECTED_SUM,
                "ok": ok,
            })
        return {
            "all_conserved": all_ok,
            "axes": results,
            "summary": "All 8 axes conserved" if all_ok else f"{sum(1 for r in results if not r['ok'])} axes NOT conserved",
        }


class TianjiOrchestrator:
    """天机 OS 调度 orchestrator (明星机制 #3).

    给 MG 50 workflow 用:
    - 选宫位 (基于 workflow 类别)
    - 选角色 (基于主 operator)
    - 算配额 (基于当前活跃度)
    - 守恒验证 (8 轴)
    """

    # 50 workflow → 4 project 映射 (基于 workflow 类别)
    WORKFLOW_PROJECT_MAP = {
        # query (8) - 日常助手
        "weather_query": MGProject.MG_DAILY,
        "express_query": MGProject.MG_DAILY,
        "stock_query": MGProject.MG_DAILY,
        "exchange_rate": MGProject.MG_DAILY,
        "news_query": MGProject.MG_DAILY,
        "ip_whois": MGProject.MG_DAILY,
        "flight_query": MGProject.MG_DAILY,
        "github_repo": MGProject.MG_CODING,
        # resource (10) - 核心
        "wechat_article": MGProject.MG_MGX_CORE,
        "wechat_mp_list": MGProject.MG_MGX_CORE,
        "douyin": MGProject.MG_MGX_CORE,
        "xiaohongshu": MGProject.MG_MGX_CORE,
        "bilibili_video": MGProject.MG_MGX_CORE,
        "zhihu": MGProject.MG_MGX_CORE,
        "douban": MGProject.MG_MGX_CORE,
        "douyin_hot": MGProject.MG_MGX_CORE,
        "weibo_hot": MGProject.MG_MGX_CORE,
        "youtube_subtitle": MGProject.MG_MGX_CORE,
        # auto (12) - 编程方向
        "form_fill": MGProject.MG_DAILY,
        "login": MGProject.MG_DAILY,
        "web_screenshot": MGProject.MG_DAILY,
        "batch_rename": MGProject.MG_DAILY,
        "backup": MGProject.MG_DAILY,
        "cron": MGProject.MG_DAILY,
        "desktop_organize": MGProject.MG_DAILY,
        "email_monitor": MGProject.MG_DAILY,
        "file_organize": MGProject.MG_DAILY,
        "image_compress": MGProject.MG_DAILY,
        "screenshot_translate": MGProject.MG_DAILY,
        "screen_record_ocr": MGProject.MG_DAILY,
        # media (10) - 视频工厂方向
        "watermark": MGProject.MG_VIDEO_FACTORY,
        "image_unwatermark": MGProject.MG_VIDEO_FACTORY,
        "video_to_audio": MGProject.MG_VIDEO_FACTORY,
        "audio_transcribe": MGProject.MG_VIDEO_FACTORY,
        "video_trim": MGProject.MG_VIDEO_FACTORY,
        "image_ocr": MGProject.MG_VIDEO_FACTORY,
        "pdf_merge": MGProject.MG_VIDEO_FACTORY,
        "pdf_extract": MGProject.MG_VIDEO_FACTORY,
        "ppt_generate": MGProject.MG_VIDEO_FACTORY,
        "text_to_speech": MGProject.MG_VIDEO_FACTORY,
        # data (10) - 核心
        "csv_stats": MGProject.MG_MGX_CORE,
        "data_viz": MGProject.MG_MGX_CORE,
        "csv_merge": MGProject.MG_MGX_CORE,
        "disk_analyzer": MGProject.MG_MGX_CORE,
        "duplicate_finder": MGProject.MG_MGX_CORE,
        "excel_process": MGProject.MG_MGX_CORE,
        "json_to_table": MGProject.MG_MGX_CORE,
        "large_file_scanner": MGProject.MG_MGX_CORE,
        "log_analyzer": MGProject.MG_MGX_CORE,
        "sqlite_query": MGProject.MG_MGX_CORE,
    }

    def __init__(self) -> None:
        self.state = ConservationState()
        self.quota_calc = QuotaCalculator(self.state)
        self.validator = ConstraintValidator()

    def dispatch(self, workflow_name: str, primary_operator: str = "shell") -> dict[str, Any]:
        """调度一个 workflow.

        返回: {
            "workflow": name,
            "project": MGProject,
            "position": LuoshuPosition,
            "role": OperatorRole,
            "quota": float,
            "should_run": bool,
            "balance_after": str,
        }
        """
        # 1. 项目
        project = self.WORKFLOW_PROJECT_MAP.get(workflow_name, MGProject.MG_MGX_CORE)
        # 2. 角色 (从主 operator)
        role = OPERATOR_ROLE_MAP.get(primary_operator, OperatorRole.PRODUCER)
        # 3. 位置
        position = self.quota_calc._role_to_position(role)
        # 4. 配额
        quota = self.quota_calc.calculate(primary_operator, position)
        should_run = quota >= 0.5
        # 5. 提交
        self.quota_calc.commit(primary_operator, position)
        balance = self.quota_calc.balance_report()
        return {
            "workflow": workflow_name,
            "project": project.value,
            "operator": primary_operator,
            "role": role.value,
            "position": position.name,
            "quota": quota,
            "should_run": should_run,
            "balance_after": balance.get(primary_operator, {}).get("balance", "unknown"),
        }

    def validate_workflow_dispatch(self, workflows: list[dict[str, str]]) -> dict[str, Any]:
        """批量调度 + 8 轴守恒验证.

        workflows = [{"name": "weather_query", "operator": "shell"}, ...]
        """
        # 把调度结果按宫位聚合
        weights = {p: 0.0 for p in LuoshuPosition}
        for wf in workflows:
            dispatch = self.dispatch(wf["name"], wf.get("operator", "shell"))
            # 用配额代表权重
            position_name = dispatch["position"]
            position = LuoshuPosition[position_name]
            weights[position] += dispatch["quota"]
        # 8 轴验证
        validation = self.validator.validate(weights)
        return {
            "dispatched": len(workflows),
            "weights": {p.name: w for p, w in weights.items()},
            "conservation": validation,
            "balance_report": self.quota_calc.balance_report(),
        }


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
