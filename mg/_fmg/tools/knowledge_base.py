"""
MG V3.0 知识库检索工具
========================
从 MMG v2.1.0 移植并优化

支持:
- 本地知识库关键词匹配检索
- 多知识库目录扫描
- 作为 Agent 工具自动注册
"""
import os
import re
import logging
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger("mg.tools.knowledge_base")


class KnowledgeBaseRetriever:
    """
    知识库检索器 - 本地文件关键词匹配

    扫描指定目录下的 .md/.txt 文件,
    按关键词匹配评分排序返回。
    """

    def __init__(self, knowledge_paths: List[str] = None):
        """
        Args:
            knowledge_paths: 知识库目录列表
        """
        if knowledge_paths is None:
            knowledge_paths = self._default_paths()

        self.knowledge_paths = [Path(p) for p in knowledge_paths]
        self.available_kb: List[dict] = []
        self._scan_knowledge_bases()

    def _default_paths(self) -> List[str]:
        """默认知识库路径"""
        from ..config import PROJECT_ROOT
        return [
            str(PROJECT_ROOT / "data" / "knowledge"),
            str(PROJECT_ROOT / "knowledge"),
        ]

    def _scan_knowledge_bases(self):
        """扫描可用的知识库"""
        self.available_kb = []

        for kb_path in self.knowledge_paths:
            if not kb_path.exists():
                continue

            # 如果是目录, 扫描子目录
            if kb_path.is_dir():
                for subdir in kb_path.iterdir():
                    if subdir.is_dir():
                        files = list(subdir.glob("*.md")) + list(subdir.glob("*.txt"))
                        if files:
                            self.available_kb.append({
                                "name": subdir.name,
                                "path": str(subdir),
                                "files": files
                            })
                # 根目录下的文件也收集
                root_files = list(kb_path.glob("*.md")) + list(kb_path.glob("*.txt"))
                if root_files:
                    self.available_kb.append({
                        "name": kb_path.name,
                        "path": str(kb_path),
                        "files": root_files
                    })

        logger.info(f"Knowledge base: found {len(self.available_kb)} collections")

    def retrieve(self, query: str, top_k: int = 3) -> List[dict]:
        """
        检索知识库

        Args:
            query: 查询文本
            top_k: 返回前K个结果

        Returns:
            [{"kb": str, "file": str, "score": float, "preview": str}]
        """
        results = []
        query_keywords = self._extract_keywords(query)

        if not query_keywords:
            return results

        for kb in self.available_kb:
            for file_path in kb["files"]:
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()

                    # 关键词匹配评分
                    score = self._calculate_score(query_keywords, content)

                    if score > 0:
                        # 提取最相关的段落
                        preview = self._extract_relevant_paragraph(
                            content, query_keywords, max_length=300
                        )
                        results.append({
                            "kb": kb["name"],
                            "file": file_path.name,
                            "path": str(file_path),
                            "score": score,
                            "preview": preview
                        })
                except Exception:
                    pass

        # 按分数排序
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        text = text.lower()
        words = re.findall(r'[\w]+', text)
        stop_words = {
            '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都',
            '一', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着',
            '没有', '看', '好', '这', '那', '什么', '怎么', '如何',
            'the', 'a', 'an', 'is', 'are', 'to', 'of', 'and', 'in', 'for',
            'on', 'with', 'it', 'this', 'that',
        }
        return [w for w in words if len(w) > 1 and w not in stop_words]

    def _calculate_score(self, keywords: List[str], content: str) -> float:
        """计算关键词匹配分数"""
        content_lower = content.lower()
        score = 0.0

        for keyword in keywords:
            count = content_lower.count(keyword)
            if count > 0:
                # 命中加分, 出现次数越多分越高(但有上限)
                score += min(count, 10)

        return score

    def _extract_relevant_paragraph(self, content: str,
                                     keywords: List[str],
                                     max_length: int = 300) -> str:
        """提取最相关的段落"""
        paragraphs = content.split('\n\n')

        best_para = ""
        best_score = 0

        for para in paragraphs:
            if len(para.strip()) < 10:
                continue
            score = sum(1 for kw in keywords if kw.lower() in para.lower())
            if score > best_score:
                best_score = score
                best_para = para

        if not best_para:
            best_para = content[:max_length]

        if len(best_para) > max_length:
            # 找到第一个关键词出现的位置
            best_para_lower = best_para.lower()
            start = 0
            for kw in keywords:
                idx = best_para_lower.find(kw.lower())
                if idx > 0:
                    start = max(0, idx - 50)
                    break
            best_para = best_para[start:start + max_length] + "..."

        return best_para

    def get_status(self) -> dict:
        """获取知识库状态"""
        total_files = sum(len(kb["files"]) for kb in self.available_kb)
        return {
            "collections": len(self.available_kb),
            "total_files": total_files,
            "paths": [str(p) for p in self.knowledge_paths],
            "names": [kb["name"] for kb in self.available_kb],
        }


# ============================================================
# Agent 工具注册
# ============================================================

def register_tools(agent):
    """注册知识库检索工具到 Agent"""
    retriever = KnowledgeBaseRetriever()

    def knowledge_search(query: str, top_k: int = 3) -> str:
        """
        从本地知识库检索相关信息

        Args:
            query: 查询内容
            top_k: 返回结果数量
        """
        results = retriever.retrieve(query, top_k)
        if not results:
            return f"未找到与 '{query}' 相关的知识。知识库: {retriever.get_status()['names']}"

        formatted = []
        for r in results:
            formatted.append(f"[{r['kb']}/{r['file']}] (相关度: {r['score']:.0f})\n{r['preview']}")

        return "\n\n---\n\n".join(formatted)

    from ..agent import Tool
    agent.tools.register(Tool(
        name="knowledge_search",
        description="从本地知识库检索相关信息 (关键词匹配)",
        parameters={
            "query": {"type": "string", "description": "查询内容"},
            "top_k": {"type": "integer", "description": "返回结果数量(默认3)"},
        },
        function=knowledge_search,
        group="knowledge",
    ))

    logger.info(f"Knowledge base tool registered: {retriever.get_status()}")
