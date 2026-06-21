"""
MG记忆系统 V3.0
短期对话记忆 + 长期知识存储 + LLM摘要压缩
"""
import os
import re
import json
import time
import logging
from typing import Optional, Dict, List, Any
from dataclasses import dataclass, field
from collections import deque

logger = logging.getLogger("mg.memory")


@dataclass
class MemoryEntry:
    """记忆条目"""
    content: str
    role: str  # "user" | "assistant" | "system" | "observation"
    timestamp: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)


class ShortTermMemory:
    """短期记忆 - 对话窗口 + LLM摘要压缩"""

    def __init__(self, max_turns: int = 50, summarize_threshold: int = 30, brain=None):
        self.max_turns = max_turns
        self.summarize_threshold = summarize_threshold
        self._entries: deque = deque(maxlen=max_turns * 2)  # 每轮对话2条消息
        self._summary: str = ""
        self._brain = brain  # LLM引擎, 用于摘要

    def set_brain(self, brain):
        """设置LLM引擎 (延迟注入, 因为初始化时brain可能未就绪)"""
        self._brain = brain

    def add(self, content: str, role: str, metadata: Dict = None):
        """添加记忆条目"""
        entry = MemoryEntry(content=content, role=role, metadata=metadata or {})
        self._entries.append(entry)

        # 检查是否需要总结
        if len(self._entries) > self.summarize_threshold:
            self._compress()

    def _compress(self):
        """压缩旧记忆为摘要 — 优先使用LLM, 退化为智能截断"""
        old_entries = list(self._entries)[:len(self._entries) - 10]
        if not old_entries:
            return

        # 尝试LLM摘要
        summary = self._llm_summarize(old_entries)

        if not summary:
            # 退化为智能截断 (不是简单的前100字)
            summary = self._smart_truncate(old_entries)

        self._summary = summary

        # 移除旧条目
        while len(self._entries) > 10:
            self._entries.popleft()

        logger.debug(f"Compressed {len(old_entries)} entries to summary ({len(self._summary)} chars)")

    def _llm_summarize(self, entries: List[MemoryEntry]) -> Optional[str]:
        """使用LLM生成摘要"""
        if not self._brain:
            return None

        try:
            # 构建压缩请求
            conversation_text = []
            for e in entries[-20:]:  # 最近20条
                prefix = {"user": "用户", "assistant": "助手", "system": "系统", "observation": "观察"}.get(e.role, "")
                conversation_text.append(f"[{prefix}] {e.content[:200]}")

            text = "\n".join(conversation_text)
            if len(text) < 100:
                return None

            prompt = (
                "请将以下对话历史压缩为简洁摘要, 保留关键信息和决策, 不超过200字:\n\n"
                f"{text}\n\n摘要:"
            )

            result = self._brain.generate(prompt, temperature=0.3, max_tokens=256)

            if result and len(result) > 20:
                return f"对话摘要:\n{result.strip()}"

        except Exception as e:
            logger.debug(f"LLM summarization failed, falling back to smart truncation: {e}")

        return None

    def _smart_truncate(self, entries: List[MemoryEntry]) -> str:
        """智能截断 — 不是简单的前100字, 而是保留关键信息"""
        summary_parts = []

        # 策略: 保留每条消息的首句+末句 + 关键词高亮
        for e in entries[-20:]:
            prefix = {"user": "用户", "assistant": "助手", "system": "系统", "observation": "观察"}.get(e.role, "")
            content = e.content

            # 提取首句
            first_sentence = re.split(r'[。.!?！？\n]', content, maxsplit=1)[0]
            if len(first_sentence) > 80:
                first_sentence = first_sentence[:80] + "..."

            summary_parts.append(f"[{prefix}] {first_sentence}")

        result = "对话摘要:\n" + "\n".join(summary_parts)
        return result[:1500]  # 限制总长度

    def get_messages(self) -> List[Dict[str, str]]:
        """获取OpenAI格式的消息列表"""
        messages = []

        if self._summary:
            messages.append({"role": "system", "content": self._summary})

        for entry in self._entries:
            messages.append({"role": entry.role, "content": entry.content})

        return messages

    def clear(self):
        self._entries.clear()
        self._summary = ""

    @property
    def is_empty(self) -> bool:
        return len(self._entries) == 0


class LongTermMemory:
    """长期记忆 - JSON文件持久化 + 增强搜索"""

    def __init__(self, storage_path: str = "./workspace/long_term_memory.json", max_entries: int = 1000):
        self.storage_path = storage_path
        self.max_entries = max_entries
        self._entries: List[Dict] = []
        self._load()

    def _load(self):
        """从文件加载"""
        try:
            if os.path.exists(self.storage_path):
                with open(self.storage_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._entries = data if isinstance(data, list) else []
                logger.info(f"Loaded {len(self._entries)} long-term memories")
        except Exception as e:
            logger.warning(f"Failed to load long-term memory: {e}")
            self._entries = []

    def _save(self):
        """保存到文件"""
        try:
            os.makedirs(os.path.dirname(self.storage_path) or ".", exist_ok=True)
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(self._entries, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save long-term memory: {e}")

    def add(self, content: str, tags: List[str] = None):
        """添加长期记忆"""
        entry = {
            "content": content,
            "tags": tags or [],
            "timestamp": time.time(),
            "id": len(self._entries),
        }
        self._entries.append(entry)

        # 限制条目数
        if len(self._entries) > self.max_entries:
            self._entries = self._entries[-self.max_entries:]

        self._save()
        logger.debug(f"Added long-term memory: {content[:50]}...")

    def search(self, query: str, top_k: int = 5) -> List[Dict]:
        """增强搜索 — 关键词 + 模糊匹配"""
        query_lower = query.lower()
        # 分词: 中文逐字 + 英文按空格
        query_chars = set(query_lower)
        query_words = set(query_lower.split())
        results = []

        for entry in self._entries:
            content = entry.get("content", "").lower()
            tags = " ".join(entry.get("tags", [])).lower()

            score = 0.0

            # 精确匹配
            if query_lower in content or query_lower in tags:
                score = 1.0
            else:
                # 字符级匹配 (中文友好)
                char_overlap = sum(1 for c in query_chars if c in content)
                score = char_overlap / max(len(query_chars), 1) * 0.7

                # 词级匹配 (英文友好)
                if query_words:
                    word_overlap = sum(1 for w in query_words if w in content)
                    score = max(score, word_overlap / len(query_words) * 0.8)

            if score > 0.2:
                results.append((score, entry))

        # 按分数排序
        results.sort(key=lambda x: x[0], reverse=True)
        return [r[1] for r in results[:top_k]]

    def get_recent(self, n: int = 10) -> List[Dict]:
        """获取最近记忆"""
        return self._entries[-n:]

    def clear(self):
        self._entries = []
        self._save()
