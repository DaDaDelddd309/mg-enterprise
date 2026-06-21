"""W62 拉 B 站真实 API 数据.

B 站热门: https://api.bilibili.com/x/web-interface/ranking/v2
B 站分区: https://api.bilibili.com/x/web-interface/ranking/v2?type=all / anime / music / game
"""
import json
import urllib.request
from pathlib import Path

OUT = Path(r"D:\MG_MGX\outputs\real_data")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
TYPES = {
    "all": 0,      # 全站
    "anime": 1,    # 动画
    "music": 3,    # 音乐
    "game": 4,     # 游戏
    "tech": 36,    # 科技
    "digital": 188,# 数码
    "food": 211,   # 美食
    "travel": 122, # 旅行
    "movie": 23,   # 影视
    "knowledge": 39, # 知识
}

for name, tid in TYPES.items():
    url = f"https://api.bilibili.com/x/web-interface/ranking/v2?type={tid}&date=2026-06-19"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.bilibili.com/"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = r.read()
        obj = json.loads(data)
        if obj.get("code") == 0:
            lst = obj.get("data", {}).get("list", [])
            # 提取关键字段
            videos = []
            for v in lst:
                videos.append({
                    "aid": v.get("aid"),
                    "bvid": v.get("bvid"),
                    "title": v.get("title"),
                    "author": v.get("author"),
                    "mid": v.get("mid"),
                    "play": v.get("play"),
                    "like": v.get("like"),
                    "coin": v.get("coins"),
                    "favorite": v.get("favorite"),
                    "share": v.get("share"),
                    "duration": v.get("duration"),
                    "pubdate": v.get("pubdate"),
                })
            (OUT / "bilibili" / f"api_{name}.json").write_text(
                json.dumps({"type": name, "tid": tid, "count": len(videos), "videos": videos},
                           ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"OK  bili {name}: {len(videos)} videos")
        else:
            (OUT / "bilibili" / f"api_{name}_err.json").write_text(data.decode("utf-8", errors="replace"), encoding="utf-8")
            print(f"ERR bili {name}: {obj.get('message', '?')}")
    except Exception as e:
        print(f"FAIL bili {name}: {type(e).__name__}: {e}")
