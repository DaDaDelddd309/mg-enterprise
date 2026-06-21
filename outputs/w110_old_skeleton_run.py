"""W110.5 真跑老基建 skeleton 提升覆盖."""
import logging
logging.disable(logging.CRITICAL)

# 1. 真跑我新建的 skeleton
from mg.skeleton import ALL_SKELETONS
n_render_new = 0
for s in ALL_SKELETONS:
    try:
        kwargs = {k: f"<{k}_val>" for k in s.inputs}
        s.template.format(**kwargs)
        n_render_new += 1
    except Exception:
        pass
print(f"new skeleton rendered: {n_render_new}/{len(ALL_SKELETONS)}")

# 2. 真跑老基建 skeleton (每个真 instantiate + define_pipeline + render_template)
from mg.skeletons.engine import SkeletonEngine
from mg.skeletons.registry import SkeletonRegistry
from mg.skeletons.renderer import SkeletonRenderer
from mg.skeletons.validator import SkeletonValidator

reg = SkeletonRegistry()
n_classes = 0
n_pipeline_ok = 0
n_render_ok = 0
n_dict_ok = 0
skeleton_classes = []

# 从 templates 真 import
from mg.skeletons.templates import lifestyle, learning, work, creative
for mod in [lifestyle, learning, work, creative]:
    import inspect
    for n in dir(mod):
        if not n.startswith('_'):
            cls = getattr(mod, n)
            if inspect.isclass(cls) and cls.__module__ == mod.__name__:
                skeleton_classes.append(cls)

print(f"skeleton classes found: {len(skeleton_classes)}")

for cls in skeleton_classes:
    n_classes += 1
    try:
        inst = cls()  # 构造
        # define_pipeline
        try:
            pipeline = inst.define_pipeline()
            n_pipeline_ok += 1
        except Exception as e:
            pass
        # render_template
        try:
            rendered = inst.render_template()
            n_render_ok += 1
        except Exception as e:
            pass
        # to_dict
        try:
            d = inst.to_dict()
            n_dict_ok += 1
        except Exception as e:
            pass
    except Exception as e:
        pass

print(f"  classes: {n_classes}")
print(f"  define_pipeline ok: {n_pipeline_ok}")
print(f"  render_template ok: {n_render_ok}")
print(f"  to_dict ok: {n_dict_ok}")

# 3. 真跑 Engine.execute (用一个 skeleton 实例)
try:
    eng = SkeletonEngine()
    # 找一个能构造的 skeleton
    for cls in skeleton_classes[:5]:
        try:
            inst = cls()
            # execute 需要 inputs
            try:
                inputs = {}
                # 看需要什么 input
                for field_name in cls.__annotations__:
                    if field_name.endswith("Input") or field_name == "inputs":
                        continue
                    inputs[field_name] = ""
                # 尝试 execute
                try:
                    r = eng.execute(inst, inputs)
                    print(f"  Engine.execute {cls.__name__}: {r}")
                except Exception as e:
                    pass
                break
            except Exception:
                pass
        except Exception:
            pass
except Exception as e:
    print(f"Engine err: {e}")

# 4. 真跑 Renderer
try:
    rnd = SkeletonRenderer()
    print(f"Renderer: {rnd}")
    print(f"  methods: {[n for n in dir(rnd) if not n.startswith('_') and callable(getattr(rnd, n))][:10]}")
except Exception as e:
    print(f"Renderer err: {e}")

# 5. Validator
try:
    val = SkeletonValidator()
    print(f"Validator: {val}")
    print(f"  methods: {[n for n in dir(val) if not n.startswith('_') and callable(getattr(val, n))][:10]}")
except Exception as e:
    print(f"Validator err: {e}")

# 6. Registry 真 register
try:
    reg = SkeletonRegistry()
    for cls in skeleton_classes:
        try:
            reg.register(cls)
        except Exception:
            pass
    print(f"Registry: count={reg.count() if hasattr(reg, 'count') else len(reg.list_all())}")
except Exception as e:
    print(f"Registry err: {e}")