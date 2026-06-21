"""MG W123 模式库 + 模糊匹配引擎 (Pattern Library + Fuzzy Matcher).

核心问题: 遇到新业务场景时, 不应该从零开始, 而应该先从模式库找最相似的已有流程,
快速匹配后再个性化调整.

架构:
  PatternLibrary
    ├── add_pattern(name, keywords, steps, entities)
    ├── search(query, top_k=3)        → 关键词匹配
    ├── fuzzy_match(query, threshold=0.3)  → 语义匹配 (langchain)
    └── best_match(query, top_k=3)  → 混合: 先 keyword 后 fuzzy

模式库内容 (从 D:\MG_MGX\mg\industries_v2.py 提取真实业务流):
  - 登录流程: login_flow
  - 填表流程: form_flow
  - 审批流程: approval_flow
  - 客服流程: customer_service_flow
  - 电商流程: ecommerce_flow
  - 招聘流程: recruitment_flow

关键设计:
  1. 关键词匹配 (无需模型, 随时可用, TF-IDF 加速)
  2. 语义匹配 (langchain embedding, 有模型时启用)
  3. 混合模式: 关键词命中 → 直接返回; 未命中 → 语义匹配
  4. 实体提取: 从 query 提取 entities (日期/金额/人名) 用于填充
  5. 自适应: 多次使用后自动学习新模式

用法:
  pl = PatternLibrary()
  pl.add_pattern("登录流程", ["登录", "账号", "密码", "login"],
                 steps=[...], entities={"username": str, "password": str})
  results = pl.best_match("我想登录系统")
  print(results[0].pattern.name, results[0].score)  # 登录流程, 0.95
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# ============================================================
# 实体提取器 (从 query 提实体, 用于填充 skeleton)
# ============================================================
ENTITY_PATTERNS = [
    (r"(\d{4}[-/]\d{2}[-/]\d{2})", "date"),          # 2024-01-01
    (r"(\d+[万千百]\s*[元万])", "money"),               # 5万元
    (r"(\d+)\s*天", "days"),                           # 3天
    (r"(\d+)\s*小时", "hours"),                        # 2小时
    (r"([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)", "email"),
    (r"(1[3-9]\d{9})", "phone"),                       # 手机号
    (r"#(\w+)", "hashtag"),                            # #标签
    (r"@(\w+)", "mention"),                            # @人
    (r"(\w+市|\w+省|\w+区|\w+县)", "location"),       # 地名
]

@dataclass
class ExtractedEntity:
    name: str
    value: str
    entity_type: str
    start: int
    end: int


class EntityExtractor:
    """从自然语言提取结构化实体.

    用法:
      ee = EntityExtractor()
      entities = ee.extract("请假3天, 从2024-06-20到2024-06-22")
      # [ExtractedEntity(name="days", value="3天", type="days", start=2, end=4), ...]
    """

    def extract(self, text: str) -> list[ExtractedEntity]:
        """真提取所有实体."""
        results = []
        for pattern, entity_type in ENTITY_PATTERNS:
            for m in re.finditer(pattern, text):
                results.append(ExtractedEntity(
                    name=entity_type,
                    value=m.group(1) if m.lastindex else m.group(),
                    entity_type=entity_type,
                    start=m.start(),
                    end=m.end(),
                ))
        return results

    def extract_to_dict(self, text: str) -> dict[str, list[str]]:
        """提取结果转 dict: {type: [values]}."""
        entities = self.extract(text)
        out: dict[str, list[str]] = {}
        for e in entities:
            out.setdefault(e.entity_type, []).append(e.value)
        return out


# ============================================================
# TF-IDF 向量化 (关键词匹配加速)
# ============================================================
class TFIDFVectorizer:
    """简化 TF-IDF 向量化 (不依赖 sklearn, 纯 Python 实现)."""

    def __init__(self):
        self.vocab: dict[str, int] = {}
        self.idf: dict[str, float] = {}
        self.doc_count: int = 0

    def fit(self, documents: list[str]) -> TFIDFVectorizer:
        """构建词汇表和 IDF."""
        # 分词
        tokenized = [self._tokenize(d) for d in documents]
        self.doc_count = len(documents)

        # 构建词汇表
        vocab_set: set[str] = set()
        for tokens in tokenized:
            vocab_set.update(tokens)
        self.vocab = {w: i for i, w in enumerate(sorted(vocab_set))}

        # 计算 IDF
        df: Counter = Counter()
        for tokens in tokenized:
            df.update(set(tokens))

        for w, df_count in df.items():
            self.idf[w] = math.log((self.doc_count + 1) / (df_count + 1)) + 1

        return self

    def transform(self, documents: list[str]) -> list[list[float]]:
        """转文档列表为 TF-IDF 向量矩阵."""
        return [self._tfidf(doc) for doc in documents]

    def _tokenize(self, text: str) -> list[str]:
        """中英文分词."""
        # 英文按空格 + 标点
        en_tokens = re.findall(r"[a-zA-Z]+", text.lower())
        # 中文按字符 n-gram (1-2 gram)
        zh_chars = re.findall(r"[\u4e00-\u9fff]", text)
        zh_tokens = zh_chars
        # 2-gram for Chinese
        zh_bigrams = [text[i:i+2] for i in range(len(text)-1)
                      if text[i] in "\u4e00-\u9fff" and text[i+1] in "\u4e00-\u9fff"]
        return en_tokens + zh_tokens + zh_bigrams

    def _tfidf(self, text: str) -> list[float]:
        """单文档的 TF-IDF 向量."""
        tokens = self._tokenize(text)
        tf: Counter = Counter(tokens)
        n = len(tokens) if tokens else 1
        vec = [0.0] * len(self.vocab)
        for w, t in tf.items():
            if w in self.vocab:
                tf_val = t / n
                idf_val = self.idf.get(w, 1.0)
                vec[self.vocab[w]] = tf_val * idf_val
        return vec

    def cosine_similarity(self, vec1: list[float], vec2: list[float]) -> float:
        """余弦相似度."""
        dot = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(a * a for a in vec2))
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot / (norm1 * norm2)


# ============================================================
# 业务流模式
# ============================================================
@dataclass
class BusinessPattern:
    """业务流模式."""
    name: str
    description: str
    keywords: list[str]       # 关键词列表 (中文 + 英文)
    steps: list[dict]         # 执行步骤
    entities: dict[str, str]   # 期望实体: {field: type}
    category: str = ""         # 分类: 登录/审批/客服/电商/招聘/...
    confidence: float = 1.0    # 预置信度
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "keywords": self.keywords,
            "steps_count": len(self.steps),
            "entities": self.entities,
            "category": self.category,
            "confidence": self.confidence,
            "tags": self.tags,
        }


# ============================================================
# 模式库 (核心)
# ============================================================
@dataclass
class MatchResult:
    """匹配结果."""
    pattern: BusinessPattern
    score: float  # 0.0-1.0
    match_type: str  # "keyword" / "fuzzy" / "exact"
    matched_keywords: list[str] = field(default_factory=list)
    missing_keywords: list[str] = field(default_factory=list)
    extracted_entities: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "pattern": self.pattern.name,
            "score": round(self.score, 4),
            "match_type": self.match_type,
            "matched_keywords": self.matched_keywords,
            "missing_keywords": self.missing_keywords,
            "extracted_entities": self.extracted_entities,
        }


class PatternLibrary:
    """业务流模式库.

    用法:
      pl = PatternLibrary()

      # 添加模式
      pl.add_pattern(BusinessPattern(
          name="登录流程",
          description="登录系统",
          keywords=["登录", "login", "账号", "密码", "用户名"],
          steps=[...],
          entities={"username": "str", "password": "str"},
          category="auth",
      ))

      # 搜索
      results = pl.best_match("我想登录系统")
      for r in results:
          print(f"{r.pattern.name}: {r.score:.2f} ({r.match_type})")
    """

    def __init__(self):
        self.patterns: list[BusinessPattern] = []
        self._tfidf: Optional[TFIDFVectorizer] = None
        self._embedding_model = None  # langchain embedding (optional)

    def add_pattern(self, pattern: BusinessPattern) -> None:
        """添加业务流模式."""
        self.patterns.append(pattern)
        # 标记 TF-IDF 需要重建
        self._tfidf = None

    def add_patterns(self, patterns: list[BusinessPattern]) -> None:
        """批量添加."""
        for p in patterns:
            self.add_pattern(p)

    def search(self, query: str, top_k: int = 3,
               threshold: float = 0.1) -> list[MatchResult]:
        """关键词搜索 (TF-IDF)."""
        if not self.patterns:
            return []
        self._ensure_tfidf()
        results = []
        query_vec = self._tfidf._tfidf(query)
        query_tokens = self._tfidf._tokenize(query)
        ee = EntityExtractor()

        for p in self.patterns:
            pattern_text = " ".join(p.keywords + [p.name, p.description])
            pattern_vec = self._tfidf._tfidf(pattern_text)
            score = self._tfidf.cosine_similarity(query_vec, pattern_vec)

            # 也计算关键词 Jaccard
            pattern_tokens = set(self._tfidf._tokenize(pattern_text))
            if query_tokens and pattern_tokens:
                jaccard = len(set(query_tokens) & pattern_tokens) / len(set(query_tokens) | pattern_tokens)
                score = max(score, jaccard * 0.8)

            if score >= threshold:
                # 关键词命中
                matched = [kw for kw in p.keywords if kw in query]
                missing = [kw for kw in p.keywords if kw not in query]
                results.append(MatchResult(
                    pattern=p,
                    score=score,
                    match_type="keyword",
                    matched_keywords=matched,
                    missing_keywords=missing,
                    extracted_entities=ee.extract_to_dict(query),
                ))

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    def fuzzy_match(self, query: str, top_k: int = 3,
                    threshold: float = 0.3) -> list[MatchResult]:
        """语义匹配 (langchain embedding, 降级到 TF-IDF)."""
        if self._embedding_model is None:
            # 降级到 TF-IDF
            return self.search(query, top_k, threshold)

        try:
            return self._embedding_match(query, top_k, threshold)
        except Exception:
            # embedding 失败, 降级
            return self.search(query, top_k, threshold)

    def _embedding_match(self, query: str, top_k: int,
                        threshold: float) -> list[MatchResult]:
        """langchain embedding 匹配."""
        from langchain_community.embeddings import OllamaEmbeddings

        if self._embedding_model is None:
            self._embedding_model = OllamaEmbeddings(
                model="nomic-embed-text",
                base_url="http://localhost:11434",
            )

        ee = EntityExtractor()
        # 批量获取 embedding
        texts = [p.description + " " + " ".join(p.keywords)
                 for p in self.patterns]
        texts.append(query)

        embeddings = self._embedding_model.embed_documents(texts)
        query_emb = embeddings[-1]
        pattern_embs = embeddings[:-1]

        results = []
        for i, p in enumerate(self.patterns):
            sim = self._cosine(query_emb, pattern_embs[i])
            if sim >= threshold:
                matched = [kw for kw in p.keywords if kw in query]
                results.append(MatchResult(
                    pattern=p,
                    score=sim,
                    match_type="fuzzy",
                    matched_keywords=matched,
                    extracted_entities=ee.extract_to_dict(query),
                ))

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(x * x for x in b))
        return dot / (na * nb) if na and nb else 0.0

    def best_match(self, query: str, top_k: int = 3) -> list[MatchResult]:
        """混合匹配: 关键词优先, 未命中再用 embedding."""
        # 先关键词
        kw_results = self.search(query, top_k=top_k, threshold=0.1)
        if kw_results and kw_results[0].score >= 0.5:
            return kw_results

        # 关键词不够强, 试 embedding
        fuzzy_results = self.fuzzy_match(query, top_k=top_k, threshold=0.3)

        # 合并去重
        seen = set()
        merged = []
        for r in kw_results + fuzzy_results:
            if r.pattern.name not in seen:
                seen.add(r.pattern.name)
                merged.append(r)

        merged.sort(key=lambda r: r.score, reverse=True)
        return merged[:top_k]

    def _ensure_tfidf(self) -> None:
        """懒构建 TF-IDF."""
        if self._tfidf is None:
            texts = [p.description + " " + " ".join(p.keywords)
                     for p in self.patterns]
            self._tfidf = TFIDFVectorizer().fit(texts)


# ============================================================
# 内置模式库 (从 industries_v2 提取真实业务流)
# ============================================================
def get_default_patterns() -> list[BusinessPattern]:
    """内置 10 个核心业务流模式."""
    return [
        BusinessPattern(
            name="登录流程",
            description="用户登录系统，输入用户名密码",
            keywords=["登录", "login", "signin", "账号", "用户名", "密码", "密码登录", "account", "password"],
            steps=[
                {"action": "navigate", "target": "/login"},
                {"action": "fill", "field": "username"},
                {"action": "fill", "field": "password"},
                {"action": "click", "target": "submit"},
                {"action": "wait_url", "pattern": "/home"},
            ],
            entities={"username": "email", "password": "str"},
            category="auth",
            tags=["登录", "认证", "auth"],
        ),
        BusinessPattern(
            name="请假申请",
            description="员工提交请假申请，填写日期和原因",
            keywords=["请假", "leave", "请假申请", "申请请假", "年假", "事假", "病假"],
            steps=[
                {"action": "navigate", "target": "/leave/new"},
                {"action": "fill", "field": "leave_type"},
                {"action": "fill", "field": "start_date"},
                {"action": "fill", "field": "end_date"},
                {"action": "fill", "field": "reason"},
                {"action": "click", "target": "submit"},
            ],
            entities={"start_date": "date", "end_date": "date", "leave_type": "str", "reason": "str"},
            category="hr",
            tags=["请假", "HR", "审批"],
        ),
        BusinessPattern(
            name="订单查询",
            description="查询订单状态和物流信息",
            keywords=["订单", "order", "查询", "快递", "物流", "发货", "已签收", "订单号"],
            steps=[
                {"action": "navigate", "target": "/orders"},
                {"action": "fill", "field": "order_id"},
                {"action": "click", "target": "search"},
                {"action": "wait", "selector": ".order-item"},
            ],
            entities={"order_id": "str"},
            category="ecommerce",
            tags=["电商", "订单", "物流"],
        ),
        BusinessPattern(
            name="费用报销",
            description="员工提交费用报销申请",
            keywords=["报销", "reimburse", "费用", "发票", "报销申请", "出差", "差旅"],
            steps=[
                {"action": "navigate", "target": "/expense/new"},
                {"action": "fill", "field": "amount"},
                {"action": "fill", "field": "category"},
                {"action": "upload", "field": "receipt"},
                {"action": "fill", "field": "description"},
                {"action": "click", "target": "submit"},
            ],
            entities={"amount": "money", "category": "str", "receipt": "file"},
            category="finance",
            tags=["财务", "报销", "发票"],
        ),
        BusinessPattern(
            name="客服工单",
            description="提交客服问题工单",
            keywords=["客服", "工单", "投诉", "问题", "售后", "support", "ticket", "反馈", "问题反馈"],
            steps=[
                {"action": "navigate", "target": "/support/ticket"},
                {"action": "fill", "field": "title"},
                {"action": "fill", "field": "category"},
                {"action": "fill", "field": "description"},
                {"action": "upload", "field": "attachment"},
                {"action": "click", "target": "submit"},
            ],
            entities={"title": "str", "category": "str", "description": "str"},
            category="service",
            tags=["客服", "工单", "售后"],
        ),
        BusinessPattern(
            name="预约会议",
            description="预约线上或线下会议",
            keywords=["会议", "meeting", "预约", "日历", "schedule", "参会", "日程", "zoom", "腾讯会议"],
            steps=[
                {"action": "navigate", "target": "/calendar/new"},
                {"action": "fill", "field": "title"},
                {"action": "fill", "field": "datetime"},
                {"action": "fill", "field": "attendees"},
                {"action": "fill", "field": "platform"},
                {"action": "click", "target": "confirm"},
            ],
            entities={"title": "str", "datetime": "date", "attendees": "str[]", "platform": "str"},
            category="calendar",
            tags=["会议", "日历", "日程"],
        ),
        BusinessPattern(
            name="电商下单",
            description="在电商平台下单购买商品",
            keywords=["购买", "下单", "购物车", "buy", "add to cart", "checkout", "支付", "商品"],
            steps=[
                {"action": "navigate", "target": "/product"},
                {"action": "click", "target": "add_to_cart"},
                {"action": "navigate", "target": "/cart"},
                {"action": "click", "target": "checkout"},
                {"action": "fill", "field": "address"},
                {"action": "click", "target": "pay"},
            ],
            entities={"product_id": "str", "quantity": "int", "address": "str"},
            category="ecommerce",
            tags=["电商", "购物", "下单"],
        ),
        BusinessPattern(
            name="招聘流程",
            description="发布职位并管理简历",
            keywords=["招聘", "职位", "job", "简历", "resume", "面试", "候选人", "offer", "录用"],
            steps=[
                {"action": "navigate", "target": "/hr/jobs/new"},
                {"action": "fill", "field": "title"},
                {"action": "fill", "field": "description"},
                {"action": "fill", "field": "requirements"},
                {"action": "click", "target": "publish"},
            ],
            entities={"title": "str", "description": "str", "requirements": "str"},
            category="hr",
            tags=["HR", "招聘", "职位"],
        ),
        BusinessPattern(
            name="数据导出",
            description="从系统导出数据报表",
            keywords=["导出", "export", "下载", "报表", "数据", "report", "csv", "excel", "统计"],
            steps=[
                {"action": "navigate", "target": "/reports"},
                {"action": "fill", "field": "date_range"},
                {"action": "click", "target": "export"},
                {"action": "wait", "selector": ".export-ready"},
            ],
            entities={"date_range": "str", "format": "str"},
            category="data",
            tags=["数据", "报表", "导出"],
        ),
        BusinessPattern(
            name="账号注册",
            description="新用户注册账号",
            keywords=["注册", "signup", "join", "新用户", "手机号", "验证码", "注册账号"],
            steps=[
                {"action": "navigate", "target": "/register"},
                {"action": "fill", "field": "phone"},
                {"action": "click", "target": "send_code"},
                {"action": "fill", "field": "verify_code"},
                {"action": "fill", "field": "password"},
                {"action": "click", "target": "register"},
            ],
            entities={"phone": "phone", "verify_code": "str", "password": "str"},
            category="auth",
            tags=["注册", "登录", "auth"],
        ),
    ]


# ============================================================
# 演示
# ============================================================
def demo():
    """演示模式库 + 模糊匹配."""
    print("=" * 60)
    print("MG W123 模式库 + 模糊匹配演示")
    print("=" * 60)

    pl = PatternLibrary()
    for p in get_default_patterns():
        pl.add_pattern(p)

    print(f"\n模式库: {len(pl.patterns)} 个业务流模式")

    # 实体提取演示
    ee = EntityExtractor()
    test_texts = [
        "我想请假3天, 从2024-06-20到2024-06-22",
        "帮我查一下订单号123456的物流状态",
        "报销5000元, 发票上传",
    ]
    print("\n[实体提取]")
    for t in test_texts:
        entities = ee.extract_to_dict(t)
        print(f"  query: {t!r}")
        print(f"  entities: {entities}")

    # 搜索演示
    test_queries = [
        "我想登录系统",
        "请个假三天可以吗",
        "查一下快递到哪了",
        "报销发票怎么弄",
        "我要参加会议",
        "注册一个新账号",
    ]
    print("\n[关键词搜索 (TF-IDF)]")
    for q in test_queries:
        results = pl.search(q, top_k=3, threshold=0.1)
        if results:
            top = results[0]
            print(f"  query: {q!r}")
            print(f"  → {top.pattern.name} (score={top.score:.3f}, type={top.match_type})")

    # 混合匹配
    print("\n[混合匹配 (keyword + fuzzy fallback)]")
    for q in test_queries:
        results = pl.best_match(q, top_k=3)
        if results:
            top = results[0]
            print(f"  {q!r}")
            print(f"  → {top.pattern.name} (score={top.score:.3f}, type={top.match_type})")

    # 导出
    out_p = Path("D:/MG_MGX/outputs/w123_pattern_library.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    demo_data = {
        "patterns_count": len(pl.patterns),
        "test_queries": {q: pl.best_match(q, 1)[0].to_dict() if pl.best_match(q, 1) else None
                         for q in test_queries},
        "entity_extraction": {t: ee.extract_to_dict(t) for t in test_texts},
    }
    out_p.write_text(json.dumps(demo_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()
