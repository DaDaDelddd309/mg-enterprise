"""W62 终极解析器 - 真实数据结构化.

何总: 既要 raw html (完整可读), 也要 parsed json (结构化可消费).
"""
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
        return 0
    html = p.read_text(encoding="utf-8", errors="replace")
    # 25 个 <li>...</li> 块
    li_blocks = re.findall(r'<li>(.*?)</li>', html, re.DOTALL)
    movies = []
    for blk in li_blocks:
        # rank
        m = re.search(r'<em>(\d+)</em>', blk)
        if not m:
            continue
        rank = int(m.group(1))
        # 标题 (第一个非空 title)
        titles = re.findall(r'<span class="title">([^<]+)</span>', blk)
        title = titles[0].strip() if titles else ""
        # 评分
        m = re.search(r'rating_num[^>]*>([\d.]+)<', blk)
        rating = float(m.group(1)) if m else 0.0
        # 评价数
        m = re.search(r'<span>(\d+)人评价</span>', blk)
        votes = int(m.group(1)) if m else 0
        # 短评
        m = re.search(r'<span class="inq">([^<]+)</span>', blk)
        quote = m.group(1).strip() if m else ""
        # URL
        m = re.search(r'href="(https://movie\.douban\.com/subject/\d+/)"', blk)
        url = m.group(1) if m else ""
        # 年份/导演 (info)
        m = re.search(r'<p class="">\s*([^<]+?)\s*<br>\s*([^<]+?)\s*/\s*([^<]+?)\s*/', blk)
        director, actors, year = "", "", ""
        if m:
            director = m.group(1).strip()
            actors = m.group(2).strip()
            year = m.group(3).strip()
        movies.append({
            "rank": rank, "title": title, "rating": rating, "votes": votes,
            "quote": quote, "url": url, "director": director,
            "actors": actors, "year": year,
        })
    (OUT / "douban" / "top250_parsed.json").write_text(
        json.dumps({"source": "https://movie.douban.com/top250",
                    "page": 1, "count": len(movies), "movies": movies},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  saved: {len(movies)} movies")
    if movies:
        print(f"  Top 1: {movies[0]['title']} ({movies[0]['rating']})")
    return len(movies)


def parse_netease():
    """网易云音乐 已 parse, 验证 + 重写."""
    print("\n=== 网易云音乐 ===")
    for pid in ["3778678", "19723756"]:
        p = OUT / "netease" / f"playlist_{pid}.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            print(f"  playlist {pid}: {obj.get('name')} ({obj.get('track_count')} tracks)")


def parse_github():
    """GitHub repos - 摘要."""
    print("\n=== GitHub 真实仓库 ===")
    n = 0
    for p in (OUT / "github").glob("repo_*.json"):
        obj = json.loads(p.read_text(encoding="utf-8"))
        if n < 5:
            print(f"  {obj.get('full_name')}: {obj.get('stargazers_count')} stars, {obj.get('language')}")
            n += 1
    return n


def main():
    n_douban = parse_douban()
    parse_netease()
    parse_github()
    print()
    print("=" * 60)
    print(f"豆瓣 {n_douban} 部电影解析完成")


if __name__ == "__main__":
    main()
