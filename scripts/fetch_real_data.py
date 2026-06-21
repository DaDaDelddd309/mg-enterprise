"""W62 拉取真实数据 - 企业私有部署真实用例.

何总指示: 拉取对接真实用例, 构建全环境, 既是测试也是实例, 上手案例.

真实源 (从探测结果选能通的):
  - jsonplaceholder.typicode.com (10 users / 100 posts / 500 comments - 测试标准)
  - httpbin.org (HTTP 各种响应 - 测试 HTTP 客户端)
  - api.github.com (真实开源仓库 - 真实软件数据)
  - raw.githubusercontent.com (真实 README / 配置文件)
  - douban.com (Top 250 电影 - 真实内容)
  - bilibili.com (热门视频 - 真实内容)
  - tianqi.com (天气 - 真实数据)

输出: D:\\MG_MGX\\outputs\\real_data\\<source>\\*.json + manifest

设计: 失败不中断, 记录到 _fetch_log.json, 重试 3 次, timeout 10s.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

OUT = Path(r"D:\MG_MGX\outputs\real_data")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
LOG: list[dict[str, Any]] = []


def fetch(url: str, max_retries: int = 3, timeout: int = 15) -> bytes | None:
    """HTTP GET, 重试 3 次, 失败返 None."""
    for i in range(max_retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
                LOG.append({"url": url, "ok": True, "size": len(data), "retry": i})
                return data
        except Exception as e:
            err = f"{type(e).__name__}: {str(e)[:80]}"
            if i == max_retries - 1:
                LOG.append({"url": url, "ok": False, "err": err})
                return None
            time.sleep(0.5 * (i + 1))


def save(path: Path, data: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_bytes(data)


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


# ============================================================
# 1. jsonplaceholder - 10 users / 100 posts / 500 comments
# ============================================================
def fetch_jsonplaceholder() -> int:
    print("\n=== 1. jsonplaceholder.typicode.com ===")
    n = 0
    for sub in ["users", "posts", "comments", "albums", "photos", "todos"]:
        for page_id in (None,):
            url = f"https://jsonplaceholder.typicode.com/{sub}"
            if page_id:
                url = f"{url}/{page_id}"
            data = fetch(url)
            if data:
                try:
                    obj = json.loads(data)
                    n_items = len(obj) if isinstance(obj, list) else 1
                except Exception:
                    n_items = 0
                # 文件名: <sub>.json 或 <sub>_<id>.json
                fname = f"{sub}.json" if not page_id else f"{sub}_{page_id}.json"
                save(OUT / "jsonplaceholder" / fname, data)
                n += 1
                print(f"  OK  {url}  ({n_items} items, {len(data)} bytes)")
        # 抽样 3 个 detail (user 1-3, post 1-3, etc)
        for i in (1, 5, 10):
            url = f"https://jsonplaceholder.typicode.com/{sub}/{i}"
            data = fetch(url)
            if data:
                save(OUT / "jsonplaceholder" / f"{sub}_{i}.json", data)
                n += 1
    return n


# ============================================================
# 2. httpbin - HTTP 各种响应
# ============================================================
def fetch_httpbin() -> int:
    print("\n=== 2. httpbin.org ===")
    n = 0
    cases = [
        ("get", "https://httpbin.org/get"),
        ("uuid", "https://httpbin.org/uuid"),
        ("user-agent", "https://httpbin.org/user-agent"),
        ("headers", "https://httpbin.org/headers"),
        ("ip", "https://httpbin.org/ip"),
        ("json", "https://httpbin.org/json"),
        ("base64", "https://httpbin.org/base64/SFRUQSBPdmVyIEhUVFA="),
        ("bytes/1024", "https://httpbin.org/bytes/1024"),
        ("html", "https://httpbin.org/html"),
        ("robots.txt", "https://httpbin.org/robots.txt"),
        ("gzip", "https://httpbin.org/gzip"),
        ("brotli", "https://httpbin.org/brotli"),
        ("deflate", "https://httpbin.org/deflate"),
        ("cache", "https://httpbin.org/cache/60"),
        ("etag", "https://httpbin.org/etag/test-etag"),
        ("response-headers", "https://httpbin.org/response-headers?freeform=MGMGX"),
        ("cookies", "https://httpbin.org/cookies?session=mavis"),
        ("delay/0", "https://httpbin.org/delay/0"),
        ("redirect/2", "https://httpbin.org/redirect/2"),
    ]
    for name, url in cases:
        data = fetch(url)
        if data:
            save(OUT / "httpbin" / f"{name}.json", data)
            n += 1
            print(f"  OK  {url}")
    return n


# ============================================================
# 3. GitHub - 真实开源仓库
# ============================================================
def fetch_github() -> int:
    print("\n=== 3. api.github.com ===")
    n = 0
    # 搜索 MG 相关的真实项目
    queries = [
        ("mg", "https://api.github.com/search/repositories?q=mg+agent&sort=stars&order=desc"),
        ("agent", "https://api.github.com/search/repositories?q=agent+framework&sort=stars&order=desc"),
        ("autogpt", "https://api.github.com/search/repositories?q=autogpt&sort=stars&order=desc"),
        ("langchain", "https://api.github.com/search/repositories?q=langchain&sort=stars&order=desc"),
        ("workflow", "https://api.github.com/search/repositories?q=workflow+engine&sort=stars&order=desc"),
    ]
    for name, url in queries:
        data = fetch(url)
        if data:
            save(OUT / "github" / f"search_{name}.json", data)
            try:
                obj = json.loads(data)
                n_items = obj.get("total_count", 0)
                items = obj.get("items", [])
                # 取前 5 仓库的详情
                for repo in items[:5]:
                    full_name = repo.get("full_name")
                    if not full_name:
                        continue
                    repo_url = f"https://api.github.com/repos/{full_name}"
                    rd = fetch(repo_url)
                    if rd:
                        save(OUT / "github" / f"repo_{full_name.replace('/', '_')}.json", rd)
                        n += 1
            except Exception as e:
                print(f"  ERR parse {name}: {e}")
            n += 1
            print(f"  OK  search '{name}' ({n_items} repos)")
    # 抓几个 README (raw.githubusercontent.com)
    readme_urls = [
        ("mg_readme", "https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/README.md"),
        ("mg_readme2", "https://raw.githubusercontent.com/minimax-ai/MiniMax-M3/main/README.md"),
    ]
    for name, url in readme_urls:
        data = fetch(url)
        if data:
            try:
                txt = data.decode("utf-8")
                save(OUT / "github" / f"{name}.md", txt)
            except Exception:
                save(OUT / "github" / f"{name}.md", data)
            n += 1
            print(f"  OK  {url}")
    return n


# ============================================================
# 4. 豆瓣 Top 250 - 真实电影数据
# ============================================================
def fetch_douban() -> int:
    print("\n=== 4. douban.com (Top 250) ===")
    n = 0
    # 豆瓣 Top 250 (10 页, 每页 25)
    for page in range(0, 3):  # 抓 3 页示例
        start = page * 25
        url = f"https://movie.douban.com/top250?start={start}"
        data = fetch(url)
        if data:
            try:
                html = data.decode("utf-8", errors="replace")
                # 简单提取 (用正则)
                items = re.findall(
                    r'<li>.*?<span class="title">([^<]+)</span>.*?'
                    r'<p class="">(.*?)</p>.*?'
                    r'<span class="rating_num" property="v:average">([\d.]+)</span>',
                    html, re.DOTALL
                )
                movie_list = []
                for title, info, rating in items[:25]:
                    # 清理 info
                    info_clean = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', info)).strip()
                    movie_list.append({
                        "title": title.strip(),
                        "rating": float(rating),
                        "info": info_clean,
                    })
                save_json(OUT / "douban" / f"top250_page{page+1}.json",
                          {"page": page+1, "start": start, "count": len(movie_list), "movies": movie_list})
                n += 1
                print(f"  OK  page {page+1} ({len(movie_list)} movies)")
            except Exception as e:
                # 失败存原始 HTML
                save(OUT / "douban" / f"top250_page{page+1}_raw.html", data)
                n += 1
                print(f"  OK  page {page+1} (raw HTML, parse err: {type(e).__name__})")
    return n


# ============================================================
# 5. bilibili 热门
# ============================================================
def fetch_bilibili() -> int:
    print("\n=== 5. bilibili.com (热门) ===")
    n = 0
    urls = [
        ("ranking_all", "https://www.bilibili.com/ranking/all/0/0/3/"),  # 全站
        ("ranking_anime", "https://www.bilibili.com/ranking/all/0/1/3/"),  # 动画
        ("ranking_music", "https://www.bilibili.com/ranking/all/0/3/3/"),  # 音乐
        ("ranking_game", "https://www.bilibili.com/ranking/all/0/4/3/"),  # 游戏
    ]
    for name, url in urls:
        data = fetch(url)
        if data:
            try:
                html = data.decode("utf-8", errors="replace")
                # 提取标题
                titles = re.findall(r'title="([^"]+)"', html)[:30]
                scores = re.findall(r'<div class="score">([\d.]+)</div>', html)[:30]
                bvs = re.findall(r'/video/(BV\w+)', html)[:30]
                # 配对
                videos = []
                for i in range(min(len(titles), len(bvs))):
                    videos.append({
                        "title": titles[i].strip() if i < len(titles) else "",
                        "bv_id": bvs[i] if i < len(bvs) else "",
                        "score": float(scores[i]) if i < len(scores) else 0.0,
                    })
                save_json(OUT / "bilibili" / f"{name}.json",
                          {"url": url, "count": len(videos), "videos": videos})
                n += 1
                print(f"  OK  {name} ({len(videos)} videos)")
            except Exception as e:
                save(OUT / "bilibili" / f"{name}_raw.html", data)
                n += 1
                print(f"  OK  {name} (raw HTML)")
    return n


# ============================================================
# 6. 天气 (tianqi.com)
# ============================================================
def fetch_tianqi() -> int:
    print("\n=== 6. tianqi.com (天气) ===")
    n = 0
    cities = [
        ("hangzhou", "https://www.tianqi.com/hangzhou/"),
        ("beijing", "https://www.tianqi.com/beijing/"),
        ("shanghai", "https://www.tianqi.com/shanghai/"),
        ("shenzhen", "https://www.tianqi.com/shenzhen/"),
    ]
    for name, url in cities:
        data = fetch(url)
        if data:
            try:
                html = data.decode("utf-8", errors="replace")
                # 提取温度
                temp_match = re.search(r'<span class="temp">(-?\d+)<', html)
                weather_match = re.search(r'<span class="weather">([^<]+)</span>', html)
                humidity_match = re.search(r'湿度\s*(\d+)%', html)
                wind_match = re.search(r'<span class="wind">([^<]+)</span>', html)
                info = {
                    "city": name,
                    "url": url,
                    "temp": int(temp_match.group(1)) if temp_match else None,
                    "weather": weather_match.group(1).strip() if weather_match else None,
                    "humidity": int(humidity_match.group(1)) if humidity_match else None,
                    "wind": wind_match.group(1).strip() if wind_match else None,
                    "raw_size": len(data),
                }
                save_json(OUT / "tianqi" / f"{name}.json", info)
                n += 1
                print(f"  OK  {name}: {info['temp']}°C {info['weather']}")
            except Exception as e:
                save(OUT / "tianqi" / f"{name}_raw.html", data)
                n += 1
                print(f"  OK  {name} (raw HTML)")
    return n


# ============================================================
# Main
# ============================================================
def main() -> int:
    print("=" * 60)
    print("MG W62 拉取真实用例 - 企业私有部署")
    print("=" * 60)
    print(f"Output: {OUT}")
    t0 = time.time()
    n_total = 0
    n_total += fetch_jsonplaceholder()
    n_total += fetch_httpbin()
    n_total += fetch_github()
    n_total += fetch_douban()
    n_total += fetch_bilibili()
    n_total += fetch_tianqi()
    elapsed = int((time.time() - t0) * 1000)
    # 写 manifest
    manifest = {
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "total_files": n_total,
        "elapsed_ms": elapsed,
        "log_count": len(LOG),
        "ok_count": sum(1 for l in LOG if l.get("ok")),
        "err_count": sum(1 for l in LOG if not l.get("ok")),
        "sources": ["jsonplaceholder", "httpbin", "github", "douban", "bilibili", "tianqi"],
    }
    save_json(OUT / "manifest.json", manifest)
    save_json(OUT / "_fetch_log.json", LOG)
    print()
    print("=" * 60)
    print(f"Total: {n_total} files fetched, {manifest['ok_count']} ok, {manifest['err_count']} err")
    print(f"Elapsed: {elapsed}ms")
    print(f"Manifest: {OUT / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
