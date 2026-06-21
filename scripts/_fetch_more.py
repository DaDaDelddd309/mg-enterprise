"""W62 拉更多真实数据源: 网易云音乐 / 掘金 / IT之家 / 腾讯新闻."""
import json
import urllib.request
from pathlib import Path

OUT = Path(r"D:\MG_MGX\outputs\real_data")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


def fetch(url, headers=None):
    h = {"User-Agent": UA, "Referer": "https://www.example.com/"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode("utf-8", errors="replace")


# 1. 网易云音乐 - 公开歌单 API
print("=== NetEase Music ===")
try:
    # 歌单详情 (公开歌单 ID)
    for playlist_id in ["3778678", "19723756"]:  # 飙升榜 / 热歌榜
        url = f"https://music.163.com/api/v6/playlist/detail?id={playlist_id}"
        try:
            data = fetch(url, headers={"Referer": "https://music.163.com/"})
            obj = json.loads(data)
            if obj.get("code") == 200:
                playlist = obj.get("playlist", {})
                info = {
                    "id": playlist.get("id"),
                    "name": playlist.get("name"),
                    "cover": playlist.get("coverImgUrl"),
                    "play_count": playlist.get("playCount"),
                    "track_count": playlist.get("trackCount"),
                    "creator": playlist.get("creator", {}).get("nickname"),
                    "tracks_sample": [
                        {"id": t.get("id"), "name": t.get("name"),
                         "artists": [a.get("name") for a in t.get("ar", [])]}
                        for t in playlist.get("tracks", [])[:10]
                    ],
                }
                (OUT / "netease" / f"playlist_{playlist_id}.json").write_text(
                    json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"  OK  playlist {playlist_id}: {info['name']} ({info['track_count']} tracks)")
        except Exception as e:
            print(f"  FAIL playlist {playlist_id}: {type(e).__name__}: {e}")
except Exception as e:
    print(f"FAIL netease: {type(e).__name__}: {e}")


# 2. 掘金 (juejin.cn)
print("\n=== Juejin ===")
try:
    # 公开 API (没 cookie 也能访问首页)
    url = "https://api.juejin.cn/content_api/v1/article/query_list_by_rank?category_id=1&type=hot"
    data = fetch(url, headers={"Referer": "https://juejin.cn/"})
    obj = json.loads(data)
    items = obj.get("data", [])
    if items:
        articles = []
        for it in items[:20]:
            article = it.get("article_info", {}) or it.get("content", {}).get("article_info", {})
            articles.append({
                "id": article.get("article_id"),
                "title": article.get("title"),
                "author": article.get("user", {}).get("user_name") if article.get("user") else None,
                "hot": it.get("hot_rank"),
                "view": article.get("view_count"),
                "digg": article.get("digg_count"),
                "comment": article.get("comment_count"),
                "url": f"https://juejin.cn/post/{article.get('article_id')}",
            })
        (OUT / "juejin" / "hot.json").write_text(
            json.dumps({"count": len(articles), "items": articles},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  OK  juejin hot: {len(articles)} articles")
except Exception as e:
    print(f"FAIL juejin: {type(e).__name__}: {e}")


# 3. IT之家
print("\n=== IT之家 ===")
try:
    url = "https://www.ithome.com/"
    data = fetch(url, headers={"Referer": "https://www.ithome.com/"})
    # 简单正则提取
    import re
    titles = re.findall(r'<a[^>]+href="(/l[^"]+)"[^>]*>([^<]+)</a>', data)
    news_list = []
    for url_part, title in titles[:30]:
        if "tag" not in url_part and "blog" not in url_part and len(title) > 8:
            news_list.append({
                "url": f"https://www.ithome.com{url_part}",
                "title": title.strip(),
            })
    (OUT / "ithome" / "frontpage.json").write_text(
        json.dumps({"count": len(news_list), "items": news_list},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  OK  ithome front: {len(news_list)} items")
except Exception as e:
    print(f"FAIL ithome: {type(e).__name__}: {e}")


# 4. PyPI 公开包
print("\n=== PyPI ===")
try:
    for pkg in ["openai", "anthropic", "langchain", "playwright", "pillow",
                "fastapi", "flask", "django", "pydantic", "httpx",
                "selenium", "requests", "numpy", "pandas"]:
        url = f"https://pypi.org/pypi/{pkg}/json"
        data = fetch(url)
        obj = json.loads(data)
        info = obj.get("info", {})
        pkg_info = {
            "name": info.get("name"),
            "version": info.get("version"),
            "summary": info.get("summary"),
            "home_page": info.get("home_page"),
            "license": info.get("license"),
            "python_requires": info.get("requires_python"),
        }
        (OUT / "pypi" / f"{pkg}.json").write_text(
            json.dumps(pkg_info, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  OK  pypi {pkg}: v{pkg_info['version']}")
except Exception as e:
    print(f"FAIL pypi: {type(e).__name__}: {e}")


# 5. CSDN
print("\n=== CSDN ===")
try:
    url = "https://blog.csdn.net/phoenix/web/blog/hot-article?page=0"
    data = fetch(url, headers={"Referer": "https://blog.csdn.net/"})
    obj = json.loads(data)
    items = obj.get("data", [])
    if items:
        csdn_list = []
        for it in items[:20]:
            csdn_list.append({
                "id": it.get("articleId"),
                "title": it.get("title"),
                "url": it.get("url"),
                "view": it.get("viewCount"),
                "comment": it.get("commentCount"),
                "digg": it.get("diggCount"),
            })
        (OUT / "csdn" / "hot.json").write_text(
            json.dumps({"count": len(csdn_list), "items": csdn_list},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  OK  csdn hot: {len(csdn_list)} items")
except Exception as e:
    print(f"FAIL csdn: {type(e).__name__}: {e}")
