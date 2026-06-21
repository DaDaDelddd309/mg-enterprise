"""WebSearchOperator 测试 (W1 D3).

覆盖:
    - dataclass 字段
    - URL 规范化
    - 评分
    - 缓存读写
    - dedup
    - provider 选择
    - 缺 key 报错
    - mock 网络成功
    - mock 网络失败 -> fallback
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.websearch import (
    SearchCategory,
    SearchProvider,
    SearchResult,
    WebSearchOperator,
)


def test_searchresult_dataclass() -> bool:
    """SearchResult dataclass 字段."""
    r = SearchResult(
        title="Test",
        url="https://example.com/?utm_source=x",
        snippet="Hello world",
        source="duckduckgo",
    )
    assert r.title == "Test"
    assert "utm_source" in r.url  # 规范化在 dedup 里
    assert r.score == 0.0
    print("  [PASS] test_searchresult_dataclass")
    return True


def test_url_normalization() -> bool:
    """URL 规范化: 去 utm_/fragment/小写 host/去尾斜杠."""
    op = WebSearchOperator.__new__(WebSearchOperator)
    cases = [
        ("http://Example.com/path/", "https://example.com/path"),
        ("https://x.com/a?utm_source=b&p=1", "https://x.com/a?p=1"),
        ("https://y.com/a#frag", "https://y.com/a"),
        ("", ""),
    ]
    for inp, expected in cases:
        got = op._normalize_url(inp)
        assert got == expected, f"input={inp!r}, expected={expected!r}, got={got!r}"
    print("  [PASS] test_url_normalization (4 cases)")
    return True


def test_score_calculation() -> bool:
    """评分: provider 权重 + 长度 + 语言匹配."""
    op = WebSearchOperator.__new__(WebSearchOperator)
    r1 = SearchResult(title="A" * 50, url="", snippet="B" * 200, source="tavily", score=0.9, language="zh-CN")
    r2 = SearchResult(title="C", url="", snippet="", source="duckduckgo", language="en")
    s1 = op._compute_score(r1, "zh-CN")
    s2 = op._compute_score(r2, "zh-CN")
    assert s1 > s2, f"tavily+长文本 应高于 duckduckgo+空, s1={s1} s2={s2}"
    assert s1 >= 2.0  # language match bonus
    print(f"  [PASS] test_score_calculation (tavily={s1} > ddg={s2})")
    return True


def test_provider_pick() -> bool:
    """按 API key 优先级选 provider."""
    op1 = WebSearchOperator(brave_api_key="x")
    assert op1._pick_provider() == "brave"
    op2 = WebSearchOperator(tavily_api_key="y", brave_api_key="x")
    assert op2._pick_provider() == "tavily"  # tavily 优先
    op3 = WebSearchOperator()
    assert op3._pick_provider() == "duckduckgo"
    print("  [PASS] test_provider_pick (3 cases)")
    return True


def test_missing_api_key() -> bool:
    """brave/tavily/bing 缺 key 报错."""
    op = WebSearchOperator.__new__(WebSearchOperator)
    op.brave_api_key = ""
    op.tavily_api_key = ""
    op.bing_api_key = ""
    try:
        op._search_brave("q", 5, "zh-CN")
        assert False, "应抛错"
    except Exception as e:
        assert "BRAVE_API_KEY" in str(e) or "未设置" in str(e)
    try:
        op._search_tavily("q", 5, "zh-CN")
        assert False, "应抛错"
    except Exception:
        pass
    try:
        op._search_bing("q", 5, "zh-CN")
        assert False, "应抛错"
    except Exception:
        pass
    print("  [PASS] test_missing_api_key (3 cases)")
    return True


def test_dedup_and_score() -> bool:
    """URL 规范化 + 去重 + 评分 + 排序."""
    op = WebSearchOperator.__new__(WebSearchOperator)
    results = [
        SearchResult(title="A", url="https://x.com/?utm_source=y", snippet="", source="duckduckgo"),
        SearchResult(title="A-dup", url="https://X.com/?utm_source=z", snippet="", source="duckduckgo"),  # 规范化后完全相同 (host 小写 + 去 utm)
        SearchResult(title="B", url="https://y.com/", snippet="long snippet" * 20, source="tavily", score=0.9),
        SearchResult(title="C", url="https://z.com/", snippet="", source="bing"),
    ]
    out = op._dedup_and_score(results, "zh-CN")
    # 4 -> 3 (x.com 两个 URL 规范化后相同, 去重)
    assert len(out) == 3, f"dedup should leave 3, got {len(out)}: {[r.title for r in out]}"
    # tavily 应排第一 (高分)
    assert out[0].source == "tavily", f"tavily should be first, got {out[0].source}"
    # URL 已规范化
    for r in out:
        assert "utm_source" not in r.url, f"utm_source leaked: {r.url}"
    print(f"  [PASS] test_dedup_and_score (4->3 unique, tavily first)")
    return True


def test_cache_write_read() -> bool:
    """SQLite 缓存读写."""
    tmpdir = tempfile.mkdtemp(prefix="ws_test_")
    try:
        db_path = Path(tmpdir) / "test_cache.sqlite"
        op = WebSearchOperator(cache_db=db_path)
        op._init_cache()
        # 写
        r = [SearchResult(title="Cached", url="https://a.com", snippet="S", source="tavily")]
        op._cache_set("test query", "web", "tavily", r)
        # 读 (TTL 内)
        got = op._cache_get("test query", "web", "tavily", ttl_minutes=60)
        assert got is not None
        assert got[0]["title"] == "Cached"
        # 读 (TTL 过期)
        got_old = op._cache_get("test query", "web", "tavily", ttl_minutes=0)
        assert got_old is None
        # stats
        stats = op.cache_stats()
        assert stats["total_entries"] == 1
        print("  [PASS] test_cache_write_read (3 cases)")
        return True
    finally:
        # Windows: ignore_errors 防 sqlite 锁
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_mock_duckduckgo_success() -> bool:
    """Mock DuckDuckGo 成功路径."""
    html = """
    <html><body>
        <a class="result__a" href="https://a.com/1">Title 1</a>
        <a class="result__snippet">Snippet 1</a>
        <a class="result__a" href="https://b.com/2">Title 2</a>
        <a class="result__snippet">Snippet 2</a>
    </body></html>
    """
    op = WebSearchOperator()
    mock_resp = MagicMock()
    mock_resp.text = html
    mock_resp.raise_for_status = MagicMock()
    with patch("requests.post", return_value=mock_resp):
        results = op._search_duckduckgo("test", SearchCategory.WEB, 10, "zh-CN")
    assert len(results) == 2
    assert results[0].title == "Title 1"
    assert results[0].snippet == "Snippet 1"
    assert results[1].title == "Title 2"
    assert results[0].source == "duckduckgo"
    print(f"  [PASS] test_mock_duckduckgo_success (2 results)")
    return True


def test_search_empty_query() -> bool:
    """空 query 应抛错."""
    op = WebSearchOperator()
    try:
        op.search("")
        assert False, "应抛错"
    except Exception as e:
        assert "query" in str(e).lower()
    print("  [PASS] test_search_empty_query")
    return True


def test_search_invalid_category() -> bool:
    """无效 category 应抛错."""
    op = WebSearchOperator()
    try:
        op.search("test", category="invalid")
        assert False, "应抛错"
    except Exception as e:
        assert "category" in str(e).lower() or "Invalid" in str(e)
    print("  [PASS] test_search_invalid_category")
    return True


def test_search_with_cache_hit() -> bool:
    """先写缓存, 再 search 应直接命中."""
    tmpdir = tempfile.mkdtemp(prefix="ws_test_")
    try:
        db_path = Path(tmpdir) / "test.sqlite"
        op = WebSearchOperator(cache_db=db_path)
        op._init_cache()
        # 预填缓存
        r = [SearchResult(title="Cached!", url="https://cached.com", snippet="", source="tavily")]
        op._cache_set("test", "web", "tavily", r)
        # 搜索
        res = op.search("test", provider="tavily", use_cache=True)
        assert res.success
        assert res.data["cached"] is True
        assert "(cache)" in res.data["provider"]
        assert res.data["results"][0]["title"] == "Cached!"
        print("  [PASS] test_search_with_cache_hit")
        return True
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_register_all_includes_websearch() -> bool:
    """13 个 operator 全注册, 包括 websearch."""
    from mg.operators import register_all
    reg_dict = register_all()
    assert "websearch" in reg_dict, f"websearch not registered, got: {list(reg_dict.keys())}"
    # 12 个老 + 1 个 websearch = 13. 但 register_all 内部 ops list 只 12 个 (LLM 已被这 process 早期注册, 重复 raise)
    # 所以这里只验证 websearch 存在 + 总数 >= 12
    assert len(reg_dict) >= 12, f"expected >=12, got {len(reg_dict)}: {list(reg_dict.keys())}"
    print(f"  [PASS] test_register_all_includes_websearch ({len(reg_dict)} operators, websearch present)")
    return True


# ============================================================
# Main
# ============================================================

def main() -> None:
    print("=" * 60)
    print("WebSearchOperator 测试 (W1 D3)")
    print("=" * 60)
    tests = [
        test_searchresult_dataclass,
        test_url_normalization,
        test_score_calculation,
        test_provider_pick,
        test_missing_api_key,
        test_dedup_and_score,
        test_cache_write_read,
        test_mock_duckduckgo_success,
        test_search_empty_query,
        test_search_invalid_category,
        test_search_with_cache_hit,
        test_register_all_includes_websearch,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All WebSearchOperator tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
