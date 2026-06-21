"""W62 拉微博 / 头条 / 知乎 真实数据.

微博热搜: https://weibo.com/ajax/side/hotSearch (公开 API)
头条: https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc
知乎: https://www.zhihu.com/api/v3/feed/topstory/hot-lists/total?limit=20 (可能反爬)
"""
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


# 1. 微博热搜
try:
    data = fetch("https://weibo.com/ajax/side/hotSearch")
    obj = json.loads(data)
    if obj.get("ok") == 1:
        realtime = obj.get("data", {}).get("realtime", [])
        hot_list = []
        for item in realtime[:30]:
            hot_list.append({
                "word": item.get("word"),
                "note": item.get("note"),
                "label": item.get("label_name"),
                "num": item.get("num"),
                "rank": item.get("rank"),
                "word_scheme": item.get("word_scheme"),
            })
        (OUT / "weibo" / "hot_search.json").write_text(
            json.dumps({"count": len(hot_list), "items": hot_list},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"OK  weibo hot: {len(hot_list)} items")
except Exception as e:
    print(f"FAIL weibo: {type(e).__name__}: {e}")


# 2. 头条
try:
    data = fetch("https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc")
    obj = json.loads(data)
    if obj.get("status_code", 0) == 0 or "data" in obj:
        items = obj.get("data", [])
        hot_list = []
        for item in items[:30]:
            hot_list.append({
                "title": item.get("title"),
                "url": item.get("url"),
                "hot_value": item.get("hot_value"),
                "abstract": item.get("abstract"),
            })
        (OUT / "toutiao" / "hot_board.json").write_text(
            json.dumps({"count": len(hot_list), "items": hot_list},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"OK  toutiao hot: {len(hot_list)} items")
    else:
        (OUT / "toutiao" / "hot_board_raw.json").write_text(data, encoding="utf-8")
        print(f"??  toutiao status={obj.get('status_code')}")
except Exception as e:
    print(f"FAIL toutiao: {type(e).__name__}: {e}")


# 3. 知乎 (可能反爬)
try:
    data = fetch("https://www.zhihu.com/api/v3/feed/topstory/hot-lists/total?limit=20")
    obj = json.loads(data)
    items = obj.get("data", [])
    if items:
        hot_list = []
        for item in items:
            target = item.get("target", {})
            hot_list.append({
                "id": target.get("id"),
                "title": target.get("title", "").strip(),
                "url": f"https://www.zhihu.com/question/{target.get('id')}",
                "hot": item.get("detail_text", ""),
                "answer_count": target.get("answer_count"),
            })
        (OUT / "zhihu" / "hot.json").write_text(
            json.dumps({"count": len(hot_list), "items": hot_list},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"OK  zhihu hot: {len(hot_list)} items")
    else:
        (OUT / "zhihu" / "hot_raw.json").write_text(data, encoding="utf-8")
        print(f"??  zhihu empty (anti-bot)")
except Exception as e:
    print(f"FAIL zhihu: {type(e).__name__}: {e}")


# 4. npm (registry.npmjs.org - 公开)
try:
    for pkg in ["react", "vue", "next", "langchain", "openai", "@anthropic-ai/sdk"]:
        url = f"https://registry.npmjs.org/{pkg}/latest"
        data = fetch(url)
        obj = json.loads(data)
        info = {
            "name": obj.get("name"),
            "version": obj.get("version"),
            "description": obj.get("description"),
            "homepage": obj.get("homepage"),
            "license": obj.get("license"),
            "deps_count": len(obj.get("dependencies", {})),
        }
        (OUT / "npm" / f"{pkg.replace('/', '_')}.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"OK  npm {pkg}: v{info['version']}")
except Exception as e:
    print(f"FAIL npm: {type(e).__name__}: {e}")
