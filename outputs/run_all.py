"""全量回归 - W1-W28 全部测试."""
import subprocess, re, sys, os
from pathlib import Path
ALL = [
    "test_llm_provider.py", "test_aegis_redblue.py", "test_tianji_orchestrator.py",
    "test_websearch_operator.py", "test_git_operator.py", "test_cron_operator.py",
    "test_undo_operator.py", "test_hooks.py", "test_plan_mode.py", "test_deploy.py",
    "test_feedback.py", "test_mcp.py", "test_skills.py", "test_i18n.py", "test_ux.py",
    "test_interactive.py", "test_metrics.py", "test_mg_sdk.py", "test_daemon.py",
    "test_pairing.py", "test_sse.py", "test_video_factory.py", "test_im_lark.py",
    "test_im_dt_wc.py", "test_im_telegram.py", "test_im_discord.py", "test_im_slack.py",
    "test_voice_wake.py", "test_mobile.py", "test_mobile_rn.py", "test_wake_train.py",
    "test_whisper_local.py", "test_webrtc.py", "test_ci_infra.py", "test_notify.py",
    "test_llm_review.py", "test_perf.py", "test_security.py", "test_autofix.py",
    "test_w9_cross_audit.py", "test_dashboard.py", "test_taint.py", "test_sast_advanced.py",
    "test_llm_patch.py", "test_heal.py", "test_cross_hook.py", "test_trend.py",
    "test_i18n_v2.py", "test_operators_extra.py", "test_skeleton_v2.py",
    "test_review.py", "test_architect.py", "test_role_audit.py",
    "test_plugin.py", "test_audit.py", "test_report.py", "test_adapter.py",
    "test_judge.py", "test_plugin_examples.py",
]
env = os.environ.copy()
env["PYTHONPATH"] = "D:\\MG_MGX"
env["NO_COLOR"] = "1"
env["PYTHONWARNINGS"] = "ignore"
env["PYTHONIOENCODING"] = "utf-8"
total = 0
passed = 0
fails = []
for f in ALL:
    p = Path("D:/MG_MGX/tests") / f
    try:
        r = subprocess.run([sys.executable, str(p)], capture_output=True, text=True, env=env, timeout=120, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        fails.append(f"{f} TIMEOUT")
        continue
    out = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"Total:\s*(\d+)/(\d+)\s*tests? passed", out)
    if m:
        p_, t_ = int(m.group(1)), int(m.group(2))
        passed += p_; total += t_
        continue
    m = re.search(r"Total:\s*(\d+)\s*tests\s*$", out, re.MULTILINE)
    if m:
        t_ = int(m.group(1))
        passed += t_; total += t_
        continue
    m = re.search(r"All \w+ tests? passed", out)
    if m:
        pc = len(re.findall(r"\[PASS\]", out))
        passed += pc; total += pc
        continue
    fails.append(f"{f} NO_MATCH")
print(f"=== TOTAL: {passed}/{total} ===")
if fails:
    print("FAILS:")
    for f in fails:
        print("  -", f)
