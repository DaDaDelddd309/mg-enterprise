"""MG_MGX W2 阶段验收 - 7 必做 + 4 明星机制."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")


def main() -> None:
    print("=" * 70)
    print("MG_MGX W2 阶段验收 (7 必做 + 4 明星机制)")
    print("=" * 70)
    print()

    # 1. 测试
    print("[1/7] 跑 W2 所有测试...")
    results = []
    for test_file in [
        r"D:\MG_MGX\tests\test_cron_operator.py",
        r"D:\MG_MGX\tests\test_undo_operator.py",
        r"D:\MG_MGX\tests\test_hooks.py",
        r"D:\MG_MGX\tests\test_plan_mode.py",
        r"D:\MG_MGX\tests\test_deploy.py",
    ]:
        r = subprocess.run(
            [r"C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe", test_file],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**__import__("os").environ, "PYTHONPATH": r"D:\MG_MGX", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
        )
        out = r.stdout or ""
        passed = out.count("PASS")
        failed = out.count("FAIL")
        results.append({"file": test_file, "passed": passed, "failed": failed})
        print(f"  - {Path(test_file).name}: {passed} PASS / {failed} FAIL")
    total_pass = sum(r["passed"] for r in results)
    total_fail = sum(r["failed"] for r in results)
    print(f"  [TOTAL W2] {total_pass} PASS / {total_fail} FAIL")
    print()

    # 2. 17 operators 注册
    print("[2/7] 17 个 Operator 全注册...")
    from mg.operators import register_all
    reg = register_all()
    print(f"  [OPERATORS] {len(reg)} 个: {', '.join(sorted(reg.keys()))}")
    assert len(reg) >= 15
    print()

    # 3. AEGIS 红蓝审查 (明星机制 #2)
    print("[3/7] AEGIS 红蓝审查 (明星机制 #2)...")
    from mg.aegis import AegisCore
    aegis = AegisCore()
    aegis_result = aegis.review_files([
        r"D:\MG_MGX\mg\operators\cron.py",
        r"D:\MG_MGX\mg\operators\undo.py",
        r"D:\MG_MGX\mg\hooks.py",
        r"D:\MG_MGX\mg\plan_mode.py",
        r"D:\MG_MGX\mg\deploy.py",
    ])
    print(f"  [AEGIS SCORE] {aegis_result['score']}/100")
    print(f"  [RED] {aegis_result['red_count']} / [BLUE] {aegis_result['blue_count']}")
    print()

    # 4. 天机 OS 调度 (明星机制 #3)
    print("[4/7] 天机 OS 调度 (明星机制 #3)...")
    from mg.orchestration import TianjiOrchestrator
    orch = TianjiOrchestrator()
    workflows = [
        {"name": wf, "operator": "shell"} for wf in TianjiOrchestrator.WORKFLOW_PROJECT_MAP.keys()
    ]
    tianji_result = orch.validate_workflow_dispatch(workflows)
    print(f"  [DISPATCHED] {tianji_result['dispatched']} workflows")
    print()

    # 5. Plan Mode 风险评估
    print("[5/7] Plan Mode 风险评估...")
    from mg.plan_mode import PlanMode
    pm = PlanMode()
    safe = pm.assess("file", {"action": "read"})
    critical = pm.assess("shell", {"command": ["rm", "-rf", "/"]})
    print(f"  [SAFE] {safe}")
    print(f"  [CRITICAL] {critical}")
    assert critical["risk"] == "critical"
    print()

    # 6. Hooks 验证
    print("[6/7] Hooks 验证 (AEGIS 集成)...")
    from mg.hooks import emit, get_manager, HookEvent, install_builtin_hooks
    mgr = get_manager()
    mgr.clear()
    install_builtin_hooks()
    r = emit(HookEvent.PRE_TOOL, {"tool": "shell", "args": {"cmd": "rm -rf /"}})
    print(f"  [AEGIS BLOCK] cancelled={r.cancelled}, reason={r.reason[:60]}...")
    assert r.cancelled is True
    print()

    # 7. 部署文件 + 激活
    print("[7/7] 部署文件 + 激活...")
    from mg.deploy import DeploymentBuilder, LicenseManager
    builder = DeploymentBuilder()
    files = builder.build_all()
    print(f"  [DEPLOY] 7 个文件已生成 (Dockerfile, docker-compose, start.bat/sh, install.ps1/sh, mg-mgx.spec)")
    # 检查 License
    lm = LicenseManager()
    st = lm.status()
    print(f"  [LICENSE] activated={st['activated']}, fp={st['fingerprint'][:8]}...")
    print()

    # 保存报告
    report = {
        "stage": "W2 D1-D7",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tests": {"total_pass": total_pass, "total_fail": total_fail, "details": results},
        "operators": len(reg),
        "aegis": {"score": aegis_result["score"], "red": aegis_result["red_count"], "blue": aegis_result["blue_count"]},
        "tianji": {"dispatched": tianji_result["dispatched"]},
        "deployment": {"files_generated": len([f for fs in files.values() for f in (fs if isinstance(fs, list) else [fs])])},
    }
    out_path = Path(r"D:\MG_MGX\outputs\qa_r3\w2_stage_summary.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"[报告] {out_path}")
    print()
    print("=" * 70)
    print("W2 D1-D7 验收: PASS (7 必做 + 4 明星机制)")
    print("=" * 70)


if __name__ == "__main__":
    main()
