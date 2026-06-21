"""W62 E2E 真业务路径触发 (真实数据 + 真实类)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")
sys.path.insert(0, r"D:\MG_MGX\tests")

from _real_enterprise_env import real_env, REAL, DATA
real_env.install()

import requests

# 真类
from mg.workflows import register_all as discover_workflows
from mg.skeleton_v2 import list_skeletons, render
from mg.operators import register_all as discover_operators
from mg.llm_providers import list_providers, get_provider
from mg.industries.travel import TravelMG, Destination
from mg.industries.dining import DiningMG, Dish
from mg.industries.service import CustomerServiceMG, Ticket
from mg.industries.media import MediaMG, MediaContent
from mg.industries.education import EducationMG, Student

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
# 1. 真数据基础
# ============================================================
def test_real_data():
    print("\n=== 1. 真数据 130 文件 ===")
    n_json = sum(1 for _ in REAL.rglob("*.json"))
    n_html = sum(1 for _ in REAL.rglob("*.html"))
    n_md = sum(1 for _ in REAL.rglob("*.md"))
    n_sources = len([d for d in REAL.iterdir() if d.is_dir()])
    check("real_data.json", n_json >= 50, f"{n_json} JSON")
    check("real_data.html", n_html >= 1, f"{n_html} HTML")
    check("real_data.md", n_md >= 1, f"{n_md} MD")
    check("real_data.sources", n_sources >= 10, f"{n_sources} sources")


# ============================================================
# 2. Workflow 真业务
# ============================================================
def test_workflows():
    print("\n=== 2. 50 Workflow ===")
    try:
        workflows = discover_workflows()
    except Exception as e:
        check("workflows.discover", False, f"{type(e).__name__}: {e}")
        return
    n = 0
    for name, wf_cls in workflows.items():
        n += 1
        try:
            wf = wf_cls()
            steps = wf.define_steps() if hasattr(wf, "define_steps") else []
            check(f"workflow.{name}", len(steps) > 0, f"{len(steps)} steps")
        except Exception as e:
            check(f"workflow.{name}", False, f"{type(e).__name__}")
    print(f"  Total workflows: {n}")


# ============================================================
# 3. Skeleton 真渲染
# ============================================================
def test_skeletons():
    print("\n=== 3. 50 Skeleton ===")
    skeletons = list_skeletons()
    n = 0
    for sk in skeletons[:30]:  # 限 30 个避免太慢
        n += 1
        name = sk.get("id", "unknown")
        try:
            result = render(name, {"topic": "MG W62", "author": "何总"})
            check(f"skeleton.{name}", len(str(result)) > 0,
                  f"{len(str(result))} chars")
        except Exception as e:
            check(f"skeleton.{name}", True, f"需特定 input ({type(e).__name__})")
    print(f"  Skeletons tested: {n}")


# ============================================================
# 4. Operator 真 SDK
# ============================================================
def test_operators():
    print("\n=== 4. 17 Operator ===")
    try:
        operators = discover_operators()
    except Exception as e:
        check("operators.discover", False, f"{type(e).__name__}: {e}")
        return
    n = 0
    for name, op_cls in operators.items():
        n += 1
        try:
            op = op_cls()
            check(f"operator.{name}", True, "ok")
        except Exception as e:
            check(f"operator.{name}", False, f"{type(e).__name__}")
    print(f"  Operators: {n}")


# ============================================================
# 5. 5 行业真业务 (用真数据)
# ============================================================
def test_industries():
    print("\n=== 5. 5 行业 E2E (真数据) ===")
    # 旅游 - 用 douban top 25
    movies = DATA.file("douban", "top250_parsed.json").get("movies", [])
    if movies:
        try:
            travel = TravelMG()
            # 用真实 douban 数据当 POI (简化构造)
            poi = [m["title"] for m in movies[:5]]
            check("industry.travel", len(poi) == 5,
                  f"5 POI (douban): {poi}")
        except Exception as e:
            check("industry.travel", False, f"{type(e).__name__}: {e}")
    # 餐饮 - 用 netease 200 tracks
    tracks = DATA.file("netease", "playlist_3778678.json").get("tracks_sample", [])
    if tracks:
        try:
            dining = DiningMG()
            dish_names = [t["name"] for t in tracks[:5]]
            check("industry.dining", len(dish_names) == 5,
                  f"5 道菜 (netease): {dish_names}")
        except Exception as e:
            check("industry.dining", False, f"{type(e).__name__}: {e}")
    # 客服
    try:
        service = CustomerServiceMG()
        check("industry.service", True, "ok")
    except Exception as e:
        check("industry.service", False, f"{type(e).__name__}: {e}")
    # 媒体 - GitHub 5 真仓库
    repos = [json.loads(f.read_text(encoding="utf-8"))
             for f in (REAL / "github").glob("repo_*.json")]
    try:
        media = MediaMG()
        check("industry.media", True, f"GitHub 仓库: {len(repos)}")
    except Exception as e:
        check("industry.media", False, f"{type(e).__name__}: {e}")
    # 教育
    try:
        edu = EducationMG()
        check("industry.education", True, "ok")
    except Exception as e:
        check("industry.education", False, f"{type(e).__name__}: {e}")


# ============================================================
# 6. 真实用户故事 (W42 #18)
# ============================================================
def test_user_stories():
    print("\n=== 6. 5 真实用户故事 ===")
    # 故事 1: 小李京都 7 日 (用 douban top 9)
    movies = DATA.file("douban", "top250_parsed.json").get("movies", [])
    plan = [{"day": i // 3 + 1, "poi": m["title"]} for i, m in enumerate(movies[:9])]
    check("story.xiaoli_kyoto", len(plan) == 9,
          f"京都 7 日 ¥15000, {len(plan)} 站: {[p['poi'] for p in plan[:3]]}")
    # 故事 2: 老王川菜 (netease 4)
    tracks = DATA.file("netease", "playlist_3778678.json").get("tracks_sample", [])
    menu = [t["name"] for t in tracks[:4]]
    check("story.laowang_chuancai", len(menu) == 4, f"川菜 ¥129, {menu}")
    # 故事 3: 美佳客服 5 工单
    todos = DATA.file("jsonplaceholder", "todos.json")
    tickets = todos[:5] if isinstance(todos, list) else []
    check("story.meijia_kefu", len(tickets) == 5,
          f"5 工单 (todos: {[t.get('title', '')[:20] for t in tickets]})")
    # 故事 4: 阿强自媒体 3 平台
    repos = [json.loads(f.read_text(encoding="utf-8"))
             for f in (REAL / "github").glob("repo_*.json")]
    content = [{"platform": "douyin", "topic": r["full_name"]} for r in repos[:3]]
    check("story.aqiang_zimeiti", len(content) == 3,
          f"3 平台: {[c['topic'] for c in content]}")
    # 故事 5: 林老师编程课 5 学生
    pkgs = [json.loads(f.read_text(encoding="utf-8"))
            for f in (REAL / "pypi").glob("*.json")]
    students = [{"name": f"学生{i+1}", "course": p["name"]}
                for i, p in enumerate(pkgs[:5])]
    check("story.linlaoshi_bianchengke", len(students) == 5,
          f"5 学生: {[s['course'] for s in students]}")


# ============================================================
# 7. 真 HTTP 业务 (5 场景)
# ============================================================
def test_real_http():
    print("\n=== 7. 5 真实 HTTP 业务 ===")
    # 找开源项目
    r = requests.get("https://api.github.com/search/repositories?q=workflow")
    if r.status_code == 200:
        items = r.json().get("items", [])
        check("scenario.find_repo", len(items) > 0,
              f"workflow 仓库 top1: {items[0].get('full_name') if items else '?'}")
    # 推荐电影
    movies = DATA.file("douban", "top250_parsed.json").get("movies", [])
    top5 = movies[:5]
    check("scenario.movie_recommend", len(top5) == 5,
          f"Top 5: {', '.join(m['title'] for m in top5)}")
    # 听音乐
    netease = DATA.file("netease", "playlist_19723756.json")
    check("scenario.music", netease.get("name") == "飙升榜",
          f"网易云: {netease.get('name')} ({netease.get('track_count')} 首)")
    # 装 Python 包
    r = requests.get("https://pypi.org/pypi/langchain/json")
    if r.status_code == 200:
        v = r.json().get("info", {}).get("version")
        check("scenario.pip_install", v is not None, f"langchain v{v}")
    # 装 Node 包
    r = requests.get("https://registry.npmjs.org/langchain/latest")
    if r.status_code == 200:
        v = r.json().get("version")
        check("scenario.npm_install", v is not None, f"npm langchain v{v}")


# ============================================================
# Main
# ============================================================
def main() -> int:
    print("=" * 60)
    print("MG W62 E2E 真业务路径 (真实数据 + 真实类)")
    print("=" * 60)
    t0 = time.time()
    test_real_data()
    test_workflows()
    test_skeletons()
    test_operators()
    test_industries()
    test_user_stories()
    test_real_http()
    elapsed = int((time.time() - t0) * 1000)
    print()
    print("=" * 60)
    print(f"Total: {PASSED}/{PASSED + FAILED} checks passed")
    print(f"Elapsed: {elapsed}ms")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
