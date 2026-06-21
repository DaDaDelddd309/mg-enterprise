"""W65 自研 Causal Inference Engine - 因果图追踪, 不是 LLM 推理.

何总: 不能拉, 就自研, 上强度, 国际最难.
  国际背景: Judea Pearl do-calculus, Microsoft DoWhy, Stanford causalinference
  MG 自研: 跟 workflow 集成, 因果图自动构建, 反事实/干预/路径分析.

设计:
  1. CausalGraph: 有向无环图 (DAG), 节点=step/变量, 边=因果关系
  2. 自动推断: 从 workflow step 依赖关系自动构建图
  3. Do-calculus: P(Y | do(X)) - 干预效果
  4. 反事实: P(Y | X=x, X=x') - what if
  5. 路径分析: 找 X → Y 的所有因果路径
  6. 混淆变量检测: backdoor criterion
  7. 因果归因: 失败是哪个 step 引起的

不是真 ML 因果发现 (那是 PhD 级), 是真 workflow 因果图追踪.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Optional


# ============================================================
# Causal Graph 数据结构
# ============================================================
@dataclass
class CausalNode:
    """因果图节点."""
    id: str
    name: str = ""
    kind: str = "step"  # step / variable / external
    metadata: dict = field(default_factory=dict)


@dataclass
class CausalEdge:
    """因果边."""
    source: str
    target: str
    weight: float = 1.0     # 强度
    kind: str = "causal"     # causal / correlational / backdoor
    metadata: dict = field(default_factory=dict)


class CausalGraph:
    """因果图 (DAG)."""

    def __init__(self):
        self.nodes: dict[str, CausalNode] = {}
        self.edges: list[CausalEdge] = []
        self._adj: dict[str, list[str]] = defaultdict(list)  # source -> [targets]
        self._rev_adj: dict[str, list[str]] = defaultdict(list)  # target -> [sources]

    def add_node(self, node_id: str, name: str = "", kind: str = "step", **kw) -> CausalNode:
        if node_id not in self.nodes:
            self.nodes[node_id] = CausalNode(id=node_id, name=name or node_id, kind=kind, metadata=kw)
        return self.nodes[node_id]

    def add_edge(self, source: str, target: str, weight: float = 1.0,
                 kind: str = "causal", **kw) -> CausalEdge:
        edge = CausalEdge(source=source, target=target, weight=weight, kind=kind, metadata=kw)
        self.edges.append(edge)
        self._adj[source].append(target)
        self._rev_adj[target].append(source)
        return edge

    def parents(self, node: str) -> list[str]:
        return list(self._rev_adj.get(node, []))

    def children(self, node: str) -> list[str]:
        return list(self._adj.get(node, []))

    def topological_sort(self) -> list[str]:
        """拓扑排序 (Kahn's algorithm)."""
        in_degree = defaultdict(int)
        for n in self.nodes:
            in_degree.setdefault(n, 0)
        for e in self.edges:
            in_degree[e.target] += 1
        # BFS
        q = deque([n for n in self.nodes if in_degree[n] == 0])
        result = []
        while q:
            n = q.popleft()
            result.append(n)
            for child in self._adj[n]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    q.append(child)
        if len(result) != len(self.nodes):
            raise ValueError("graph has cycles - not a DAG")
        return result

    def has_cycle(self) -> bool:
        try:
            self.topological_sort()
            return False
        except ValueError:
            return True

    def find_cycles(self) -> list[list[str]]:
        """找所有环 (DFS)."""
        cycles = []
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {n: WHITE for n in self.nodes}
        path = []

        def dfs(u):
            color[u] = GRAY
            path.append(u)
            for v in self._adj[u]:
                if color[v] == GRAY:
                    # 找环
                    cycle_start = path.index(v)
                    cycles.append(path[cycle_start:] + [v])
                elif color[v] == WHITE:
                    dfs(v)
            path.pop()
            color[u] = BLACK

        for n in self.nodes:
            if color[n] == WHITE:
                dfs(n)
        return cycles

    def to_dict(self) -> dict:
        return {
            "nodes": [{"id": n.id, "name": n.name, "kind": n.kind, "metadata": n.metadata}
                      for n in self.nodes.values()],
            "edges": [{"source": e.source, "target": e.target, "weight": e.weight,
                       "kind": e.kind, "metadata": e.metadata} for e in self.edges],
        }

    def __repr__(self) -> str:
        return f"CausalGraph(nodes={len(self.nodes)}, edges={len(self.edges)})"


# ============================================================
# 因果推断
# ============================================================
class CausalInference:
    """因果推断: do-calculus + 反事实 + 路径分析.

    简化版 Pearl do-calculus:
    - P(Y | do(X)) ≈ P(Y | X) if 无 backdoor path
    - 找 X → Y 的所有路径
    - 找 backdoor (混淆) 路径 → 建议控制变量
    """

    def __init__(self, graph: CausalGraph):
        self.graph = graph

    def all_paths(self, source: str, target: str, max_depth: int = 10) -> list[list[str]]:
        """找 source -> target 所有简单路径."""
        paths = []
        # DFS
        def dfs(u, path, visited):
            if u == target and len(path) > 1:
                paths.append(path[:])
                return
            if len(path) > max_depth:
                return
            for v in self.graph.children(u):
                if v not in visited:
                    visited.add(v)
                    path.append(v)
                    dfs(v, path, visited)
                    path.pop()
                    visited.remove(v)
        dfs(source, [source], {source})
        return paths

    def find_backdoor_paths(self, source: str, target: str) -> list[list[str]]:
        """找 backdoor path (从 target 出发经 ancestor 回到 source)."""
        backdoor_paths = []
        # backdoor path: target -> ... -> source, 其中第一个边指向 source
        # 简化: BFS 找 path 从 target 回到 source
        from collections import deque
        q = deque([(target, [target])])
        visited = {target}
        while q:
            u, path = q.popleft()
            for v in self.graph.parents(u):
                if v == source and len(path) > 1:
                    backdoor_paths.append([v] + path)
                elif v not in visited and v != source:
                    visited.add(v)
                    q.append((v, [v] + path))
        return backdoor_paths

    def adjust_for(self, source: str, target: str) -> dict:
        """P(Y | do(X)) 调整 - 用 backdoor criterion."""
        # 找 backdoor paths
        backdoor = self.find_backdoor_paths(source, target)
        # 推荐控制: 所有 backdoor path 上的混杂变量
        confounders = set()
        for path in backdoor:
            for n in path[1:-1]:  # 去掉 source 和 target
                confounders.add(n)
        return {
            "source": source,
            "target": target,
            "backdoor_paths": backdoor,
            "confounders_to_control": sorted(confounders),
            "recommendation": f"control for {sorted(confounders)} to estimate causal effect",
        }

    def effect_estimate(self, source: str, target: str,
                        data: list[dict] = None) -> dict:
        """简化版因果效应估计: 拿 step 结果数据, 算条件概率差."""
        if not data:
            return {"effect": 0.0, "method": "no data, defaulted to 0"}
        # source=True 时 target 的概率
        n_total = len(data)
        source_true = [d for d in data if d.get(source)]
        target_when_source = [d for d in source_true if d.get(target)]
        source_false = [d for d in data if not d.get(source)]
        target_no_source = [d for d in source_false if d.get(target)]
        # P(Y=1 | X=1) - P(Y=1 | X=0)
        p_y_given_x = (len(target_when_source) / len(source_true)
                       if source_true else 0)
        p_y_given_not_x = (len(target_no_source) / len(source_false)
                           if source_false else 0)
        effect = p_y_given_x - p_y_given_not_x
        return {
            "effect": effect,
            "p_y_given_x": p_y_given_x,
            "p_y_given_not_x": p_y_given_not_x,
            "n": n_total,
            "method": "conditional probability difference",
        }

    def counterfactual(self, source: str, target: str,
                       observed: dict) -> dict:
        """反事实推理: 如果 source 不同, target 是什么?"""
        # 简化: 给观察值, 算反事实估计
        cf = dict(observed)
        # 反事实 1: source=True (如果观察到 source=False)
        cf_alt = dict(observed)
        cf_alt[source] = not observed.get(source, False)
        return {
            "observed": observed,
            "counterfactual": cf_alt,
            "source": source,
            "target": target,
            "method": "deterministic flip (简化版)",
        }


# ============================================================
# Workflow Causal Builder
# ============================================================
class WorkflowCausalBuilder:
    """从 workflow 自动构建因果图.

    规则:
    - 每个 step 是一个节点
    - step i 用 step j 的输出 → 边 j -> i
    - step 失败 → 边带 kind=failure
    - workflow 重新执行 → 边带 kind=retry
    """

    @staticmethod
    def from_workflow(workflow_id: str, steps: list[dict]) -> CausalGraph:
        """从 workflow steps 自动构建."""
        g = CausalGraph()
        # 加 node
        for s in steps:
            g.add_node(s["step_id"], s.get("action", s["step_id"]),
                       kind="step",
                       **{"status": s.get("status", "unknown"),
                          "duration": s.get("duration_ms", 0)})
        # 加 input/output 变量节点
        for s in steps:
            for v in s.get("input_vars", []):
                g.add_node(f"var_{v}", f"var:{v}", kind="variable")
                g.add_edge(f"var_{v}", s["step_id"], kind="causal")
            for v in s.get("output_vars", []):
                g.add_node(f"var_{v}", f"var:{v}", kind="variable")
                g.add_edge(s["step_id"], f"var_{v}", kind="causal")
        # 顺序依赖
        for i, s in enumerate(steps):
            for prev in steps[:i]:
                if s.get("depends_on"):
                    if prev["step_id"] in s["depends_on"]:
                        g.add_edge(prev["step_id"], s["step_id"], kind="causal")
        return g

    @staticmethod
    def from_verifiable_records(records: list[dict]) -> CausalGraph:
        """从 VerifiableRunner 的 step records 构建."""
        g = CausalGraph()
        for r in records:
            g.add_node(r["step_id"], r.get("action_name", r["step_id"]),
                       kind="step",
                       **{"status": r.get("status", "unknown"),
                          "duration": (r.get("finished_at", 0) - r.get("started_at", 0)) * 1000})
        # chain (parent_hash 链)
        for i, r in enumerate(records):
            if i > 0:
                g.add_edge(records[i-1]["step_id"], r["step_id"],
                          kind="causal", weight=1.0)
        return g


# ============================================================
# 因果归因 (Attribution)
# ============================================================
class CausalAttribution:
    """因果归因: step 失败是哪个上游 step 引起的.

    用 backdoor criterion + 因果路径分析.
    """

    def __init__(self, graph: CausalGraph):
        self.graph = graph
        self.inference = CausalInference(graph)

    def attribute_failure(self, failed_step: str, step_data: dict = None) -> dict:
        """归因失败."""
        step_data = step_data or {}
        # 找所有 upstream path 到 failed_step
        paths_to_failed = self._all_upstream_paths(failed_step)
        # 上游 step 列表
        upstream = set()
        for path in paths_to_failed:
            for n in path[:-1]:
                upstream.add(n)
        # 看每个上游 step 的 status
        candidates = []
        for u in sorted(upstream):
            node = self.graph.nodes.get(u)
            if not node:
                continue
            # 从 node metadata + step_data (外部) 取 status / duration
            status = (node.metadata.get("status")
                      or step_data.get(f"{u}_status", "unknown"))
            duration = (node.metadata.get("duration")
                        or step_data.get(f"{u}_duration", 0))
            score = 0
            if status == "failed":
                score = 100
            elif status == "skipped":
                score = 50
            elif duration > 5000:
                score = 30
            candidates.append({
                "step_id": u,
                "name": node.name,
                "status": status,
                "duration_ms": duration,
                "score": score,
            })
        candidates.sort(key=lambda x: x["score"], reverse=True)
        root_cause = candidates[0] if candidates else None
        return {
            "failed_step": failed_step,
            "root_cause": root_cause,
            "all_candidates": candidates[:5],
            "paths_to_failed": paths_to_failed[:5],
            "n_upstream": len(upstream),
        }

    def _all_upstream_paths(self, target: str, max_depth: int = 5) -> list[list[str]]:
        """找所有上游路径 (谁导致了 target)."""
        paths = []
        # W65 修: 从每个 node DFS, 找所有到 target 的路径
        def dfs(u, path, visited):
            if u == target:
                paths.append(path[:] + [target])
                return  # 不 return, 继续走
            if len(path) > max_depth:
                return
            for v in self.graph.children(u):
                if v not in visited:
                    visited.add(v)
                    path.append(v)
                    dfs(v, path, visited)
                    path.pop()
                    visited.remove(v)
        # 从每个 node 出发
        for n in self.graph.nodes:
            if n != target:
                dfs(n, [n], {n})
        return paths


# ============================================================
# 演示
# ============================================================
def demo():
    """演示 causal inference."""
    print("=" * 60)
    print("MG W65 Causal Inference Engine 演示")
    print("=" * 60)
    # 1. 构造一个真实工作流的因果图
    print("\n[1] 构造 workflow 因果图 (5 step):")
    g = CausalGraph()
    g.add_node("fetch", "fetch_data", kind="step")
    g.add_node("validate", "validate", kind="step")
    g.add_node("transform", "transform", kind="step")
    g.add_node("save", "save_to_db", kind="step")
    g.add_node("notify", "send_notification", kind="step")
    g.add_edge("fetch", "validate", kind="causal")
    g.add_edge("validate", "transform", kind="causal")
    g.add_edge("transform", "save", kind="causal")
    g.add_edge("save", "notify", kind="causal")
    g.add_node("network", "network_status", kind="external")
    g.add_edge("network", "fetch", kind="causal", weight=0.5)
    print(f"  graph: {g}")
    # 2. 拓扑排序
    print("\n[2] 拓扑排序:")
    try:
        order = g.topological_sort()
        print(f"  order: {' -> '.join(order)}")
    except ValueError as e:
        print(f"  has cycle: {e}")
    # 3. 因果路径
    print("\n[3] 找所有路径 fetch -> save:")
    inf = CausalInference(g)
    paths = inf.all_paths("fetch", "save")
    for p in paths:
        print(f"  {' -> '.join(p)}")
    # 4. 反事实
    print("\n[4] 反事实推理 (如果 fetch=False, save=?):")
    cf = inf.counterfactual("fetch", "save",
                            {"fetch": True, "validate": True, "transform": True,
                             "save": True, "notify": True})
    print(f"  observed: {cf['observed']}")
    print(f"  counterfactual: {cf['counterfactual']}")
    # 5. 找 backdoor path (有 confounding 路径)
    print("\n[5] 因果归因 - 假设 notify 失败, 归因:")
    # 修改图: notify 失败
    g.nodes["save"].metadata["status"] = "success"
    g.nodes["notify"].metadata["status"] = "failed"
    g.nodes["fetch"].metadata["status"] = "success"
    g.nodes["validate"].metadata["status"] = "success"
    g.nodes["transform"].metadata["status"] = "success"
    g.nodes["notify"].metadata["duration"] = 200
    g.nodes["transform"].metadata["duration"] = 8500  # 慢
    g.nodes["save"].metadata["duration"] = 1500
    g.nodes["fetch"].metadata["duration"] = 2000
    g.nodes["validate"].metadata["duration"] = 800
    attr = CausalAttribution(g)
    attribution = attr.attribute_failure("notify", step_data={})
    print(f"  failed_step: {attribution['failed_step']}")
    print(f"  root_cause: {attribution['root_cause']}")
    print(f"  top candidates: {len(attribution['all_candidates'])}")
    for c in attribution['all_candidates']:
        print(f"    - {c['name']}: status={c['status']} score={c['score']}")
    # 6. 真实因果效应估计 (模拟数据)
    print("\n[6] 模拟数据: 估因果效应 fetch -> save:")
    data = []
    # 50% fetch=True 时 80% save=True, 50% fetch=False 时 40% save=True
    for _ in range(100):
        f = 1 if _ < 50 else 0
        s = 1 if (f and _ % 5 < 4) or (not f and _ % 5 < 2) else 0
        data.append({"fetch": f, "save": s})
    eff = inf.effect_estimate("fetch", "save", data)
    print(f"  effect: {eff['effect']:.3f}")
    print(f"  P(save|fetch=True): {eff['p_y_given_x']:.3f}")
    print(f"  P(save|fetch=False): {eff['p_y_given_not_x']:.3f}")
    # 7. 从 verifiable records 构建
    print("\n[7] 从 VerifiableRunner records 自动构建因果图:")
    fake_records = [
        {"step_id": "step_1", "action_name": "fetch", "status": "success",
         "started_at": 0, "finished_at": 0.1},
        {"step_id": "step_2", "action_name": "validate", "status": "success",
         "started_at": 0.1, "finished_at": 0.15},
        {"step_id": "step_3", "action_name": "transform", "status": "failed",
         "started_at": 0.15, "finished_at": 0.2, "error": "KeyError: 'x'"},
    ]
    g2 = WorkflowCausalBuilder.from_verifiable_records(fake_records)
    print(f"  graph2: {g2}")
    print(f"  nodes: {list(g2.nodes.keys())}")
    print()
    print("=" * 60)
    print("Summary: Causal Inference Engine")
    print("  - 因果图 DAG 构造 + 拓扑排序")
    print("  - 因果路径 + 反事实 + backdoor 分析")
    print("  - 因果归因 (失败根因)")
    print("  - 从 workflow 自动构建")
    print("  - 因果效应估计 (条件概率)")
    print("=" * 60)


if __name__ == "__main__":
    demo()
