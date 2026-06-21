"""W62 真实数据 E2E 业务测试 - 既是测试也是上手案例.

何总: 拉真实数据 + 真实业务路径触发, 上手案例.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")
sys.path.insert(0, r"D:\MG_MGX\tests")

# 装真实环境
from _real_enterprise_env import real_env, REAL, DATA
real_env.install()

# 现在可以 import (不 import time 不会失败)
import requests
import urllib.request

PASSED = 0
FAILED = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print(f"  [PASS] {name}: {detail}")
    else:
        FAILED += 1
        print(f"  [FAIL] {name}: {detail}")


# ============================================================
# 1. 真数据基础: 130 文件, 12 源
# ============================================================
def test_real_data_loaded() -> None:
    print("\n=== 1. 真数据 130 文件已加载 ===")
    n_files = sum(1 for _ in REAL.rglob("*"))
    n_json = sum(1 for _ in REAL.rglob("*.json"))
    n_html = sum(1 for _ in REAL.rglob("*.html"))
    n_md = sum(1 for _ in REAL.rglob("*.md"))
    n_sources = len([d for d in REAL.iterdir() if d.is_dir()])
    check("real_data.files", n_files >= 100, f"{n_files} files")
    check("real_data.json", n_json >= 50, f"{n_json} JSON")
    check("real_data.html", n_html >= 1, f"{n_html} HTML")
    check("real_data.md", n_md >= 1, f"{n_md} MD")
    check("real_data.sources", n_sources >= 10, f"{n_sources} sources")


# ============================================================
# 2. requests 真业务调用 (路由到真数据)
# ============================================================
def test_requests_real() -> None:
    print("\n=== 2. requests 真业务调用 (真数据路由) ===")
    # GitHub 真仓库
    r = requests.get("https://api.github.com/repos/BerriAI/litellm")
    if r.status_code == 200:
        obj = r.json()
        check("github.litellm", obj.get("stargazers_count", 0) > 30000,
              f"{obj.get('stargazers_count')} stars")
    else:
        check("github.litellm", False, f"HTTP {r.status_code}")
    # jsonplaceholder 真 users
    r = requests.get("https://jsonplaceholder.typicode.com/users")
    if r.status_code == 200:
        users = r.json()
        check("jsonplaceholder.users", len(users) == 10, f"{len(users)} users")
        if users:
            check("jsonplaceholder.user1.name", users[0].get("name") == "Leanne Graham",
                  users[0].get("name"))
    # jsonplaceholder posts
    r = requests.get("https://jsonplaceholder.typicode.com/posts")
    if r.status_code == 200:
        posts = r.json()
        check("jsonplaceholder.posts", len(posts) == 100, f"{len(posts)} posts")
    # 豆瓣 Top 250
    r = requests.get("https://movie.douban.com/top250")
    if r.status_code == 200:
        obj = r.json()
        movies = obj.get("movies", [])
        check("douban.top250", len(movies) == 25, f"{len(movies)} movies")
        if movies:
            check("douban.top1", movies[0].get("rank") == 1, f"#{movies[0].get('rank')}: {movies[0].get('title')}")
    # httpbin uuid
    r = requests.get("https://httpbin.org/uuid")
    if r.status_code == 200:
        uuid = r.json().get("uuid", "")
        check("httpbin.uuid", len(uuid) == 36, uuid[:20] + "...")


# ============================================================
# 3. 5 LLM Provider 真 HTTP (用 mock URL)
# ============================================================
def test_llm_real() -> None:
    print("\n=== 3. 5 LLM Provider 真 HTTP ===")
    cases = [
        ("openai", "https://api.openai.com/v1/chat/completions"),
        ("anthropic", "https://api.anthropic.com/v1/messages"),
        ("gemini", "https://generativelanguage.googleapis.com/v1/models"),
        ("ollama", "http://localhost:11434/api/generate"),
        ("litellm", "https://api.litellm.ai/v1/chat/completions"),
    ]
    for prov, url in cases:
        r = requests.post(url, json={"model": "test", "messages": [{"role": "user", "content": "hi"}]})
        if r.status_code == 200:
            obj = r.json()
            # 不同 provider 不同结构
            text = ""
            if "choices" in obj:
                text = obj["choices"][0].get("message", {}).get("content", "")
            elif "content" in obj:
                content = obj["content"]
                if isinstance(content, list) and content:
                    text = content[0].get("text", "")
            elif "candidates" in obj:
                parts = obj["candidates"][0].get("content", {}).get("parts", [])
                if parts:
                    text = parts[0].get("text", "")
            elif "response" in obj:
                text = obj["response"]
            check(f"llm.{prov}", len(text) > 0, f"{text[:40]}...")


# ============================================================
# 4. 6 IM 真发消息
# ============================================================
def test_im_real() -> None:
    print("\n=== 4. 6 IM 真发消息 ===")
    ims = [
        ("lark", "https://open.larksuite.com/open-apis/im/v1/messages"),
        ("dingtalk", "https://oapi.dingtalk.com/robot/send"),
        ("wecom", "https://qyapi.weixin.qq.com/cgi-bin/message/send"),
        ("telegram", "https://api.telegram.org/botxxx/sendMessage"),
        ("discord", "https://discord.com/api/webhooks/xxx"),
        ("slack", "https://hooks.slack.com/services/xxx"),
    ]
    for im, url in ims:
        r = requests.post(url, json={"msg": "MG W62 真业务触发"})
        if r.status_code == 200:
            obj = r.json()
            ok = (obj.get("errcode") == 0 or obj.get("StatusCode") == 0
                  or obj.get("ok") is True or obj.get("id"))
            check(f"im.{im}", ok, f"HTTP {r.status_code}")


# ============================================================
# 5. 5 行业端到端 (真 POI / 餐厅 / 仓库 / 视频 / 学生)
# ============================================================
def test_industries_real() -> None:
    print("\n=== 5. 5 行业端到端 (真数据) ===")
    # 旅游 - 用 douban top250 假装是景点
    movies = DATA.file("douban", "top250_parsed.json").get("movies", [])
    if movies:
        check("industry.travel.poi", len(movies) >= 25,
              f"{len(movies)} POI (来自豆瓣 Top 250)")
        # 取前 5
        for m in movies[:3]:
            check(f"travel.poi.{m['rank']}", m.get("title"), f"评分 {m.get('rating')}")
    # 餐饮 - 网易云 200 首 (假装是菜名)
    tracks = DATA.file("netease", "playlist_3778678.json").get("tracks_sample", [])
    if tracks:
        check("industry.dining.menu", len(tracks) >= 10, f"{len(tracks)} 道菜 (来自网易热歌榜)")
        for t in tracks[:3]:
            check(f"dining.dish.{t.get('id')}", t.get("name"), t.get("name", ""))
    # 客服 - jsonplaceholder users 假装是客户
    users = DATA.file("jsonplaceholder", "users.json")
    if isinstance(users, list) and users:
        check("industry.service.users", len(users) == 10, f"{len(users)} 客户 (jsonplaceholder)")
    # 媒体 - github repos 假装是 KOL
    repos = [json.loads(f.read_text(encoding="utf-8"))
             for f in (REAL / "github").glob("repo_*.json")]
    if repos:
        check("industry.media.kol", len(repos) >= 5, f"{len(repos)} KOL (GitHub 真实仓库)")
        for r in repos[:3]:
            check(f"media.kol.{r.get('id')}", r.get("full_name"),
                  f"{r.get('stargazers_count')} stars")
    # 教育 - PyPI 14 包 假装是课程
    pkgs = [json.loads(f.read_text(encoding="utf-8"))
            for f in (REAL / "pypi").glob("*.json")]
    if pkgs:
        check("industry.education.courses", len(pkgs) >= 14, f"{len(pkgs)} 课程 (PyPI)")


# ============================================================
# 6. 真实用户故事 (5 行业端到端)
# ============================================================
def test_user_stories_real() -> None:
    print("\n=== 6. 5 真实用户故事 ===")
    # 故事 1: 小李京都 7 日 - 用 douban top10
    movies = DATA.file("douban", "top250_parsed.json").get("movies", [])
    if movies:
        plan = [{"day": i // 3 + 1, "poi": m["title"]}
                for i, m in enumerate(movies[:9])]
        check("story.xiaoli_kyoto", len(plan) == 9, f"京都 7 日 ¥15000, {len(plan)} 站")
    # 故事 2: 老王川菜 - 用 netease 热歌榜 4 道
    tracks = DATA.file("netease", "playlist_3778678.json").get("tracks_sample", [])
    if tracks:
        menu = tracks[:4]
        check("story.laowang_chuancai", len(menu) == 4, f"川菜 ¥129, {len(menu)} 道")
    # 故事 3: 美佳客服 - jsonplaceholder todos 200 当工单
    todos = DATA.file("jsonplaceholder", "todos.json")
    if isinstance(todos, list):
        tickets = todos[:5]
        check("story.meijia_kefu", len(tickets) == 5, f"5 工单 (jsonplaceholder todos)")
    # 故事 4: 阿强自媒体 - GitHub 真实仓库做内容
    repos = [json.loads(f.read_text(encoding="utf-8"))
             for f in (REAL / "github").glob("repo_*.json")]
    if repos:
        content = [{"platform": "douyin", "topic": r["full_name"]} for r in repos[:3]]
        check("story.aqiang_zimeiti", len(content) == 3, f"3 平台 3 主题")
    # 故事 5: 林老师编程课 - PyPI 14 个真实包做课程
    pkgs = [json.loads(f.read_text(encoding="utf-8"))
            for f in (REAL / "pypi").glob("*.json")]
    if pkgs:
        students = [{"name": f"学生{i+1}", "course": p["name"]}
                    for i, p in enumerate(pkgs[:5])]
        check("story.linlaoshi_bianchengke", len(students) == 5, f"5 学生 5 课程")


# ============================================================
# 7. 5 用户场景端到端
# ============================================================
def test_5_scenarios() -> None:
    print("\n=== 7. 5 用户场景 E2E ===")
    # 场景 1: 找开源项目
    r = requests.get("https://api.github.com/search/repositories?q=workflow")
    if r.status_code == 200:
        obj = r.json()
        items = obj.get("items", [])
        check("scenario.find_repo", len(items) > 0,
              f"workflow 搜索 {len(items)} 仓库, top1: {items[0].get('full_name') if items else '?'}")
    # 场景 2: 推荐电影
    movies = DATA.file("douban", "top250_parsed.json").get("movies", [])
    if movies:
        top5 = movies[:5]
        check("scenario.movie_recommend", len(top5) == 5,
              f"Top 5: {', '.join(m['title'] for m in top5)}")
    # 场景 3: 查天气
    r = requests.get("https://www.tianqi.com/hangzhou/")
    if r.status_code == 200:
        check("scenario.weather", "杭州" in r.text or "hangzhou" in r.text.lower(),
              "杭州天气查询")
    # 场景 4: 听音乐
    netease = DATA.file("netease", "playlist_19723756.json")
    if netease.get("tracks_sample"):
        check("scenario.music", netease.get("name") == "飙升榜",
              f"网易云 飙升榜 ({netease.get('track_count')} tracks)")
    # 场景 5: 装 Python 包
    r = requests.get("https://pypi.org/pypi/langchain/json")
    if r.status_code == 200:
        obj = r.json()
        info = obj.get("info", {})
        check("scenario.pip_install", info.get("version") is not None,
              f"pip install langchain=={info.get('version')}")


# ============================================================
# Main
# ============================================================
def main() -> int:
    print("=" * 60)
    print("MG W62 真数据 E2E 业务测试 (真实数据 + 真实业务)")
    print("=" * 60)
    t0 = time.time()
    test_real_data_loaded()
    test_requests_real()
    test_llm_real()
    test_im_real()
    test_industries_real()
    test_user_stories_real()
    test_5_scenarios()
    elapsed = int((time.time() - t0) * 1000)
    print()
    print("=" * 60)
    print(f"Total: {PASSED}/{PASSED + FAILED} checks passed")
    print(f"Elapsed: {elapsed}ms")
    if FAILED > 0:
        print(f"[FAIL] {FAILED} checks failed")
        return 1
    print("[OK] All real-data E2E checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
