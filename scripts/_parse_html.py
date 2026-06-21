"""W62 解析 raw HTML 提取结构化数据 (豆瓣 / 天奇 / 头条)."""
import json
import re
from pathlib import Path

OUT = Path(r"D:\MG_MGX\outputs\real_data")


def parse_douban():
    """解析豆瓣 Top 250 raw HTML."""
    print("=== 豆瓣 Top 250 ===")
    p = OUT / "douban" / "raw_page1.html"
    if not p.exists():
        print("  raw not found")
        return
    html = p.read_text(encoding="utf-8", errors="replace")
    # 改进正则 (豆瓣 2024 新版 HTML)
    # 找 <ol class="grid_view"> 里的 <li>
    items = re.findall(
        r'<li>\s*<div class="item">\s*'
        r'<div class="pic">\s*<em>(\d+)</em>.*?'
        r'<span class="title">([^<]+)</span>.*?'
        r'<span class="rating_num" property="v:average">([\d.]+)</span>.*?'
        r'<span class="inq">([^<]*)</span>',
        html, re.DOTALL
    )
    if not items:
        # 备用: 用 rating 简单匹配
        items2 = re.findall(
            r'<em>(\d+)</em>.*?title="([^"]+)"', html
        )
        print(f"  fallback: {len(items2)} items")
        movies = []
        for r, t in items2[:25]:
            movies.append({"rank": int(r), "title": t})
    else:
        print(f"  matched: {len(items)}")
        movies = []
        for rank, title, rating, inq in items[:25]:
            movies.append({
                "rank": int(rank),
                "title": title.strip(),
                "rating": float(rating),
                "quote": inq.strip() if inq else "",
            })
    if movies:
        (OUT / "douban" / "top250_parsed.json").write_text(
            json.dumps({"count": len(movies), "movies": movies},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  saved: {len(movies)} movies")


def parse_tianqi():
    """解析天气 raw HTML."""
    print("\n=== 天奇 杭州/北京 ===")
    for name in ["hangzhou", "beijing"]:
        p = OUT / "tianqi" / f"raw_{name}.html"
        if not p.exists():
            continue
        html = p.read_text(encoding="utf-8", errors="replace")
        # 多个模式
        info = {"city": name}
        # 温度
        m = re.search(r'<b>(-?\d+)</b>', html)
        if m:
            info["temp"] = int(m.group(1))
        # 天气状况
        m = re.search(r'<span><b>([^<]+)</b>', html)
        if m:
            info["weather"] = m.group(1).strip()
        # 湿度 / 风力
        m = re.search(r'湿度\s*(\d+)%', html)
        if m:
            info["humidity"] = int(m.group(1))
        m = re.search(r'<dd class="wind">([^<]+)<i>([^<]+)</i>', html)
        if m:
            info["wind"] = m.group(1).strip()
        # 简介
        m = re.search(r'<dd class="kongqi"[^>]*>\s*<h5>([^<]+)</h5>\s*<b>([^<]+)</b>\s*<span>([^<]+)</span>', html)
        if m:
            info["air_label"] = m.group(1).strip()
            info["air_pm25"] = m.group(2).strip()
            info["air_advice"] = m.group(3).strip()
        print(f"  {name}: {info}")
        (OUT / "tianqi" / f"parsed_{name}.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_toutiao():
    """头条 raw 数据."""
    print("\n=== 头条 hot ===")
    p = OUT / "toutiao" / "hot_board.json"
    if p.exists():
        obj = json.loads(p.read_text(encoding="utf-8"))
        print(f"  items: {obj.get('count')}")
        for it in obj.get("items", [])[:5]:
            t = it.get("title") or ""
            h = it.get("hot_value") or 0
            print(f"    - {t[:30]}... ({h})")


def main():
    parse_douban()
    parse_tianqi()
    parse_toutiao()


if __name__ == "__main__":
    main()
