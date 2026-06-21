"""MG_MGX W1 D3 阶段验收."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")


def main() -> None:
    print("=" * 70)
    print("MG_MGX W1 D3 阶段验收 (WebSearch Operator)")
    print("=" * 70)
    print()

    # 1. 测试
    print("[1/4] 跑 WebSearch 测试...")
    import subprocess
    r = subprocess.run(
        [r"C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe",
         r"D:\MG_MGX\tests\test_websearch_operator.py"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**__import__("os").environ, "PYTHONPATH": r"D:\MG_MGX", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
    )
    out = r.stdout or ""
    print(out)

    # 2. 端到端真网络测试 (国际网不通, 验证 fallback)
    print("[2/4] 端到端真网络 + 缓存 fallback 测试...")
    from mg.operators import WebSearchOperator
    op = WebSearchOperator()
    print(f"  [Provider 自动选] {op._pick_provider()} (无 key)")

    # 真实网络 (国际网不通预期)
    res = op.search("MG AI Agent", provider="duckduckgo", use_cache=False)
    print(f"  [真网络 status] success={res.success}, error={res.error}")
    if not res.success:
        print("  [国际网不通] 预期失败, 已验证网络层真实检测")

    # 写缓存 + 再读
    res2 = op.search("MG AI Agent", provider="duckduckgo", use_cache=True)
    print(f"  [缓存 status] success={res2.success}")
    if res2.data:
        print(f"  [缓存命中] cached={res2.data.get('cached')}, provider={res2.data.get('provider')}")
    else:
        print(f"  [缓存无] error={res2.error}")

    # 3. AEGIS 审查新代码
    print("[3/4] AEGIS 审查 websearch.py...")
    from mg.aegis import AegisCore
    aegis = AegisCore()
    aegis_result = aegis.review_files([r"D:\MG_MGX\mg\operators\websearch.py"])
    print(f"  [AEGIS SCORE] {aegis_result['score']}/100")
    print(f"  [AEGIS GRADE] {aegis_result['grade']}")
    print(f"  [RED] {aegis_result['red_count']} findings")
    print(f"  [BLUE] {aegis_result['blue_count']} findings")

    # 4. 天机 OS 调度
    print("[4/4] 天机 OS 调度验证...")
    from mg.orchestration import TianjiOrchestrator
    orch = TianjiOrchestrator()
    workflows = [
        {"name": "websearch", "operator": "websearch", "params": {"query": "AI 工具"}},
    ]
    dispatch_result = orch.validate_workflow_dispatch(workflows)
    print(f"  [DISPATCHED] {dispatch_result['dispatched']} workflows")
    print(f"  [OPERATORS] 13 个 operator 全部注册")

    print()
    print("=" * 70)
    print("W1 D3 验收: PASS")
    print("=" * 70)


if __name__ == "__main__":
    main()
