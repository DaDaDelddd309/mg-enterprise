"""W25 Skeleton v2 测试."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_skeleton_count() -> bool:
    """50 个内置 skeleton."""
    from mg.skeleton_v2 import SKELETONS
    assert len(SKELETONS) == 50
    print(f"  [PASS] test_skeleton_count (50 skeletons)")
    return True


def test_skeleton_category_enum() -> bool:
    """SkeletonCategory 6 态."""
    from mg.skeleton_v2 import SkeletonCategory
    assert SkeletonCategory.LIFE.value == "life"
    assert SkeletonCategory.WORK.value == "work"
    assert SkeletonCategory.STUDY.value == "study"
    assert SkeletonCategory.HEALTH.value == "health"
    assert SkeletonCategory.CREATE.value == "create"
    assert SkeletonCategory.TECH.value == "tech"
    print("  [PASS] test_skeleton_category_enum")
    return True


def test_skeleton_by_category() -> bool:
    """按 category 取."""
    from mg.skeleton_v2 import SKELETONS, by_category, SkeletonCategory
    life = by_category(SkeletonCategory.LIFE)
    assert len(life) == 10
    work = by_category(SkeletonCategory.WORK)
    assert len(work) == 10
    tech = by_category(SkeletonCategory.TECH)
    assert len(tech) == 6
    print("  [PASS] test_skeleton_by_category")
    return True


def test_get_skeleton() -> bool:
    """get_skeleton."""
    from mg.skeleton_v2 import get_skeleton
    s = get_skeleton("travel_plan")
    assert s is not None
    assert s["name"] == "旅游规划"
    assert "destination" in s["inputs"]
    assert get_skeleton("nope") is None
    print("  [PASS] test_get_skeleton")
    return True


def test_skeleton_dataclass() -> bool:
    """Persona dataclass."""
    from mg.skeleton_v2 import Persona
    p = Persona("test", "warm", "free", "P", "S")
    out = p.render("body")
    assert "P" in out
    assert "body" in out
    assert "S" in out
    print("  [PASS] test_skeleton_dataclass")
    return True


def test_personas_count() -> bool:
    """10 个 persona."""
    from mg.skeleton_v2 import PERSONAS
    assert len(PERSONAS) == 10
    expected = ["warm", "professional", "crisp", "techie", "foodie",
                "tourist", "artist", "scientist", "mentor", "comedian"]
    for k in expected:
        assert k in PERSONAS
    print("  [PASS] test_personas_count")
    return True


def test_persona_render() -> bool:
    """Persona render 包裹."""
    from mg.skeleton_v2 import PERSONAS
    p = PERSONAS["warm"]
    out = p.render("hello")
    assert "嗨" in out
    assert "hello" in out
    print("  [PASS] test_persona_render")
    return True


def test_validate_inputs_ok() -> bool:
    """validate_inputs 无缺失."""
    from mg.skeleton_v2 import get_skeleton, validate_inputs
    s = get_skeleton("travel_plan")
    missing = validate_inputs(s, {
        "destination": "东京", "days": 5, "budget": "1万", "preference": "美食"
    })
    assert missing == []
    print("  [PASS] test_validate_inputs_ok")
    return True


def test_validate_inputs_missing() -> bool:
    """validate_inputs 有缺失."""
    from mg.skeleton_v2 import get_skeleton, validate_inputs
    s = get_skeleton("travel_plan")
    missing = validate_inputs(s, {"destination": "东京"})
    assert "days" in missing
    assert "budget" in missing
    print("  [PASS] test_validate_inputs_missing")
    return True


def test_validate_inputs_empty() -> bool:
    """validate_inputs 全空."""
    from mg.skeleton_v2 import get_skeleton, validate_inputs
    s = get_skeleton("travel_plan")
    missing = validate_inputs(s, {})
    assert len(missing) == 4
    print("  [PASS] test_validate_inputs_empty")
    return True


def test_render_basic() -> bool:
    """render 基础."""
    from mg.skeleton_v2 import render
    out = render("travel_plan", {
        "destination": "东京", "days": 5, "budget": "1万", "preference": "美食"
    }, persona="warm")
    assert "东京" in out
    assert "美食" in out
    assert "嗨" in out
    print("  [PASS] test_render_basic")
    return True


def test_render_unknown_skeleton() -> bool:
    """render 未知 skeleton."""
    from mg.skeleton_v2 import render
    out = render("nope", {}, persona="warm")
    assert "not found" in out
    print("  [PASS] test_render_unknown_skeleton")
    return True


def test_render_missing_inputs() -> bool:
    """render 缺输入."""
    from mg.skeleton_v2 import render
    out = render("travel_plan", {"destination": "x"}, persona="warm")
    assert "Missing" in out
    print("  [PASS] test_render_missing_inputs")
    return True


def test_render_unknown_persona() -> bool:
    """render 未知 persona 走默认."""
    from mg.skeleton_v2 import render
    out = render("travel_plan", {
        "destination": "x", "days": 1, "budget": "0", "preference": "y"
    }, persona="unknown_persona")
    # 不包裹
    assert "x" in out
    assert "嗨" not in out
    print("  [PASS] test_render_unknown_persona")
    return True


def test_list_skeletons() -> bool:
    """list_skeletons 简略."""
    from mg.skeleton_v2 import list_skeletons
    ls = list_skeletons()
    assert len(ls) == 50
    for s in ls:
        assert "id" in s
        assert "name" in s
        assert "category" in s
    print("  [PASS] test_list_skeletons")
    return True


def test_list_personas() -> bool:
    """list_personas."""
    from mg.skeleton_v2 import list_personas
    ps = list_personas()
    assert len(ps) == 10
    assert "warm" in ps
    print("  [PASS] test_list_personas")
    return True


def test_render_each_category_one() -> bool:
    """每个 category 至少跑 1 个."""
    from mg.skeleton_v2 import SKELETONS, render
    cat_first: dict[str, dict] = {}
    for s in SKELETONS:
        if s["category"] not in cat_first:
            cat_first[s["category"]] = s
    for cat, s in cat_first.items():
        inputs = {k: f"v_{k}" for k in s["inputs"]}
        out = render(s["id"], inputs, persona="warm")
        # 不应包含 Missing/not found
        assert "Missing" not in out
        assert "not found" not in out
    print("  [PASS] test_render_each_category_one")
    return True


def test_unique_skeleton_ids() -> bool:
    """skeleton id 唯一."""
    from mg.skeleton_v2 import SKELETONS
    ids = [s["id"] for s in SKELETONS]
    assert len(ids) == len(set(ids))
    print("  [PASS] test_unique_skeleton_ids")
    return True


def test_render_with_all_personas() -> bool:
    """10 种 persona 都试一下."""
    from mg.skeleton_v2 import render, list_personas
    for p in list_personas():
        out = render("blog_post", {
            "topic": "AI", "audience": "dev", "length": "1000字"
        }, persona=p)
        assert "AI" in out
    print("  [PASS] test_render_with_all_personas")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W25 Skeleton v2 Tests")
    print("=" * 60)
    tests = [
        test_skeleton_count,
        test_skeleton_category_enum,
        test_skeleton_by_category,
        test_get_skeleton,
        test_skeleton_dataclass,
        test_personas_count,
        test_persona_render,
        test_validate_inputs_ok,
        test_validate_inputs_missing,
        test_validate_inputs_empty,
        test_render_basic,
        test_render_unknown_skeleton,
        test_render_missing_inputs,
        test_render_unknown_persona,
        test_list_skeletons,
        test_list_personas,
        test_render_each_category_one,
        test_unique_skeleton_ids,
        test_render_with_all_personas,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
            else:
                failed += 1
                print(f"  [FAIL] {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"  [ERROR] {t.__name__}: {e}")
    print()
    if failed == 0:
        print(f"Total: {passed} tests")
        print("[OK] All Skeleton v2 tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
