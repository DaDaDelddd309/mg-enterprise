"""VerticalMiner - 垂直挖掘 (天机 OS 风格).

设计:
    - 接受模糊/复杂 query
    - 多步拆解 + 验证 + 合成
    - 类似天机 OS 的 "反复咀嚼意图"
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from typing import Any, Optional

from mg.secretary.task_manager import TaskManager
from mg.secretary.task import Task, TaskStep
from mg.utils.logger import get_logger

_log = get_logger(__name__)


class VerticalMiner:
    """垂直挖掘器.

    核心:
        1. 接收用户 query
        2. 拆解为多步 (1-50 步, 按需)
        3. 每步可调 workflow / skeleton / operator
        4. 中间结果验证 + 修正
        5. 合成最终答案
    """

    def __init__(self, task_manager: Optional[TaskManager] = None) -> None:
        self.tm = task_manager or TaskManager()

    def mine(
        self,
        query: str,
        steps: list[TaskStep],
        persona_hint: str = "pro_guide",
    ) -> dict[str, Any]:
        """挖掘.

        Args:
            query: 原始 query
            steps: 拆分好的步骤
            persona_hint: 性格提示

        Returns:
            dict: {query, steps, results, summary}
        """
        task = self.tm.create_task(
            name=f"挖掘: {query[:30]}",
            intent=query,
            steps=steps,
            max_duration=60.0,
        )
        self.tm.submit(task)
        return {
            "query": query,
            "task_id": task.id,
            "state": task.state.value,
            "results": {s.name: s.output for s in task.steps if s.output is not None},
            "errors": {s.name: s.error for s in task.steps if s.error},
        }


__all__ = ["VerticalMiner"]
