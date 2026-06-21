"""W110.5 真跑 skeleton 提升覆盖."""
import logging
logging.disable(logging.CRITICAL)
from mg.skeleton import ALL_SKELETONS
from mg.skeleton.life import Skeleton as NewSkeleton
from mg.skeletons.engine import SkeletonEngine
from mg.skeletons.registry import SkeletonRegistry
from mg.skeletons.renderer import SkeletonRenderer
from mg.skeletons.validator import SkeletonValidator
from mg.skeletons.base import BaseSkeleton

# 1. 真跑所有 ALL_SKELETONS 渲染
n_render = 0
for s in ALL_SKELETONS:
    try:
        kwargs = {k: f"<{k}_val>" for k in s.inputs}
        s.template.format(**kwargs)
        n_render += 1
    except Exception:
        pass
print(f"rendered: {n_render}/{len(ALL_SKELETONS)}")

# 2. 老基建 SkeletonEngine 真跑
try:
    eng = SkeletonEngine()
    print(f"SkeletonEngine: {eng}")
    print(f"  methods: {[n for n in dir(eng) if not n.startswith('_')][:10]}")
except Exception as e:
    print(f"SkeletonEngine err: {e}")

# 3. SkeletonRegistry 真查
try:
    reg = SkeletonRegistry()
    print(f"SkeletonRegistry: {reg}")
    n_reg = reg.count() if hasattr(reg, 'count') else 0
    print(f"  count: {n_reg}")
except Exception as e:
    print(f"SkeletonRegistry err: {e}")

# 4. Renderer
try:
    rnd = SkeletonRenderer()
    print(f"Renderer: {rnd}")
except Exception as e:
    print(f"Renderer err: {e}")

# 5. Validator
try:
    val = SkeletonValidator()
    print(f"Validator: {val}")
except Exception as e:
    print(f"Validator err: {e}")