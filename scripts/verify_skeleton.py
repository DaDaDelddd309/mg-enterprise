"""验证 P4 - Skeleton (33 个内置模板)."""

import sys
import time
import json
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")

from mg.skeletons import (
    BaseSkeleton, SkeletonContext, SkeletonResult, SkeletonStatus, SkeletonStep,
    SkeletonRegistry, SkeletonEngine, SkeletonValidator, SkeletonRenderer,
)
from mg.skeletons.templates._register import ALL_SKELETONS, register_all


# ==========================================================
# 1. 注册
# ==========================================================
print("=" * 60)
print("1. Register 33 skeletons")
print("=" * 60)

reg = SkeletonRegistry()
reg.clear()
register_all()
print(f"Total: {len(reg)} skeletons")
print(f"Categories: {reg.categories()}")
for cat in reg.categories():
    cls_list = reg.list_by_category(cat)
    print(f"  {cat}: {len(cls_list)} - {[c.name for c in cls_list]}")


# ==========================================================
# 2. Engine 执行
# ==========================================================
print("\n" + "=" * 60)
print("2. Engine execute (mock LLM)")
print("=" * 60)

engine = SkeletonEngine(llm_provider="mock")

# 跑 travel_plan_3days
skel = reg.create("travel_plan_3days")
r = engine.execute(skel, {
    "destination": "杭州", "days": 3, "budget": "中等", "preferences": "西湖/美食/历史",
})
print("travel_plan_3days:")
print(f"  status: {r.status.value}")
print(f"  duration_ms: {r.duration_ms:.1f}")
print("  final_content preview:")
print(r.final_content[:400])

# 跑 OKR
skel = reg.create("okr")
r = engine.execute(skel, {
    "quarter": "2026Q3", "team": "MG 平台", "company_objectives": "本地优先 AI Agent 普及",
})
print("")  # newline
print("okr:")
print(f"  status: {r.status.value}")
print("  final_content preview:")
print(r.final_content[:300])


# ==========================================================
# 3. Validator
# ==========================================================
print("\n" + "=" * 60)
print("3. SkeletonValidator")
print("=" * 60)

val = SkeletonValidator()
# 验证合法输入
ok, errs = val.validate_inputs(TravelPlan3DaysSkeleton.input_schema, {
    "destination": "西湖", "days": 2, "budget": "高",
})
print(f"valid input: ok={ok}, errs={errs}")

# 验证非法
ok, errs = val.validate_inputs(TravelPlan3DaysSkeleton.input_schema, {
    "destination": "x", "days": 100,  # 超范围
})
print(f"invalid input: ok={ok}, errs={errs[:2]}")


# ==========================================================
# 4. Renderer
# ==========================================================
print("\n" + "=" * 60)
print("4. SkeletonRenderer (md/html/rich)")
print("=" * 60)

renderer = SkeletonRenderer()
content = r.final_content

md = renderer.render(content, "markdown")
print(f"  markdown len: {len(md)}")
print(f"  preview: {md[:150]}")

html = renderer.render(content, "html", title="OKR 2026Q3")
print(f"  html len: {len(html)}")

# 存文件
out_dir = Path(r"D:\MG_MGX\outputs\skeletons")
out_dir.mkdir(parents=True, exist_ok=True)
(md_path := out_dir / "okr_2026Q3.md").write_text(md, encoding="utf-8")
(html_path := out_dir / "okr_2026Q3.html").write_text(html, encoding="utf-8")
print(f"  saved: {md_path} ({md_path.stat().st_size} bytes)")
print(f"  saved: {html_path} ({html_path.stat().st_size} bytes)")

# 清理
md_path.unlink(missing_ok=True)
html_path.unlink(missing_ok=True)


# ==========================================================
# 5. 跑 5 个核心骨架 (输出用 mock 填充)
# ==========================================================
print("\n" + "=" * 60)
print("5. 5 core skeletons smoke test")
print("=" * 60)

test_cases = [
    ("travel_plan_3days", {"destination": "北京", "days": 3, "budget": "高", "preferences": "历史"}),
    ("foodie_map", {"city": "成都", "cuisines": "川菜/火锅", "meal_types": ["早餐", "午餐", "晚餐"]}),
    ("weekly_report", {"week": "2026-W25", "work_done": "完成 P4 骨架, 修复 5 个 bug", "next_week": "P5 TaskManager"}),
    ("code_review", {"language": "Python", "diff": "def foo(): pass", "focus": "性能"}),
    ("wechat_article", {"topic": "Operator-First 架构", "target_audience": "技术从业者", "style": "深度"}),
]

for name, inputs in test_cases:
    skel = reg.create(name)
    t0 = time.perf_counter()
    r = engine.execute(skel, inputs)
    duration = (time.perf_counter() - t0) * 1000
    print(f"  {name:20s} {r.status.value:10s} {duration:5.1f}ms len={len(r.final_content)}")


# ==========================================================
# 6. Skeleton 元数据
# ==========================================================
print("\n" + "=" * 60)
print("6. Skeleton metadata")
print("=" * 60)

for cls in ALL_SKELETONS[:5]:
    skel = cls()
    print(f"  {skel.name:25s} {skel.category:10s} steps={len(skel.pipeline):2d} format={skel.output_format}")


print("\n" + "=" * 60)
print(f"P4 Skeleton OK ({len(ALL_SKELETONS)} templates)")
print("=" * 60)
