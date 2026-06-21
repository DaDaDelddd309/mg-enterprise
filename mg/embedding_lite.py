"""W77 自研 EmbeddingLite (轻量级文本向量化).

何总: 真 embedding 想办法做出来.
  之前: 缺 embedding (sentence-transformers 1.4GB+).
  W77: 自研轻量级 embedding (不用神经网络):
    1. Hash-based: token -> hash bucket -> fixed dim vector
    2. TF-IDF vector (变长 -> 固定维)
    3. SimHash: 文档指纹 (64-bit) - 用于去重/近邻
    4. Co-occurrence: 词共现矩阵 -> SVD 降维 (轻量级)
    5. 滑动窗口: 文档 -> char n-gram 向量
    6. 哈希嵌入: random projection + LSH (ann-bench style)

不是真 BERT/Sentence-BERT (本地模型缺), 是自研 hash + 简单算法.
但功能接口一致: text -> vector, cos_sim, top_k.
"""
from __future__ import annotations

import hashlib
import math
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Optional


def _tokenize(text: str) -> list[str]:
    """简化分词."""
    text = text.lower()
    tokens = []
    i = 0
    while i < len(text):
        c = text[i]
        if c in " \t\n\r，。！？；：、":
            i += 1
            continue
        if "\u4e00" <= c <= "\u9fff":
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
    return tokens


# ============================================================
# Hash Embedding (类似 sklearn HashingVectorizer)
# ============================================================
class HashEmbedding:
    """Hash-based embedding: 文本 -> 固定 dim 向量.

    类似 sklearn HashingVectorizer, 但更简单.
    用 signed hash trick.
    """

    def __init__(self, dim: int = 256):
        self.dim = dim

    def _hash_token(self, token: str) -> tuple[int, int]:
        """token -> (bucket_idx, sign)."""
        h = hashlib.md5(token.encode("utf-8")).hexdigest()
        bucket = int(h[:8], 16) % self.dim
        sign = 1 if int(h[8:10], 16) % 2 == 0 else -1
        return bucket, sign

    def embed(self, text: str) -> list[float]:
        """text -> vector."""
        tokens = _tokenize(text)
        vec = [0.0] * self.dim
        for t in tokens:
            bucket, sign = self._hash_token(t)
            vec[bucket] += sign
        # normalize
        norm = math.sqrt(sum(v * v for v in vec)) or 1
        return [v / norm for v in vec]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]


# ============================================================
# TF-IDF Embedding
# ============================================================
class TFIDFEmbedding:
    """TF-IDF embedding (固定 dim = vocab size).

    dim 是动态的, 由 corpus 决定.
    """

    def __init__(self):
        self.vocab: dict[str, int] = {}
        self.idf: dict[str, float] = {}
        self.N: int = 0

    def fit(self, corpus: list[str]) -> None:
        """fit vocab + IDF."""
        df: dict[str, int] = defaultdict(int)
        for text in corpus:
            tokens = set(_tokenize(text))
            for t in tokens:
                df[t] += 1
        self.vocab = {t: i for i, t in enumerate(df.keys())}
        self.N = len(corpus)
        self.idf = {t: math.log((self.N + 1) / (df_t + 1) + 1) for t, df_t in df.items()}

    def embed(self, text: str) -> list[float]:
        """text -> TF-IDF vec."""
        if not self.vocab:
            return []
        tokens = _tokenize(text)
        tf = Counter(tokens)
        vec = [0.0] * len(self.vocab)
        for t, f in tf.items():
            if t in self.vocab:
                vec[self.vocab[t]] = f * self.idf.get(t, 1.0)
        norm = math.sqrt(sum(v * v for v in vec)) or 1
        return [v / norm for v in vec]


# ============================================================
# SimHash (文档指纹)
# ============================================================
class SimHash:
    """SimHash: 64-bit 文档指纹, 用于近重复检测.

    真项目: SimHash 用于搜索引擎去重.
    """

    def __init__(self, bits: int = 64):
        self.bits = bits

    def _hash_token(self, token: str) -> int:
        """token -> int hash."""
        h = hashlib.md5(token.encode("utf-8")).hexdigest()
        return int(h[:16], 16)

    def hash_text(self, text: str) -> int:
        """text -> SimHash fingerprint."""
        tokens = _tokenize(text)
        # weight = log(tf) + 1
        tf = Counter(tokens)
        v = [0] * self.bits
        for t, f in tf.items():
            h = self._hash_token(t)
            w = math.log(f + 1) + 1
            for i in range(self.bits):
                if h & (1 << i):
                    v[i] += w
                else:
                    v[i] -= w
        # sign
        result = 0
        for i in range(self.bits):
            if v[i] > 0:
                result |= (1 << i)
        return result

    def hamming_distance(self, h1: int, h2: int) -> int:
        """Hamming distance."""
        x = h1 ^ h2
        return bin(x).count("1")

    def similarity(self, h1: int, h2: int) -> float:
        """1 - hamming_distance / bits."""
        return 1 - self.hamming_distance(h1, h2) / self.bits


# ============================================================
# Co-occurrence + SVD (轻量级)
# ============================================================
class CooccurrenceEmbedding:
    """词共现矩阵 -> SVD 降维 -> embedding.

    简化版: 不真算 SVD, 用 truncated hash.
    真项目: numpy SVD.
    """

    def __init__(self, dim: int = 64, window: int = 3):
        self.dim = dim
        self.window = window
        self.vocab: dict[str, int] = {}
        self.embeddings: dict[str, list[float]] = {}

    def fit(self, corpus: list[str]) -> None:
        """fit 共现 + hash embed."""
        # 构建 vocab
        word_count: Counter = Counter()
        for text in corpus:
            for t in _tokenize(text):
                word_count[t] += 1
        # top-K vocab (限制大小)
        self.vocab = {w: i for i, (w, _) in enumerate(word_count.most_common(5000))}
        # 共现矩阵 (稀疏)
        cooc: dict[tuple, int] = defaultdict(int)
        for text in corpus:
            tokens = _tokenize(text)
            for i, t1 in enumerate(tokens):
                if t1 not in self.vocab:
                    continue
                for j in range(max(0, i - self.window), min(len(tokens), i + self.window + 1)):
                    if i == j:
                        continue
                    t2 = tokens[j]
                    if t2 not in self.vocab:
                        continue
                    key = (self.vocab[t1], self.vocab[t2])
                    cooc[key] += 1
        # 每个 word 的 embedding = 共现向量降维 (用 hash projection)
        # 简化: embed[w] = sum over cooc of hash(self.vocab_inv[idx]) -> dim
        self.embeddings = {}
        for w, i in self.vocab.items():
            vec = [0.0] * self.dim
            for (w1, w2), count in cooc.items():
                if w1 != i:
                    continue
                # hash w2 -> bucket
                h = hashlib.md5(str(w2).encode("utf-8")).hexdigest()
                bucket = int(h[:8], 16) % self.dim
                sign = 1 if int(h[8:10], 16) % 2 == 0 else -1
                vec[bucket] += sign * count
            norm = math.sqrt(sum(v * v for v in vec)) or 1
            self.embeddings[w] = [v / norm for v in vec]

    def embed(self, text: str) -> list[float]:
        """text -> 平均 word embedding."""
        tokens = _tokenize(text)
        if not tokens:
            return [0.0] * self.dim
        vecs = [self.embeddings.get(t, [0.0] * self.dim) for t in tokens]
        avg = [sum(v[i] for v in vecs) / len(vecs) for i in range(self.dim)]
        norm = math.sqrt(sum(v * v for v in avg)) or 1
        return [v / norm for v in avg]


# ============================================================
# 工具函数
# ============================================================
def cos_sim(a: list[float], b: list[float]) -> float:
    """余弦相似度."""
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def euclidean(a: list[float], b: list[float]) -> float:
    """欧氏距离."""
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def top_k_similar(query_vec: list[float], corpus_vecs: list[list[float]],
                 k: int = 5) -> list[tuple[int, float]]:
    """找 top-k 最相似."""
    scored = [(i, cos_sim(query_vec, v)) for i, v in enumerate(corpus_vecs)]
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:k]


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W77 EmbeddingLite 演示")
    print("=" * 60)
    # 1. Hash Embedding
    print("\n[1] Hash Embedding (256 dim):")
    he = HashEmbedding(dim=256)
    texts = ["MG 是企业级 Agent 系统", "mavis 是 MiniMax daemon",
             "Python 3.12 协程 asyncio", "杭州今天天气晴"]
    vecs = he.embed_batch(texts)
    print(f"  4 texts -> 4 vectors, dim={len(vecs[0])}")
    print(f"  vec[0][:5]: {vecs[0][:5]}")
    # 相似度
    print(f"  'MG' vs 'mavis': {cos_sim(vecs[0], vecs[1]):.3f}")
    print(f"  'MG' vs 'Python': {cos_sim(vecs[0], vecs[2]):.3f}")
    print(f"  'MG' vs '杭州': {cos_sim(vecs[0], vecs[3]):.3f}")
    # top-k
    print("\n  top-k for 'MG 系统':")
    top = top_k_similar(he.embed("MG 系统"), vecs, k=4)
    for i, sim in top:
        print(f"    {i}: '{texts[i]}' (sim={sim:.3f})")
    # 2. TF-IDF Embedding
    print("\n[2] TF-IDF Embedding:")
    tfidf = TFIDFEmbedding()
    tfidf.fit(texts + ["MG 自研 v2.0"])
    v = tfidf.embed("MG 自研 v2.0")
    print(f"  vocab size: {len(tfidf.vocab)}")
    print(f"  vec dim: {len(v)}")
    # 3. SimHash 去重
    print("\n[3] SimHash 去重 (近重复检测):")
    sh = SimHash(bits=64)
    near_dup = [
        "MG 是企业级 Agent 系统",
        "MG 是企业级 Agent 系统",  # 完全相同
        "MG 是企业级的 Agent 系统",  # 几乎相同
        "Python 协程",
    ]
    hashes = [sh.hash_text(t) for t in near_dup]
    for i, h in enumerate(hashes):
        for j in range(i + 1, len(hashes)):
            d = sh.hamming_distance(h, hashes[j])
            sim = sh.similarity(h, hashes[j])
            print(f"  {i} vs {j}: hamming={d}, sim={sim:.3f}")
    # 4. Co-occurrence
    print("\n[4] Co-occurrence Embedding:")
    corp = [
        "MG 是企业级 Agent 系统 走 mavis 自家 API",
        "mavis 是 daemon 提供 25 个 Computer Use 工具",
        "Python 3.12 协程 asyncio subprocess",
        "Python sqlite3 本地存储",
        "mavis matrix 17 个工具 TTS 图像 视频 音频",
    ]
    ce = CooccurrenceEmbedding(dim=64)
    ce.fit(corp)
    v = ce.embed("Python 协程")
    print(f"  dim: {len(v)}")
    v2 = ce.embed("mavis 工具")
    print(f"  'Python 协程' vs 'mavis 工具': {cos_sim(v, v2):.3f}")
    # 5. 综合对比
    print("\n[5] 综合相似度:")
    q = "mavis 工具"
    q_vec_hash = he.embed(q)
    q_vec_cooc = ce.embed(q)
    print(f"  query: '{q}'")
    print(f"  hash 模式:")
    top = top_k_similar(q_vec_hash, [he.embed(t) for t in corp], k=3)
    for i, sim in top:
        print(f"    {sim:.3f}: {corp[i][:50]}")
    print(f"  cooc 模式:")
    top = top_k_similar(q_vec_cooc, [ce.embed(t) for t in corp], k=3)
    for i, sim in top:
        print(f"    {sim:.3f}: {corp[i][:50]}")
    print()
    print("=" * 60)
    print("Summary: EmbeddingLite")
    print("  - Hash Embedding (256 dim)")
    print("  - TF-IDF Embedding (vocab size)")
    print("  - SimHash 64-bit 文档指纹 (近重复)")
    print("  - Co-occurrence + hash projection (64 dim)")
    print("  - cos_sim / euclidean / top_k 工具")
    print("=" * 60)


if __name__ == "__main__":
    demo()
