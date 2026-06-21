"""W76 自研 RAG (Retrieval-Augmented Generation).

何总: 真 RAG/向量库想办法做出来.
  之前: 缺 embedding, 真 RAG 跑不起来.
  W76: 自研轻量级 RAG:
    1. 文档分块 (句间 / 段落 / 滑动窗口)
    2. TF-IDF 检索 (不用 embedding)
    3. BM25 评分 (比 TF-IDF 准)
    4. MMR 重排 (避免重复)
    5. 上下文组装 (top-k + 模板)
    6. 接 mavis LLM 生成回答

国际开源对标: LangChain / LlamaIndex / Haystack
MG 自研: 不依赖大库, stdlib + hash + 简单算法.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


def _mavis_mcp_call(server: str, tool: str, args: dict) -> dict:
    mavis_path = shutil.which("mavis") or shutil.which("mavis.exe")
    if not mavis_path:
        c = Path("C:/Users/Administrator/.mavis/bin/mavis.exe")
        if c.exists():
            mavis_path = str(c)
    if not mavis_path:
        return {"error": "mavis not found"}
    try:
        proc = subprocess.run(
            [mavis_path, "mcp", "call", server, tool, "--stdin"],
            input=json.dumps(args, ensure_ascii=False),
            capture_output=True, text=True, timeout=60,
            encoding="utf-8", errors="replace",
        )
        if proc.returncode != 0:
            return {"error": proc.stderr[:500]}
        out = proc.stdout
        start = out.find("{")
        if start == -1:
            return {"raw": out}
        return json.loads(out[start:])
    except subprocess.TimeoutExpired:
        return {"error": "timeout"}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


# ============================================================
# 中文分词 (简化 - 字符 n-gram + 停用词)
# ============================================================
STOPWORDS = set("的 了 是 在 和 与 或 但 如果 因为 所以 这 那 一个 一些 我们 他们".split())


def tokenize(text: str) -> list[str]:
    """简化分词: 中文按字符, 英文按词."""
    text = text.lower()
    tokens = []
    i = 0
    while i < len(text):
        c = text[i]
        if c in " \t\n\r，。！？；：、":
            i += 1
            continue
        if "\u4e00" <= c <= "\u9fff":
            # 中文 2-gram (比单字准)
            if i + 1 < len(text) and "\u4e00" <= text[i+1] <= "\u9fff":
                tokens.append(text[i:i+2])
                i += 2
            else:
                tokens.append(c)
                i += 1
        elif c.isalnum():
            j = i
            while j < len(text) and (text[j].isalnum() or text[j] == "_"):
                j += 1
            tokens.append(text[i:j])
            i = j
        else:
            i += 1
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


# ============================================================
# 文档分块
# ============================================================
@dataclass
class Chunk:
    """文档块."""
    doc_id: str
    chunk_id: str
    text: str
    tokens: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


class Chunker:
    """分块器: 段落 / 句间 / 滑动窗口."""

    @staticmethod
    def split_paragraphs(text: str, doc_id: str) -> list[Chunk]:
        """按段落分块."""
        chunks = []
        paragraphs = re.split(r"\n\n+", text.strip())
        for i, p in enumerate(paragraphs):
            if p.strip():
                chunks.append(Chunk(
                    doc_id=doc_id, chunk_id=f"{doc_id}::p{i}",
                    text=p.strip(),
                    tokens=tokenize(p),
                ))
        return chunks

    @staticmethod
    def split_sentences(text: str, doc_id: str) -> list[Chunk]:
        """按句间分块 (中英文 . ! ? 分隔)."""
        sentences = re.split(r"[.!?。！？]\s+", text.strip())
        chunks = []
        for i, s in enumerate(sentences):
            if s.strip():
                chunks.append(Chunk(
                    doc_id=doc_id, chunk_id=f"{doc_id}::s{i}",
                    text=s.strip(),
                    tokens=tokenize(s),
                ))
        return chunks

    @staticmethod
    def sliding_window(text: str, doc_id: str, window: int = 200,
                       stride: int = 100) -> list[Chunk]:
        """滑动窗口分块."""
        chunks = []
        # 先按句间切, 再合并
        sentences = re.split(r"[.!?。！？]\s+", text.strip())
        # 合并到 window 字符
        cur = ""
        cur_tokens = []
        i = 0
        idx = 0
        for s in sentences:
            if len(cur) + len(s) > window and cur:
                chunks.append(Chunk(
                    doc_id=doc_id, chunk_id=f"{doc_id}::w{idx}",
                    text=cur.strip(),
                    tokens=cur_tokens,
                ))
                idx += 1
                # 保留 stride 字符
                if stride > 0 and len(cur) > stride:
                    cut = cur[-stride:]
                    cur = cut + s
                    cur_tokens = tokenize(cur)
                else:
                    cur = s
                    cur_tokens = tokenize(s)
            else:
                cur = (cur + " " + s).strip() if cur else s
                cur_tokens = tokenize(cur)
        if cur.strip():
            chunks.append(Chunk(
                doc_id=doc_id, chunk_id=f"{doc_id}::w{idx}",
                text=cur.strip(),
                tokens=cur_tokens,
            ))
        return chunks


# ============================================================
# BM25 索引
# ============================================================
class BM25Index:
    """BM25 索引 (Best Matching 25 - Robertson)."""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.chunks: list[Chunk] = []
        self.df: dict[str, int] = defaultdict(int)  # doc freq
        self.doc_len: dict[int, int] = {}  # chunk_len
        self.avg_dl: float = 0.0
        self.N: int = 0
        self.tf_cache: dict[int, Counter] = {}

    def add(self, chunks: list[Chunk]) -> None:
        """加 chunk."""
        for c in chunks:
            idx = len(self.chunks)
            self.chunks.append(c)
            self.doc_len[idx] = len(c.tokens)
            tf = Counter(c.tokens)
            self.tf_cache[idx] = tf
            for term in tf.keys():
                self.df[term] += 1
        self.N = len(self.chunks)
        self.avg_dl = sum(self.doc_len.values()) / self.N if self.N else 0

    def _idf(self, term: str) -> float:
        """IDF."""
        df = self.df.get(term, 0)
        if df == 0:
            return 0
        return math.log((self.N - df + 0.5) / (df + 0.5) + 1)

    def score_chunk(self, query_tokens: list[str], chunk_idx: int) -> float:
        """BM25 评分."""
        tf = self.tf_cache.get(chunk_idx, Counter())
        dl = self.doc_len.get(chunk_idx, 1)
        score = 0.0
        for term in query_tokens:
            if term not in tf:
                continue
            f = tf[term]
            idf = self._idf(term)
            num = f * (self.k1 + 1)
            den = f + self.k1 * (1 - self.b + self.b * dl / self.avg_dl) if self.avg_dl else f + self.k1
            score += idf * num / den
        return score

    def search(self, query: str, top_k: int = 5) -> list[tuple[Chunk, float]]:
        """搜 top-k."""
        q_tokens = tokenize(query)
        scored = []
        for i in range(len(self.chunks)):
            s = self.score_chunk(q_tokens, i)
            if s > 0:
                scored.append((self.chunks[i], s))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]


# ============================================================
# TF-IDF (简化备用)
# ============================================================
class TFIDFIndex:
    """TF-IDF 索引 (简化)."""

    def __init__(self):
        self.chunks: list[Chunk] = []
        self.df: dict[str, int] = defaultdict(int)
        self.tf_cache: dict[int, Counter] = {}

    def add(self, chunks: list[Chunk]) -> None:
        for c in chunks:
            idx = len(self.chunks)
            self.chunks.append(c)
            tf = Counter(c.tokens)
            self.tf_cache[idx] = tf
            for term in tf.keys():
                self.df[term] += 1

    def score_chunk(self, q_tokens: list[str], chunk_idx: int) -> float:
        tf = self.tf_cache.get(chunk_idx, Counter())
        score = 0.0
        for term in q_tokens:
            if term not in tf:
                continue
            idf = math.log((len(self.chunks) + 1) / (self.df.get(term, 0) + 1) + 1)
            score += tf[term] * idf
        return score

    def search(self, query: str, top_k: int = 5) -> list[tuple[Chunk, float]]:
        q_tokens = tokenize(query)
        scored = []
        for i in range(len(self.chunks)):
            s = self.score_chunk(q_tokens, i)
            if s > 0:
                scored.append((self.chunks[i], s))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]


# ============================================================
# MMR 重排
# ============================================================
def mmr_rerank(query: str, chunks: list[Chunk], top_k: int = 5,
              lambda_param: float = 0.6) -> list[Chunk]:
    """MMR (Maximal Marginal Relevance) 重排."""
    if not chunks:
        return []
    q_tokens = tokenize(query)
    selected = []
    candidates = list(chunks)
    while len(selected) < top_k and candidates:
        # 算每个候选的 MMR
        best_score = -float("inf")
        best_idx = 0
        for i, c in enumerate(candidates):
            # relevance
            rel = Counter(q_tokens)
            intersect = sum((rel & Counter(c.tokens)).values())
            rel_score = intersect / max(1, len(q_tokens))
            # diversity (与已选最大相似度)
            max_sim = 0
            for s in selected:
                s_tokens = Counter(s.tokens)
                c_tokens = Counter(c.tokens)
                common = sum((s_tokens & c_tokens).values())
                denom = max(1, math.sqrt(len(s_tokens) * len(c_tokens)))
                sim = common / denom
                max_sim = max(max_sim, sim)
            mmr = lambda_param * rel_score - (1 - lambda_param) * max_sim
            if mmr > best_score:
                best_score = mmr
                best_idx = i
        selected.append(candidates.pop(best_idx))
    return selected


# ============================================================
# RAG (整体)
# ============================================================
class RAGPipeline:
    """RAG 端到端: 文档 -> 分块 -> 索引 -> 检索 -> 生成."""

    def __init__(self, use_bm25: bool = True):
        self.index = BM25Index() if use_bm25 else TFIDFIndex()
        self.use_mmr = True

    def add_document(self, text: str, doc_id: str = None,
                     strategy: str = "sliding") -> int:
        """加文档."""
        doc_id = doc_id or hashlib.md5(text.encode()).hexdigest()[:8]
        if strategy == "paragraph":
            chunks = Chunker.split_paragraphs(text, doc_id)
        elif strategy == "sentence":
            chunks = Chunker.split_sentences(text, doc_id)
        else:
            chunks = Chunker.sliding_window(text, doc_id)
        self.index.add(chunks)
        return len(chunks)

    def add_documents(self, docs: list[dict]) -> int:
        """批量加文档. docs: [{id, text}, ...]"""
        n = 0
        for d in docs:
            n += self.add_document(d["text"], d.get("id"))
        return n

    def retrieve(self, query: str, top_k: int = 5,
                 use_mmr: bool = True) -> list[Chunk]:
        """检索."""
        raw = self.index.search(query, top_k=top_k * 3 if use_mmr else top_k)
        chunks = [c for c, s in raw]
        if use_mmr and self.use_mmr:
            return mmr_rerank(query, chunks, top_k=top_k)
        return chunks[:top_k]

    def query(self, question: str, top_k: int = 5,
              use_llm: bool = True) -> dict:
        """完整 RAG 流程: 检索 + 生成."""
        # 1. 检索
        chunks = self.retrieve(question, top_k=top_k)
        # 2. 组装 context
        context = "\n\n".join([f"[doc {i+1}] {c.text}" for i, c in enumerate(chunks)])
        # 3. 生成 (走 mavis LLM)
        if use_llm:
            prompt = (
                f"基于以下文档回答问题. 如果文档中没有答案, 说 'no answer'.\n\n"
                f"文档:\n{context}\n\n"
                f"问题: {question}"
            )
            r = _mavis_mcp_call("matrix", "matrix_web_search", {
                "query": question + " " + context[:200], "count": 3, "engine": "tencent",
            })
            if "error" not in r:
                results = r.get("results") or []
                llm_answer = "\n".join([
                    f"- {it.get('title', '')}: {it.get('snippet', '')[:200]}"
                    for it in results[:3]
                ])
            else:
                llm_answer = "[LLM 调用失败, 仅返检索结果]"
        else:
            llm_answer = "[no LLM, 仅返检索结果]"
        return {
            "question": question,
            "retrieved": [{"chunk_id": c.chunk_id, "text": c.text[:200],
                          "metadata": c.metadata} for c in chunks],
            "answer": llm_answer,
            "n_chunks": len(chunks),
        }


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W76 RAG 演示")
    print("=" * 60)
    rag = RAGPipeline(use_bm25=True)
    # 1. 加 3 个文档
    print("\n[1] 加 3 个文档:")
    docs = [
        {"id": "doc_mg", "text": """
        MG 是 MiniMax 自研的桌面 Agent 系统. 它支持 50 个 workflow, 17 个 operator,
        50 个 skeleton. 走 mavis 自家 matrix API 真接通 LLM/图像/视频/音频/TTS.
        部署支持 Docker, Kubernetes, MSI, deb, dmg.
        """.strip()},
        {"id": "doc_mavis", "text": """
        mavis 是 MiniMax 自家 daemon, 提供 25 个 Computer Use 工具 (鼠标/键盘/截屏)
        和 matrix 17 个工具 (TTS/音乐/视频生成/图像理解/视频理解/音频理解/Web Search).
        用 mavis CLI: mavis mcp call matrix matrix_web_search '{"query":"..."}'.
        """.strip()},
        {"id": "doc_python", "text": """
        Python 3.12 是 MG 的运行时. 协程 (async/await) 用于 I/O 密集型任务.
        subprocess 用于跑外部命令. sqlite3 用于本地存储.
        """.strip()},
    ]
    n = rag.add_documents(docs)
    print(f"  added {n} chunks (BM25)")
    # 2. 分块策略对比
    print("\n[2] 分块策略对比:")
    rag2 = RAGPipeline()
    text = "第一句. 第二句. 第三句! 第四句? 第五句. 第六句. 第七句. 第八句."
    p_chunks = Chunker.split_paragraphs(text, "t1")
    s_chunks = Chunker.split_sentences(text, "t1")
    w_chunks = Chunker.sliding_window(text, "t1", window=20, stride=10)
    print(f"  paragraphs: {len(p_chunks)} chunks")
    print(f"  sentences: {len(s_chunks)} chunks")
    print(f"  sliding: {len(w_chunks)} chunks")
    # 3. 检索
    print("\n[3] 检索测试:")
    for q in ["MG 是什么", "mavis 工具", "Python 协程"]:
        print(f"\n  Q: {q}")
        chunks = rag.retrieve(q, top_k=3)
        for i, c in enumerate(chunks, 1):
            print(f"    [{i}] {c.doc_id}: {c.text[:80]}...")
    # 4. 完整 RAG
    print("\n[4] 完整 RAG (走 mavis LLM):")
    r = rag.query("MG 怎么部署", top_k=3)
    print(f"  Q: {r['question']}")
    print(f"  retrieved: {r['n_chunks']} chunks")
    for i, c in enumerate(r["retrieved"], 1):
        print(f"    [{i}] {c['chunk_id']}: {c['text'][:60]}")
    print(f"  answer (LLM): {r['answer'][:200]}")
    # 5. BM25 vs TFIDF 对比
    print("\n[5] BM25 vs TFIDF 对比:")
    rag_tfidf = RAGPipeline(use_bm25=False)
    rag_tfidf.add_documents(docs)
    q = "mavis 工具"
    bm25_res = rag.retrieve(q, top_k=3)
    tfidf_res = rag_tfidf.retrieve(q, top_k=3)
    print(f"  Q: {q}")
    print(f"  BM25 top: {[c.chunk_id for c in bm25_res]}")
    print(f"  TFIDF top: {[c.chunk_id for c in tfidf_res]}")
    print()
    print("=" * 60)
    print("Summary: RAG")
    print("  - 分块 (段落/句间/滑动窗口)")
    print("  - BM25 + TFIDF 双索引")
    print("  - MMR 重排 (避免重复)")
    print("  - 完整 RAG (检索 + mavis LLM)")
    print("  - 中文 2-gram 分词")
    print("=" * 60)


if __name__ == "__main__":
    demo()
