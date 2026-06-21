"""W62 拉 raw HTML 调试."""
import urllib.request
from pathlib import Path

OUT = Path(r"D:\MG_MGX\outputs\real_data")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

# Douban raw
req = urllib.request.Request("https://movie.douban.com/top250", headers={"User-Agent": UA})
with urllib.request.urlopen(req, timeout=15) as r:
    data = r.read().decode("utf-8", errors="replace")
(OUT / "douban" / "raw_page1.html").write_text(data, encoding="utf-8")
print("douban raw:", len(data), "bytes")

# Bilibili raw
for name, url in [
    ("raw_ranking_all", "https://www.bilibili.com/ranking/all/0/0/3/"),
    ("raw_ranking_music", "https://www.bilibili.com/ranking/all/0/3/3/"),
]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read().decode("utf-8", errors="replace")
    (OUT / "bilibili" / f"{name}.html").write_text(data, encoding="utf-8")
    print(f"bili {name}:", len(data), "bytes")

# Tianqi raw
for name, url in [
    ("raw_hangzhou", "https://www.tianqi.com/hangzhou/"),
    ("raw_beijing", "https://www.tianqi.com/beijing/"),
]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read().decode("utf-8", errors="replace")
    (OUT / "tianqi" / f"{name}.html").write_text(data, encoding="utf-8")
    print(f"tianqi {name}:", len(data), "bytes")
