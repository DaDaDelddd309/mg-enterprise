"""
MG V3.0 任务状态管理器
========================
从 MMG v2.1.0 移植并优化

核心功能:
- 复杂任务状态持久化 (支持50步长)
- 定期自检偏差检测
- 任务生命周期管理 (running/paused/completed/failed)
- 磁盘持久化, 跨会话可恢复
"""
import json
import os
import threading
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Any

logger = logging.getLogger("mg.task_state")


class TaskStateManager:
    """
    外部状态管理器 - 支持复杂任务的长时执行

    将中间结果写入磁盘, 不占上下文空间。
    每隔 N 步自动自检是否偏离原始目标。
    """

    def __init__(self, state_dir: str = None):
        if state_dir is None:
            # 默认存放在项目 data/ 目录
            from .config import PROJECT_ROOT
            state_dir = str(PROJECT_ROOT / "data" / "task_state")

        self._state_dir = Path(state_dir)
        self._state_file = self._state_dir / "task_state.json"
        self._lock = threading.Lock()
        self._ensure_dir()

    def _ensure_dir(self):
        """确保目录存在"""
        self._state_dir.mkdir(parents=True, exist_ok=True)

    def _load_state(self) -> dict:
        """加载状态"""
        with self._lock:
            if self._state_file.exists():
                try:
                    with open(self._state_file, 'r', encoding='utf-8') as f:
                        return json.load(f)
                except Exception:
                    pass
            return {"tasks": {}, "version": "3.0.0"}

    def _save_state(self, state: dict):
        """保存状态"""
        with self._lock:
            state["updated"] = datetime.now().isoformat()
            with open(self._state_file, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False, indent=2)

    def create_task(self, task_id: str, original_goal: str,
                    strategy: str = "agent",
                    max_steps: int = 50) -> dict:
        """
        创建新任务

        Args:
            task_id: 任务唯一ID
            original_goal: 用户原始目标
            strategy: 执行策略 (agent/dag/direct)
            max_steps: 最大步数

        Returns:
            任务对象
        """
        state = self._load_state()
        state["tasks"][task_id] = {
            "id": task_id,
            "original_goal": original_goal,
            "current_goal": original_goal,
            "strategy": strategy,
            "steps": [],
            "step_count": 0,
            "max_steps": max_steps,
            "last_check": 0,
            "check_interval": 5,  # 每5步自检一次
            "status": "running",  # running, paused, completed, failed
            "created": datetime.now().isoformat(),
            "result": None,
            "error": None,
            "metadata": {}
        }
        self._save_state(state)
        logger.info(f"Task created: {task_id} ({strategy}, max={max_steps})")
        return state["tasks"][task_id]

    def update_step(self, task_id: str, step_result: dict) -> bool:
        """
        更新任务步骤

        Args:
            step_result: {"action": "...", "result": "...", "success": True}
        """
        state = self._load_state()
        if task_id not in state["tasks"]:
            return False

        task = state["tasks"][task_id]
        step_result["timestamp"] = datetime.now().isoformat()
        step_result["step_number"] = task["step_count"] + 1
        task["steps"].append(step_result)
        task["step_count"] += 1

        # 限制历史步骤保留最近20步
        if len(task["steps"]) > 20:
            task["steps"] = task["steps"][-20:]

        self._save_state(state)
        return True

    def need_self_check(self, task_id: str) -> bool:
        """检查是否需要自检"""
        state = self._load_state()
        if task_id not in state["tasks"]:
            return False

        task = state["tasks"][task_id]
        return (task["step_count"] > 0 and
                task["step_count"] % task["check_interval"] == 0)

    def check_deviation(self, task_id: str) -> dict:
        """
        自检任务偏差

        Returns:
            {"ok": bool, "suggestion": str, "corrected_goal": str}
        """
        state = self._load_state()
        if task_id not in state["tasks"]:
            return {"ok": False, "suggestion": "任务不存在"}

        task = state["tasks"][task_id]
        recent_steps = task["steps"][-task["check_interval"]:]
        current_goal = task["current_goal"]

        # 简单规则自检 (不依赖LLM, 保证可靠)
        recent_actions = [s.get("action", "") for s in recent_steps]
        failed_count = sum(1 for s in recent_steps if not s.get("success", True))

        # 超过一半步骤失败
        if failed_count > len(recent_steps) / 2:
            return {
                "ok": False,
                "suggestion": f"最近{len(recent_steps)}步中有{failed_count}步失败, 建议更换策略",
                "corrected_goal": current_goal
            }

        # 达到最大步数
        if task["step_count"] >= task["max_steps"]:
            return {
                "ok": False,
                "suggestion": f"已达到最大步数{task['max_steps']}, 建议总结当前结果",
                "corrected_goal": current_goal
            }

        return {"ok": True, "suggestion": "继续执行", "corrected_goal": current_goal}

    def complete_task(self, task_id: str, result: str):
        """完成任务"""
        state = self._load_state()
        if task_id in state["tasks"]:
            state["tasks"][task_id]["status"] = "completed"
            state["tasks"][task_id]["result"] = result
            state["tasks"][task_id]["completed"] = datetime.now().isoformat()
            self._save_state(state)
            logger.info(f"Task completed: {task_id}")

    def fail_task(self, task_id: str, error: str):
        """任务失败"""
        state = self._load_state()
        if task_id in state["tasks"]:
            state["tasks"][task_id]["status"] = "failed"
            state["tasks"][task_id]["error"] = error
            self._save_state(state)
            logger.warning(f"Task failed: {task_id} - {error[:100]}")

    def pause_task(self, task_id: str) -> bool:
        """暂停任务"""
        state = self._load_state()
        if task_id in state["tasks"]:
            state["tasks"][task_id]["status"] = "paused"
            self._save_state(state)
            logger.info(f"Task paused: {task_id}")
            return True
        return False

    def resume_task(self, task_id: str) -> bool:
        """恢复任务"""
        state = self._load_state()
        if task_id in state["tasks"]:
            state["tasks"][task_id]["status"] = "running"
            self._save_state(state)
            logger.info(f"Task resumed: {task_id}")
            return True
        return False

    def get_task(self, task_id: str) -> Optional[dict]:
        """获取任务状态"""
        state = self._load_state()
        return state["tasks"].get(task_id)

    def list_tasks(self, status: str = None) -> List[dict]:
        """列出任务"""
        state = self._load_state()
        if status:
            return [t for t in state["tasks"].values() if t["status"] == status]
        return list(state["tasks"].values())

    def cleanup_old_tasks(self, max_age_days: int = 7) -> int:
        """清理过期任务"""
        state = self._load_state()
        now = datetime.now()
        to_remove = []

        for tid, task in state["tasks"].items():
            if task["status"] in ("completed", "failed"):
                created = task.get("created", "")
                if created:
                    try:
                        created_dt = datetime.fromisoformat(created)
                        if (now - created_dt).days > max_age_days:
                            to_remove.append(tid)
                    except Exception:
                        pass

        for tid in to_remove:
            del state["tasks"][tid]

        if to_remove:
            self._save_state(state)
            logger.info(f"Cleaned up {len(to_remove)} old tasks")

        return len(to_remove)
