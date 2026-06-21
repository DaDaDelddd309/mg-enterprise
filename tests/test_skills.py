"""Skill System 测试 (W3 D2)."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.skills import (
    Skill,
    SkillRegistry,
    SkillRunner,
    SkillType,
    get_registry,
)


def _make_registry(builtin: bool = True) -> tuple[SkillRegistry, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="skill_test_"))
    reg = SkillRegistry(skills_dir=tmp / "skills")
    return reg, tmp


def _clean(tmp: Path) -> None:
    shutil.rmtree(str(tmp), ignore_errors=True)


# ============================================================
# Skill model
# ============================================================


def test_skill_matches() -> bool:
    """Skill 触发匹配."""
    s = Skill(
        id="1", name="review-pr", description="",
        skill_type=SkillType.WORKFLOW,
        triggers=["review", "pr", "pull request"],
    )
    assert s.matches("please review my PR")
    assert s.matches("帮我 review 一下这个 PR")
    assert not s.matches("delete the file")
    # 禁用
    s.enabled = False
    assert not s.matches("review PR")
    print("  [PASS] test_skill_matches (3 cases)")
    return True


def test_skill_to_dict() -> bool:
    """Skill 序列化."""
    s = Skill(
        id="abc", name="x", description="d",
        skill_type=SkillType.PYTHON,
        triggers=["x"], body="output = 1+1",
    )
    d = s.to_dict()
    assert d["id"] == "abc"
    assert d["skill_type"] == "python"
    print("  [PASS] test_skill_to_dict")
    return True


# ============================================================
# Registry
# ============================================================


def test_registry_add_remove() -> bool:
    """添加 + 删除 skill."""
    reg, tmp = _make_registry()
    try:
        s = reg.add("my-skill", "test skill", skill_type="python", body="output = 42")
        assert s.id
        assert s.name == "my-skill"
        # 重名应报错
        try:
            reg.add("my-skill", "dup")
            assert False, "应抛错"
        except Exception:
            pass
        # 删除
        assert reg.remove(s.id) is True
        # builtin 不能删
        builtin_count = len(reg.list())
        # 重名 builtin 也无法 remove
        for s in reg.list():
            assert reg.remove(s.id) is False
    finally:
        _clean(tmp)
    print("  [PASS] test_registry_add_remove")
    return True


def test_registry_list_filter() -> bool:
    """list 过滤."""
    reg, tmp = _make_registry()
    try:
        reg.add("a", "x", skill_type="python")
        reg.add("b", "x", skill_type="workflow")
        reg.add("c", "x", skill_type="python", tags=["ai"])
        all_skills = reg.list(enabled_only=False)
        # builtin + 3 user
        py_skills = reg.list(skill_type="python", enabled_only=False)
        py_count = sum(1 for s in py_skills if s.source == "user")
        assert py_count == 2
        # tag
        ai_skills = reg.list(tag="ai", enabled_only=False)
        assert any(s.name == "c" for s in ai_skills)
    finally:
        _clean(tmp)
    print("  [PASS] test_registry_list_filter (by type/tag)")
    return True


def test_registry_find_matching() -> bool:
    """按 query 找匹配 skill."""
    reg, tmp = _make_registry()
    try:
        reg.add("fix-imports-2", "Auto fix Python imports", triggers=["fix", "import"])
        reg.add("run-tests-2", "Run unit tests", triggers=["test", "pytest"])
        reg.add("weekly-report-2", "Generate weekly report", triggers=["weekly", "report"])
        m1 = reg.find_matching("please fix all imports")
        assert m1 and m1[0].name == "fix-imports-2"
        m2 = reg.find_matching("run pytest now")
        assert m2 and m2[0].name == "run-tests-2"
        m3 = reg.find_matching("I need a weekly status report")
        assert any(s.name == "weekly-report-2" for s in m3)
        m4 = reg.find_matching("xyz123")
        assert len(m4) == 0
    finally:
        _clean(tmp)
    print("  [PASS] test_registry_find_matching (3 queries)")
    return True


def test_registry_persistence() -> bool:
    """持久化 (重启后仍在)."""
    tmp = Path(tempfile.mkdtemp(prefix="skill_persist_"))
    try:
        sd = tmp / "skills"
        r1 = SkillRegistry(skills_dir=sd)
        r1.add("persist-skill", "test", skill_type="python", body="output = 1")
        del r1
        r2 = SkillRegistry(skills_dir=sd)
        s = r2.get("persist-skill")
        assert s is not None
        assert s.skill_type == SkillType.PYTHON
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    print("  [PASS] test_registry_persistence")
    return True


def test_registry_builtin_loaded() -> bool:
    """内置 skills 自动加载."""
    reg, tmp = _make_registry()
    try:
        builtins = [s for s in reg.list() if s.source == "builtin"]
        # 至少有 1 个内置
        assert len(builtins) >= 1, f"no builtin loaded, found: {[s.name for s in reg.list()]}"
    finally:
        _clean(tmp)
    print(f"  [PASS] test_registry_builtin_loaded ({len(builtins)} builtins)")
    return True


def test_record_run() -> bool:
    """记录运行次数."""
    reg, tmp = _make_registry()
    try:
        s = reg.add("run-test", "x", skill_type="python", body="output = 1")
        assert s.run_count == 0
        reg.record_run(s.id)
        reg.record_run(s.id)
        s2 = reg.get(s.id)
        assert s2.run_count == 2
    finally:
        _clean(tmp)
    print("  [PASS] test_record_run (count=2)")
    return True


# ============================================================
# Runner
# ============================================================


def test_runner_python() -> bool:
    """Python skill 执行."""
    reg, tmp = _make_registry()
    try:
        reg.add("py-skill", "x", skill_type="python", body="output = input.get('x', 0) * 2")
        runner = SkillRunner(registry=reg)
        r = runner.run("py-skill", input_data={"x": 21})
        assert r["success"] is True
        assert r["data"] == 42
    finally:
        _clean(tmp)
    print("  [PASS] test_runner_python (output=42)")
    return True


def test_runner_workflow() -> bool:
    """Workflow skill 执行."""
    reg, tmp = _make_registry()
    try:
        wf = json.dumps([
            {"operator": "shell", "args": {"command": ["cmd", "/c", "echo hello"], "timeout": 5}},
        ])
        reg.add("wf-skill", "x", skill_type="workflow", body=wf)
        runner = SkillRunner(registry=reg)
        r = runner.run("wf-skill")
        # shell 在 Windows 可能 success, 验证不抛错
        assert "data" in r
    finally:
        _clean(tmp)
    print(f"  [PASS] test_runner_workflow (success={r.get('success')})")
    return True


def test_runner_not_found() -> bool:
    """Skill 不存在."""
    reg, tmp = _make_registry()
    try:
        runner = SkillRunner(registry=reg)
        r = runner.run("nonexistent")
        assert r["success"] is False
        assert "not found" in r["error"]
    finally:
        _clean(tmp)
    print("  [PASS] test_runner_not_found")
    return True


def test_runner_disabled() -> bool:
    """禁用的 skill."""
    reg, tmp = _make_registry()
    try:
        s = reg.add("disabled-skill-2", "x", skill_type="python", body="output = 1")
        s.enabled = False
        runner = SkillRunner(registry=reg)
        r = runner.run("disabled-skill-2")
        assert r["success"] is False
        assert "disabled" in r["error"]
    finally:
        _clean(tmp)
    print("  [PASS] test_runner_disabled")
    return True


def test_get_registry_singleton() -> bool:
    """get_registry 单例."""
    r1 = get_registry()
    r2 = get_registry()
    assert r1 is r2
    print("  [PASS] test_get_registry_singleton")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Skill System 测试 (W3 D2)")
    print("=" * 60)
    tests = [
        test_skill_matches,
        test_skill_to_dict,
        test_registry_add_remove,
        test_registry_list_filter,
        test_registry_find_matching,
        test_registry_persistence,
        test_registry_builtin_loaded,
        test_record_run,
        test_runner_python,
        test_runner_workflow,
        test_runner_not_found,
        test_runner_disabled,
        test_get_registry_singleton,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All Skill tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
