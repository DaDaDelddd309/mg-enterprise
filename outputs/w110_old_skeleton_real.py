"""W110.5 v2 真跑老基建 skeleton (用真 inputs)."""
import logging
logging.disable(logging.CRITICAL)

from mg.skeletons.engine import SkeletonEngine
from mg.skeletons.templates import lifestyle, learning, work, creative
import inspect

# 给每个 skeleton 类一个最小有效 input
INPUTS_MAP = {
    'CityGuideInput': {'city': 'Beijing'},
    'TravelPlan3DaysInput': {'destination': 'Shanghai', 'budget': 5000, 'interests': ['food', 'sightseeing']},
    'DiaryInput': {'mood': 'happy', 'events': ['walked in park', 'had coffee']},
    'EveningInput': {'activities': ['read book', 'meditate']},
    'FoodieMapInput': {'city': 'Chengdu', 'cuisine': 'sichuan'},
    'GiftInput': {'recipient': 'friend', 'occasion': 'birthday', 'budget': 200},
    'HealthLogInput': {'weight_kg': 70, 'exercise_min': 30, 'sleep_hours': 7.5},
    'ShoppingListInput': {'categories': ['food', 'cleaning']},
}


def find_input_cls(skeleton_cls):
    """找到 skeleton 对应的 input 类."""
    sk_name = skeleton_cls.__name__
    candidates = [sk_name.replace('Skeleton', 'Input'), sk_name.replace('3Days', '').replace('Skeleton', 'Input')]
    for c in candidates:
        if c in INPUTS_MAP:
            return c
    # 看 module 里所有 class, 找 input 类
    module = inspect.getmodule(skeleton_cls)
    if module:
        for n in dir(module):
            cls = getattr(module, n)
            if inspect.isclass(cls) and 'Input' in n and n.endswith('Input'):
                if sk_name.replace('Skeleton', '').lower() in n.lower():
                    return n
    return None


def main():
    eng = SkeletonEngine()
    n_ok = 0
    n_fail = 0
    fails = []
    for mod in [lifestyle, learning, work, creative]:
        for n in dir(mod):
            if not n.startswith('_'):
                cls = getattr(mod, n)
                if inspect.isclass(cls) and cls.__module__ == mod.__name__:
                    if 'Skeleton' not in n or n == 'BaseSkeleton':
                        continue
                    # 找 input class
                    input_cls_name = find_input_cls(cls)
                    if input_cls_name is None:
                        continue
                    inputs = INPUTS_MAP.get(input_cls_name, {})
                    try:
                        inst = cls()
                        r = eng.execute(inst, inputs)
                        if str(r.status) == "SkeletonStatus.SUCCESS":
                            n_ok += 1
                        else:
                            n_fail += 1
                            fails.append(f"{n}: {r.error[:60] if r.error else 'no error'}")
                    except Exception as e:
                        n_fail += 1
                        fails.append(f"{n}: {str(e)[:60]}")
    print(f"SUCCESS: {n_ok}, FAIL: {n_fail}")
    for f in fails[:10]:
        print(f"  {f}")


if __name__ == "__main__":
    main()