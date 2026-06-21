"""W103 验证."""
import logging
logging.disable(logging.CRITICAL)
from mg.skeleton import ALL_SKELETONS
from mg.skeleton.tech import TECH_SKELETONS
from mg.skeleton.life import LIFE_SKELETONS
from mg.skeleton.work import WORK_SKELETONS
from mg.skeleton.study import STUDY_SKELETONS
from mg.skeleton.health import HEALTH_SKELETONS
from mg.skeleton.create import CREATE_SKELETONS
print(f"ALL_SKELETONS: {len(ALL_SKELETONS)}")
print(f"  life: {len(LIFE_SKELETONS)}")
print(f"  work: {len(WORK_SKELETONS)}")
print(f"  study: {len(STUDY_SKELETONS)}")
print(f"  health: {len(HEALTH_SKELETONS)}")
print(f"  create: {len(CREATE_SKELETONS)}")
print(f"  tech: {len(TECH_SKELETONS)}")
n_with_wf = sum(1 for s in ALL_SKELETONS if s.workflows)
print(f"真接 workflow: {n_with_wf}/{len(ALL_SKELETONS)}")
print()
# 1 个真接 workflow 例子 + 渲染模板
for s in ALL_SKELETONS:
    if s.workflows:
        print(f"骨架: {s.id} ({s.name})")
        print(f"  关联 workflow: {s.workflows}")
        rendered = s.template.format(**{k: f"<{k}>" for k in s.inputs})
        print(f"  渲染: {rendered[:100]}...")
        from mg.workflows.registry import get_registry
        reg = get_registry()
        for wf_id in s.workflows:
            ok = wf_id in reg.list_all()
            mark = "OK" if ok else "NOT"
            print(f"    workflow {wf_id}: {mark}")
        break

# 列所有真接 workflow 的 skeleton
print()
print("真接 workflow 的 skeleton:")
for s in ALL_SKELETONS:
    if s.workflows:
        print(f"  {s.category}/{s.id} -> {s.workflows}")
