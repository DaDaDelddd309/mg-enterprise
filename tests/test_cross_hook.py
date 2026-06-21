"""W21 cross_hook 测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_repo_dataclass() -> bool:
    """Repo 数据结构."""
    from mg.cross_hook import Repo
    r = Repo(name="x", path=Path("/tmp/x"), tags=["core"], depends_on=["y"])
    d = r.to_dict()
    assert d["name"] == "x"
    assert d["tags"] == ["core"]
    assert d["depends_on"] == ["y"]
    print("  [PASS] test_repo_dataclass")
    return True


def test_edge_kind_enum() -> bool:
    """EdgeKind 4 态."""
    from mg.cross_hook import EdgeKind
    assert EdgeKind.IMPORT.value == "import"
    assert EdgeKind.API.value == "api"
    assert EdgeKind.DATA.value == "data"
    assert EdgeKind.DEPLOY.value == "deploy"
    print("  [PASS] test_edge_kind_enum")
    return True


def test_hook_event_to_dict() -> bool:
    """HookEvent.to_dict."""
    from mg.cross_hook import HookEvent, EdgeKind
    e = HookEvent(
        source="a", edge_kind=EdgeKind.API, targets=["b", "c"],
        timestamp_ms=1000, reason="x", payload={"k": "v"},
    )
    d = e.to_dict()
    assert d["source"] == "a"
    assert d["edge_kind"] == "api"
    assert d["targets"] == ["b", "c"]
    assert d["payload"] == {"k": "v"}
    print("  [PASS] test_hook_event_to_dict")
    return True


def test_registry_register() -> bool:
    """注册 repo."""
    from mg.cross_hook import RepoRegistry
    r = RepoRegistry()
    a = r.register("a", "/p/a", tags=["core"])
    b = r.register("b", "/p/b", depends_on=["a"])
    assert a.name == "a"
    assert b.depends_on == ["a"]
    # 反向 deps 自动加
    assert "b" in a.reverse_deps
    print("  [PASS] test_registry_register")
    return True


def test_registry_get_all_remove() -> bool:
    """get / all / remove."""
    from mg.cross_hook import RepoRegistry
    r = RepoRegistry()
    r.register("a", "/p/a")
    r.register("b", "/p/b", depends_on=["a"])
    assert r.get("a") is not None
    assert r.get("nonexist") is None
    assert len(r.all()) == 2
    assert r.remove("b") is True
    assert r.get("b") is None
    # a 的 reverse_deps 也要清
    assert "b" not in r.get("a").reverse_deps
    assert r.remove("nope") is False
    print("  [PASS] test_registry_get_all_remove")
    return True


def test_registry_save_load() -> bool:
    """save / load roundtrip."""
    from mg.cross_hook import RepoRegistry
    r1 = RepoRegistry()
    r1.register("a", "/p/a", tags=["core"])
    r1.register("b", "/p/b", depends_on=["a"])
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        p = f.name
    r1.save(Path(p))
    r2 = RepoRegistry()
    assert r2.load(Path(p)) is True
    assert r2.get("a") is not None
    assert r2.get("b").depends_on == ["a"]
    Path(p).unlink()
    print("  [PASS] test_registry_save_load")
    return True


def test_registry_load_missing() -> bool:
    """load 不存在的文件."""
    from mg.cross_hook import RepoRegistry
    r = RepoRegistry()
    assert r.load(Path("/tmp/not_exists_999.json")) is False
    print("  [PASS] test_registry_load_missing")
    return True


def test_dep_graph_topo_simple() -> bool:
    """拓扑排序简单链."""
    from mg.cross_hook import RepoRegistry, DepGraph
    r = RepoRegistry()
    r.register("a", "/a")
    r.register("b", "/b", depends_on=["a"])
    r.register("c", "/c", depends_on=["b"])
    g = DepGraph(r)
    order = g.topo_sort()
    assert order.index("a") < order.index("b") < order.index("c")
    print("  [PASS] test_dep_graph_topo_simple")
    return True


def test_dep_graph_topo_diamond() -> bool:
    """菱形依赖."""
    from mg.cross_hook import RepoRegistry, DepGraph
    r = RepoRegistry()
    r.register("a", "/a")
    r.register("b", "/b", depends_on=["a"])
    r.register("c", "/c", depends_on=["a"])
    r.register("d", "/d", depends_on=["b", "c"])
    g = DepGraph(r)
    order = g.topo_sort()
    assert order.index("a") < order.index("b")
    assert order.index("a") < order.index("c")
    assert order.index("b") < order.index("d")
    assert order.index("c") < order.index("d")
    print("  [PASS] test_dep_graph_topo_diamond")
    return True


def test_dep_graph_no_cycle() -> bool:
    """无环."""
    from mg.cross_hook import RepoRegistry, DepGraph
    r = RepoRegistry()
    r.register("a", "/a")
    r.register("b", "/b", depends_on=["a"])
    g = DepGraph(r)
    assert g.has_cycle() is False
    assert g.find_cycle() == []
    print("  [PASS] test_dep_graph_no_cycle")
    return True


def test_dep_graph_cycle() -> bool:
    """环检测."""
    from mg.cross_hook import RepoRegistry, DepGraph
    r = RepoRegistry()
    r.register("a", "/a", depends_on=["c"])
    r.register("b", "/b", depends_on=["a"])
    r.register("c", "/c", depends_on=["b"])
    g = DepGraph(r)
    assert g.has_cycle() is True
    cyc = g.find_cycle()
    assert len(cyc) >= 3
    print("  [PASS] test_dep_graph_cycle")
    return True


def test_dep_graph_affected() -> bool:
    """BFS 受影响."""
    from mg.cross_hook import RepoRegistry, DepGraph
    r = RepoRegistry()
    r.register("a", "/a")
    r.register("b", "/b", depends_on=["a"])
    r.register("c", "/c", depends_on=["b"])
    r.register("d", "/d", depends_on=["b"])
    g = DepGraph(r)
    # a 改 -> 影响 b, c, d
    aff = g.affected("a")
    assert set(aff) == {"b", "c", "d"}
    # b 改 -> 影响 c, d
    aff = g.affected("b")
    assert set(aff) == {"c", "d"}
    # c 改 -> 空
    assert g.affected("c") == []
    # 不存在的 repo
    assert g.affected("nope") == []
    print("  [PASS] test_dep_graph_affected")
    return True


def test_cross_hook_on_commit() -> bool:
    """commit 触发."""
    from mg.cross_hook import RepoRegistry, CrossHook
    r = RepoRegistry()
    r.register("core", "/core")
    r.register("web", "/web", depends_on=["core"])
    r.register("mobile", "/mobile", depends_on=["core"])
    ch = CrossHook(r)
    evt = ch.on_commit("core", reason="API change")
    assert evt.source == "core"
    assert set(evt.targets) == {"web", "mobile"}
    assert len(ch.history) == 1
    print("  [PASS] test_cross_hook_on_commit")
    return True


def test_cross_hook_on_deploy() -> bool:
    """deploy 触发."""
    from mg.cross_hook import RepoRegistry, CrossHook, EdgeKind
    r = RepoRegistry()
    r.register("api", "/api")
    r.register("worker", "/worker", depends_on=["api"])
    ch = CrossHook(r)
    evt = ch.on_deploy("api", reason="v1.0 release")
    assert evt.edge_kind == EdgeKind.DEPLOY
    assert evt.targets == ["worker"]
    print("  [PASS] test_cross_hook_on_deploy")
    return True


def test_cross_hook_history() -> bool:
    """history 累积 + recent + events_for."""
    from mg.cross_hook import RepoRegistry, CrossHook
    r = RepoRegistry()
    r.register("a", "/a")
    r.register("b", "/b", depends_on=["a"])
    ch = CrossHook(r)
    ch.on_commit("a")
    ch.on_commit("b")
    ch.on_deploy("a")
    assert len(ch.history) == 3
    assert len(ch.recent_events(2)) == 2
    a_events = ch.events_for("a")
    # a 出现 2 次 (commit + deploy), b 自己 commit 1 次不计入
    assert len(a_events) == 2
    b_events = ch.events_for("b")
    # b 出现 3 次: a->b (commit), b->[], a->b (deploy)
    assert len(b_events) == 3
    print("  [PASS] test_cross_hook_history")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W21 Cross Hook Tests")
    print("=" * 60)
    tests = [
        test_repo_dataclass,
        test_edge_kind_enum,
        test_hook_event_to_dict,
        test_registry_register,
        test_registry_get_all_remove,
        test_registry_save_load,
        test_registry_load_missing,
        test_dep_graph_topo_simple,
        test_dep_graph_topo_diamond,
        test_dep_graph_no_cycle,
        test_dep_graph_cycle,
        test_dep_graph_affected,
        test_cross_hook_on_commit,
        test_cross_hook_on_deploy,
        test_cross_hook_history,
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
        print("[OK] All Cross Hook tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
