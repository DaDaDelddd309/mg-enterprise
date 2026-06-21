"""
MG V3.0 意图追踪 + 漂移检测
================================
从 MG-Host v1.0 移植并优化

核心改进:
- Warmup 保护: 前 N 条消息不触发漂移检测
- Jaccard 相似度: 关键词重叠计算
- 中英文停用词过滤
- 漂移时生成修正提示, 而非阻止
"""
import re
import json
import os
import threading
import logging
from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime

logger = logging.getLogger("mg.intent")


@dataclass
class DriftResult:
    """漂移检测结果"""
    is_drift: bool
    drift_score: float           # 0.0=相同, 1.0=完全不同
    original_intent: str
    current_intent: str
    original_keywords: List[str]
    current_keywords: List[str]
    divergence_reasons: List[str] = field(default_factory=list)
    suggestion: str = ""
    requires_confirmation: bool = False


class IntentTracker:
    """
    意图追踪器 — 检测对话偏离原始意图

    算法:
    1. 提取原始意图关键词
    2. 提取当前消息关键词
    3. Jaccard 相似度计算
    4. 相似度 < 阈值 → 触发漂移警告
    """

    # 中英文停用词
    STOP_WORDS = {
        '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
        '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看',
        '好', '自己', '这', '那', '什么', '怎么', '如何', '为什么', '哪里', '哪个',
        '现在', '可以', '能', '吗', '呢', '吧', '啊', '哦', '嗯', '哈',
        'the', 'a', 'an', 'is', 'are', 'to', 'of', 'and', 'in', 'for', 'on', 'with',
        'it', 'this', 'that', 'be', 'have', 'has', 'had', 'do', 'does', 'did',
        'will', 'would', 'could', 'should', 'may', 'can', 'we', 'they', 'them',
        'their', 'our', 'my', 'your', 'i', 'me', 'he', 'she', 'his', 'her',
        'please', 'help', 'want', 'need', 'just', 'like', 'about',
    }

    def __init__(self, drift_threshold: float = 0.6, warmup_turns: int = 2,
                 storage_path: str = None):
        """
        Args:
            drift_threshold: 漂移阈值 (0-1), 越高越宽松
            warmup_turns: 前 N 条消息不触发漂移检测
            storage_path: 持久化路径 (None=不持久化)
        """
        self._drift_threshold = drift_threshold
        self._warmup_turns = warmup_turns
        self._storage_path = storage_path
        self._lock = threading.Lock()

        # 会话状态
        self._session_active = False
        self._message_count = 0
        self._original_intent: str = ""
        self._original_keywords: List[str] = []
        self._intent_history: List[dict] = []

        # 加载持久化
        if storage_path:
            self._load()

    def capture_original_intent(self, user_message: str) -> None:
        """
        捕获第一条消息作为原始意图

        只在首次消息时设置, 后续消息只增加计数
        """
        with self._lock:
            if not self._session_active:
                self._original_intent = user_message
                self._original_keywords = self._extract_keywords(user_message)
                self._session_active = True
                self._intent_history.append({
                    "timestamp": datetime.now().isoformat(),
                    "intent": user_message,
                    "is_original": True
                })
                logger.debug(f"Intent captured: {user_message[:50]}...")
            self._message_count += 1

    def check_drift(self, current_message: str) -> DriftResult:
        """
        检测当前消息是否偏离原始意图

        Returns:
            DriftResult: 包含漂移分数和建议
        """
        with self._lock:
            # Warmup 保护: 前 N 条消息不触发
            if self._message_count <= self._warmup_turns:
                return DriftResult(
                    is_drift=False,
                    drift_score=0.0,
                    original_intent=self._original_intent,
                    current_intent=current_message,
                    original_keywords=[],
                    current_keywords=[],
                    suggestion="",
                    requires_confirmation=False
                )

            # 无原始意图时不检测
            if not self._original_intent:
                return DriftResult(
                    is_drift=False,
                    drift_score=0.0,
                    original_intent="",
                    current_intent=current_message,
                    original_keywords=[],
                    current_keywords=[],
                    suggestion="",
                    requires_confirmation=False
                )

            # 提取当前关键词
            current_keywords = self._extract_keywords(current_message)

            # 计算 Jaccard 漂移分数
            drift_score = self._calculate_drift_score(
                self._original_keywords, current_keywords
            )

            # 判断是否漂移
            is_drift = drift_score > (1.0 - self._drift_threshold)

            # 生成建议
            suggestion = ""
            divergence_reasons = []
            if is_drift:
                divergence_reasons = self._find_divergence_reasons(
                    self._original_keywords, current_keywords
                )
                suggestion = self._generate_correction(
                    self._original_intent, current_message, drift_score,
                    divergence_reasons
                )
                logger.info(
                    f"Intent drift detected: score={drift_score:.2f}, "
                    f"original={self._original_intent[:30]}..., "
                    f"current={current_message[:30]}..."
                )

            return DriftResult(
                is_drift=is_drift,
                drift_score=drift_score,
                original_intent=self._original_intent,
                current_intent=current_message,
                original_keywords=self._original_keywords,
                current_keywords=current_keywords,
                divergence_reasons=divergence_reasons,
                suggestion=suggestion,
                requires_confirmation=is_drift and drift_score > 0.85
            )

    def update_intent(self, user_message: str) -> None:
        """用户确认意图变化后, 更新原始意图"""
        with self._lock:
            self._original_intent = user_message
            self._original_keywords = self._extract_keywords(user_message)
            self._intent_history.append({
                "timestamp": datetime.now().isoformat(),
                "intent": user_message,
                "is_original": False,
                "is_update": True
            })
            self._message_count += 1
            logger.info(f"Intent updated to: {user_message[:50]}...")

    def get_original_intent(self) -> str:
        """获取原始意图"""
        return self._original_intent

    def get_drift_summary(self) -> dict:
        """获取漂移检测摘要"""
        return {
            "session_active": self._session_active,
            "message_count": self._message_count,
            "original_intent": self._original_intent[:100] if self._original_intent else "",
            "warmup_remaining": max(0, self._warmup_turns - self._message_count + 1),
            "intent_history_count": len(self._intent_history),
        }

    def reset_session(self) -> None:
        """重置为新会话"""
        with self._lock:
            self._session_active = False
            self._message_count = 0
            self._original_intent = ""
            self._original_keywords = []
            self._intent_history = []
            if self._storage_path:
                self._save()
            logger.debug("Intent tracker session reset")

    # ============================================================
    # 私有方法
    # ============================================================

    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词, 过滤停用词"""
        text = text.lower()
        words = re.findall(r'[\w]+', text)
        return [w for w in words if len(w) > 1 and w not in self.STOP_WORDS]

    def _calculate_drift_score(self, original: List[str], current: List[str]) -> float:
        """
        Jaccard 相似度 → 漂移分数

        0.0 = 完全相同
        1.0 = 完全不同
        """
        if not original or not current:
            return 1.0 if (original or current) else 0.0

        original_set = set(original)
        current_set = set(current)

        intersection = original_set & current_set
        union = original_set | current_set

        if not union:
            return 0.0

        jaccard = len(intersection) / len(union)
        return 1.0 - jaccard

    def _find_divergence_reasons(self, original: List[str],
                                  current: List[str]) -> List[str]:
        """分析漂移原因"""
        reasons = []
        original_set = set(original)
        current_set = set(current)

        lost = original_set - current_set
        gained = current_set - original_set

        if lost:
            reasons.append(f"偏离原始方向: {', '.join(list(lost)[:5])}")
        if gained:
            reasons.append(f"新方向: {', '.join(list(gained)[:5])}")

        return reasons

    def _generate_correction(self, original: str, current: str,
                              drift_score: float,
                              reasons: List[str]) -> str:
        """生成漂移修正提示"""
        reasons_text = "\n".join(f"  - {r}" for r in reasons[:3])

        return (
            f"[意图漂移检测] 漂移分数: {drift_score:.2f}\n"
            f"原始意图: {original}\n"
            f"当前请求: {current}\n"
            f"偏差原因:\n{reasons_text}\n"
            f"请在回答当前问题的同时, 记住原始目标。"
            f"如果用户确实改变了意图, 可以自然地跟随新方向。"
        )

    def _load(self) -> None:
        """从磁盘加载"""
        if self._storage_path and os.path.exists(self._storage_path):
            try:
                with open(self._storage_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                # 不恢复 original_intent, 避免跨 session 污染
                self._intent_history = data.get("history", [])
            except Exception:
                pass

    def _save(self) -> None:
        """持久化到磁盘"""
        if not self._storage_path:
            return
        try:
            os.makedirs(os.path.dirname(self._storage_path), exist_ok=True)
            with open(self._storage_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "original_intent": self._original_intent,
                    "history": self._intent_history,
                    "saved_at": datetime.now().isoformat()
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Intent tracker save failed: {e}")
