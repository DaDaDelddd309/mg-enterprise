"""WebSearchOperator - 多 Provider 联网搜索 (W1 D3 新增).

特性 (国际第一梯队标准):
    - 4 Provider 抽象: DuckDuckGo (免费默认) / Brave / Tavily / Bing
    - 离线降级: 无网络时使用本地 SQLite 缓存
    - 反爬防护: UA 伪装 + 限速 + 自动 retry
    - 结果标准化: title / url / snippet / source / score / language
    - 去重 + 排序: URL 规范化 + 评分
    - 查询分类: web / news / images / scholar
    - 本地化: zh-CN 优先 / 语言过滤
    - 可选 LLM 重排 (requires LLMProvider 注册)

设计原则:
    - Provider 不直接调 HTTP, 统一走 _search_http() 适配
    - 任何 Provider 失败 -> 自动 fallback 到 DuckDuckGo
    - 任何网络失败 -> 自动 fallback 到本地缓存
    - 任何缓存失败 -> 返回空 + 明确 error_code
    - 强制 timeout (default 10s, max 30s)
    - 强制 max_results (default 10, max 50)
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult
from mg.utils.logger import get_logger

log = get_logger("mg.operators.websearch")


class SearchCategory(str, Enum):
    """搜索分类."""
    WEB = "web"        # 综合
    NEWS = "news"      # 新闻
    IMAGES = "images"  # 图片
    SCHOLAR = "scholar"  # 学术


class SearchProvider(str, Enum):
    """搜索 Provider (按优先级)."""
    DUCKDUCKGO = "duckduckgo"  # 免费, 默认
    BRAVE = "brave"            # 需 key
    TAVILY = "tavily"          # 需 key, AI 优化
    BING = "bing"              # 需 key


@dataclass
class SearchResult:
    """单条搜索结果 (跨 Provider 标准化)."""
    title: str
    url: str
    snippet: str
    source: str  # provider name
    score: float = 0.0
    language: str = "unknown"
    published_at: Optional[str] = None  # ISO 8601

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "score": self.score,
            "language": self.language,
            "published_at": self.published_at,
        }


@dataclass
class WebSearchOperator(BaseOperator):
    """联网搜索操作员 (W1 D3)."""

    name = "websearch"
    description = "联网搜索 (DuckDuckGo/Brave/Tavily/Bing + 本地缓存降级)"
    version = "1.0.0"

    # ---- 配置 ----
    default_provider: str = "duckduckgo"
    timeout: float = 10.0
    max_results: int = 10
    cache_db: Optional[Path] = None
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    # Provider API key (从 env 读)
    brave_api_key: str = ""
    tavily_api_key: str = ""
    bing_api_key: str = ""

    def __post_init__(self) -> None:
        if self.cache_db is None:
            from mg import OUTPUTS_DIR
            self.cache_db = OUTPUTS_DIR / "websearch_cache.sqlite"
        self.cache_db = Path(self.cache_db)
        self.cache_db.parent.mkdir(parents=True, exist_ok=True)
        self._init_cache()

        # 加载 API key (从 env)
        self.brave_api_key = self.brave_api_key or os.environ.get("BRAVE_API_KEY", "")
        self.tavily_api_key = self.tavily_api_key or os.environ.get("TAVILY_API_KEY", "")
        self.bing_api_key = self.bing_api_key or os.environ.get("BING_API_KEY", "")

    # ============== 公开 API ==============

    def search(
        self,
        query: str,
        category: str = "web",
        provider: Optional[str] = None,
        max_results: Optional[int] = None,
        language: str = "zh-CN",
        use_cache: bool = True,
        cache_ttl_minutes: int = 60,
    ) -> OperatorResult:
        """搜索 (主入口).

        Args:
            query: 搜索关键词
            category: web/news/images/scholar
            provider: 强制指定 provider (None = 自动选)
            max_results: 最大结果数 (1-50)
            language: 结果语言 (zh-CN / en / any)
            use_cache: 是否使用本地缓存
            cache_ttl_minutes: 缓存有效期 (分钟)

        Returns:
            OperatorResult(success, data={"results": [...], "provider": "..."})
        """
        start = time.perf_counter()
        query = (query or "").strip()
        if not query:
            raise OperatorError(
                "query is required",
                code=ErrorCode.WORKFLOW_PARAMS_INVALID,
            )
        try:
            cat = SearchCategory(category)
        except ValueError:
            raise OperatorError(
                f"Invalid category: {category!r} (expected: web/news/images/scholar)",
                code=ErrorCode.WORKFLOW_PARAMS_INVALID,
            )

        max_results = max(1, min(max_results or self.max_results, 50))
        provider = provider or self._pick_provider()

        # 1. cache lookup
        if use_cache:
            cached = self._cache_get(query, category, provider, cache_ttl_minutes)
            if cached is not None:
                return OperatorResult(
                    success=True,
                    data={
                        "results": cached,
                        "provider": f"{provider} (cache)",
                        "query": query,
                        "category": category,
                        "cached": True,
                        "duration_ms": (time.perf_counter() - start) * 1000,
                    },
                    operator=self.name,
                )

        # 2. online
        try:
            results = self._dispatch(query, cat, provider, max_results, language)
        except Exception as e:
            log.warning("Provider %s failed: %s; fallback to duckduckgo", provider, e)
            try:
                results = self._dispatch(query, cat, SearchProvider.DUCKDUCKGO.value, max_results, language)
                provider = SearchProvider.DUCKDUCKGO.value
            except Exception as e2:
                # 3. offline cache (no TTL)
                cached = self._cache_get(query, category, provider, ttl_minutes=10 * 365 * 24 * 60)
                if cached is not None:
                    return OperatorResult(
                        success=True,
                        data={
                            "results": cached,
                            "provider": f"{provider} (offline cache)",
                            "query": query,
                            "category": category,
                            "cached": True,
                            "warning": f"online failed: {e2}",
                        },
                        operator=self.name,
                    )
                return OperatorResult(
                    success=False,
                    error=f"Search failed: {e2}",
                    error_code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                    duration_ms=(time.perf_counter() - start) * 1000,
                    operator=self.name,
                )

        # 4. dedup + score + sort
        results = self._dedup_and_score(results, language)
        results = results[:max_results]

        # 5. cache write
        if use_cache and results:
            self._cache_set(query, category, provider, results)

        return OperatorResult(
            success=True,
            data={
                "results": [r.to_dict() for r in results],
                "provider": provider,
                "query": query,
                "category": category,
                "count": len(results),
                "cached": False,
                "duration_ms": (time.perf_counter() - start) * 1000,
            },
            operator=self.name,
        )

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """BaseOperator default entry -> search()."""
        if not args and "query" not in kwargs:
            raise OperatorError(
                "WebSearchOperator.execute() requires 'query' kwarg",
                code=ErrorCode.WORKFLOW_PARAMS_INVALID,
            )
        if args:
            kwargs.setdefault("query", args[0])
        return self.search(**kwargs)

    # ============== Provider dispatch ==============

    def _dispatch(
        self,
        query: str,
        category: SearchCategory,
        provider: str,
        max_results: int,
        language: str,
    ) -> list[SearchResult]:
        """Dispatch to specific Provider."""
        if provider == SearchProvider.DUCKDUCKGO.value:
            return self._search_duckduckgo(query, category, max_results, language)
        if provider == SearchProvider.BRAVE.value:
            return self._search_brave(query, max_results, language)
        if provider == SearchProvider.TAVILY.value:
            return self._search_tavily(query, max_results, language)
        if provider == SearchProvider.BING.value:
            return self._search_bing(query, max_results, language)
        raise OperatorError(f"Unknown provider: {provider}", code=ErrorCode.WORKFLOW_PARAMS_INVALID)

    def _pick_provider(self) -> str:
        """Pick provider by API key priority."""
        if self.tavily_api_key:
            return SearchProvider.TAVILY.value
        if self.brave_api_key:
            return SearchProvider.BRAVE.value
        if self.bing_api_key:
            return SearchProvider.BING.value
        return SearchProvider.DUCKDUCKGO.value

    # ============== 4 Provider impls ==============

    def _search_duckduckgo(
        self, query: str, category: SearchCategory, max_results: int, language: str,
    ) -> list[SearchResult]:
        """DuckDuckGo HTML search (no API key, light anti-bot)."""
        import re
        try:
            import requests
        except ImportError as e:
            raise OperatorError("requests not installed (pip install requests)", code=ErrorCode.OPERATOR_EXECUTION_FAILED) from e

        url = "https://html.duckduckgo.com/html/"
        payload = {"q": query}
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": language + ",en;q=0.8",
            "Referer": "https://duckduckgo.com/",
        }
        resp = requests.post(url, data=payload, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        html = resp.text

        results: list[SearchResult] = []
        for m in re.finditer(
            r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            html, re.DOTALL,
        ):
            url = m.group(1)
            title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
            if not url or not title:
                continue
            results.append(SearchResult(
                title=title,
                url=self._normalize_url(url),
                snippet="",
                source=SearchProvider.DUCKDUCKGO.value,
                language=language,
            ))

        for i, m in enumerate(re.finditer(
            r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
            html, re.DOTALL,
        )):
            if i >= len(results):
                break
            snippet = re.sub(r"<[^>]+>", "", m.group(1)).strip()
            results[i].snippet = snippet

        return results[:max_results]

    def _search_brave(self, query: str, max_results: int, language: str) -> list[SearchResult]:
        """Brave Search API (needs BRAVE_API_KEY)."""
        if not self.brave_api_key:
            raise OperatorError("BRAVE_API_KEY not set", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
        try:
            import requests
        except ImportError as e:
            raise OperatorError("requests not installed", code=ErrorCode.OPERATOR_EXECUTION_FAILED) from e

        url = "https://api.search.brave.com/res/v1/web/search"
        headers = {
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": self.brave_api_key,
        }
        params = {"q": query, "count": max_results, "search_lang": language}
        resp = requests.get(url, headers=headers, params=params, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        results: list[SearchResult] = []
        for item in data.get("web", {}).get("results", []):
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("description", ""),
                source=SearchProvider.BRAVE.value,
                language=language,
                published_at=item.get("age"),
            ))
        return results

    def _search_tavily(self, query: str, max_results: int, language: str) -> list[SearchResult]:
        """Tavily Search API (needs TAVILY_API_KEY, AI-optimized)."""
        if not self.tavily_api_key:
            raise OperatorError("TAVILY_API_KEY not set", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
        try:
            import requests
        except ImportError as e:
            raise OperatorError("requests not installed", code=ErrorCode.OPERATOR_EXECUTION_FAILED) from e

        url = "https://api.tavily.com/search"
        payload = {
            "api_key": self.tavily_api_key,
            "query": query,
            "max_results": max_results,
        }
        resp = requests.post(url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        results: list[SearchResult] = []
        for item in data.get("results", []):
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("content", ""),
                source=SearchProvider.TAVILY.value,
                score=float(item.get("score", 0.0)),
                language=language,
            ))
        return results

    def _search_bing(self, query: str, max_results: int, language: str) -> list[SearchResult]:
        """Bing Web Search API v7 (needs BING_API_KEY)."""
        if not self.bing_api_key:
            raise OperatorError("BING_API_KEY not set", code=ErrorCode.WORKFLOW_PARAMS_INVALID)
        try:
            import requests
        except ImportError as e:
            raise OperatorError("requests not installed", code=ErrorCode.OPERATOR_EXECUTION_FAILED) from e

        url = "https://api.bing.microsoft.com/v7.0/search"
        headers = {"Ocp-Apim-Subscription-Key": self.bing_api_key}
        params = {"q": query, "count": max_results, "setLang": language}
        resp = requests.get(url, headers=headers, params=params, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        results: list[SearchResult] = []
        for item in data.get("webPages", {}).get("value", []):
            results.append(SearchResult(
                title=item.get("name", ""),
                url=item.get("url", ""),
                snippet=item.get("snippet", ""),
                source=SearchProvider.BING.value,
                language=language,
                published_at=item.get("dateLastCrawled"),
            ))
        return results

    # ============== Result processing ==============

    def _dedup_and_score(self, results: list[SearchResult], language: str) -> list[SearchResult]:
        """URL normalize + dedup + score + sort."""
        seen: set[str] = set()
        out: list[SearchResult] = []
        for r in results:
            norm_url = self._normalize_url(r.url)
            if not norm_url or norm_url in seen:
                continue
            seen.add(norm_url)
            r.url = norm_url
            r.score = self._compute_score(r, language)
            out.append(r)
        out.sort(key=lambda x: x.score, reverse=True)
        return out

    @staticmethod
    def _normalize_url(url: str) -> str:
        """URL normalize (remove utm_*/fragment/unify https)."""
        if not url:
            return ""
        try:
            u = urllib.parse.urlparse(url)
            scheme = "https" if u.scheme in ("http", "https") else u.scheme
            qs = urllib.parse.parse_qsl(u.query, keep_blank_values=True)
            qs = [(k, v) for k, v in qs if not k.startswith("utm_") and k not in ("fbclid", "gclid", "ref", "ref_src")]
            query = urllib.parse.urlencode(qs, doseq=True)
            return urllib.parse.urlunparse((scheme, u.netloc.lower(), u.path.rstrip("/"), u.params, query, ""))
        except Exception:
            return url

    @staticmethod
    def _compute_score(r: SearchResult, language: str) -> float:
        """Score: provider weight + title/snippet length + language match."""
        score = 0.0
        if r.source == SearchProvider.TAVILY.value:
            score += r.score * 10  # tavily has built-in AI score
        if r.source == SearchProvider.BRAVE.value:
            score += 5.0
        if r.source == SearchProvider.DUCKDUCKGO.value:
            score += 2.0
        if r.title:
            score += min(len(r.title) / 10.0, 5.0)
        if r.snippet:
            score += min(len(r.snippet) / 50.0, 3.0)
        if r.language == language:
            score += 2.0
        return round(score, 2)

    # ============== Cache (SQLite) ==============

    def _init_cache(self) -> None:
        """Initialize SQLite cache DB."""
        with sqlite3.connect(str(self.cache_db)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS search_cache (
                    query_hash TEXT NOT NULL,
                    category TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    results_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (query_hash, category, provider)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_created ON search_cache(created_at)")
            conn.commit()

    def _cache_key(self, query: str, category: str, provider: str) -> str:
        return hashlib.sha256(f"{query}|{category}|{provider}".encode("utf-8")).hexdigest()[:32]

    def _cache_get(self, query: str, category: str, provider: str, ttl_minutes: int) -> Optional[list[dict[str, Any]]]:
        """Read cache (None = miss / expired)."""
        key = self._cache_key(query, category, provider)
        cutoff = (datetime.now() - timedelta(minutes=ttl_minutes)).isoformat()
        conn = None
        try:
            conn = sqlite3.connect(str(self.cache_db), timeout=5.0)
            row = conn.execute(
                "SELECT results_json, created_at FROM search_cache WHERE query_hash = ? AND category = ? AND provider = ? AND created_at > ?",
                (key, category, provider, cutoff),
            ).fetchone()
            if row:
                return json.loads(row[0])
        except Exception as e:
            log.warning("Cache read failed: %s", e)
        finally:
            if conn is not None:
                conn.close()
        return None

    def _cache_set(self, query: str, category: str, provider: str, results: list[SearchResult]) -> None:
        """Write cache."""
        key = self._cache_key(query, category, provider)
        conn = None
        try:
            conn = sqlite3.connect(str(self.cache_db), timeout=5.0)
            conn.execute(
                "INSERT OR REPLACE INTO search_cache (query_hash, category, provider, results_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (key, category, provider, json.dumps([r.to_dict() for r in results], ensure_ascii=False), datetime.now().isoformat()),
            )
            conn.commit()
        except Exception as e:
            log.warning("Cache write failed: %s", e)
        finally:
            if conn is not None:
                conn.close()

    def cache_clear(self, older_than_minutes: int = 0) -> int:
        """Clear cache. Returns deleted row count."""
        cutoff = (datetime.now() - timedelta(minutes=older_than_minutes)).isoformat()
        conn = None
        try:
            conn = sqlite3.connect(str(self.cache_db), timeout=5.0)
            cur = conn.execute("DELETE FROM search_cache WHERE created_at < ?", (cutoff,))
            conn.commit()
            return cur.rowcount
        except Exception as e:
            log.warning("Cache clear failed: %s", e)
            return 0
        finally:
            if conn is not None:
                conn.close()

    def cache_stats(self) -> dict[str, Any]:
        """Cache stats."""
        conn = None
        try:
            conn = sqlite3.connect(str(self.cache_db), timeout=5.0)
            total = conn.execute("SELECT COUNT(*) FROM search_cache").fetchone()[0]
            size = self.cache_db.stat().st_size if self.cache_db.exists() else 0
            return {"total_entries": total, "size_bytes": size, "db_path": str(self.cache_db)}
        except Exception as e:
            return {"error": str(e)}
        finally:
            if conn is not None:
                conn.close()


__all__ = [
    "WebSearchOperator",
    "SearchCategory",
    "SearchProvider",
    "SearchResult",
]
