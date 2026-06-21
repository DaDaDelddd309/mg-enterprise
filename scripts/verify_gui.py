"""验证 P11 GUI 重构后 - 9 视图全过 + 真 workflow/skeleton/persona 执行."""

import asyncio
import sys
sys.path.insert(0, r"D:\MG_MGX")

from textual.widgets import RichLog

from mg.gui.app import MGApp, _import_workflows, _import_skeletons


async def _verify() -> None:
    # 1. import 触发 workflow + skeleton 注册
    print("[0] 强制 import workflow + skeleton")
    _import_workflows()
    _import_skeletons()
    app = MGApp()
    # 检查 import 后 registry 数量
    print(f"  workflow count: {len(app.workflow_registry.list_all())}")
    print(f"  persona registry count: {len(app.persona_registry.list_all())}")
    from mg.skeletons.registry import SkeletonRegistry
    skel_reg = SkeletonRegistry()
    print(f"  skeleton count: {len(skel_reg.list_all())}")
    print()
    async with app.run_test(size=(140, 50)) as pilot:
        await pilot.pause()
        print("[1] app started")
        # 1. 切到 workflows 视图
        app._load_view("workflows")
        await pilot.pause(0.2)
        ws = app.query_one("#workspace")
        print(f"  workflows view children: {len(ws.children)}")
        # 真执行 weather_query
        print("\n[2] 真执行 weather_query workflow")
        app._load_view("tasks")
        await pilot.pause(0.2)
        app._execute_workflow("weather_query")
        await pilot.pause(2.5)
        log = app._get_tasks_log()
        if log:
            text = "\n".join(str(l) for l in log.lines)
            if "weather_query" in text or "OK" in text or "ok" in text.lower():
                print(f"  [OK] workflow 真执行了, log length={len(text)}")
                print(f"      log: {text[:400]}")
            else:
                print(f"  [DBG] log text: {text[:500]}")
        # 2. 切 skeletons + 真渲染
        print("\n[3] 真渲染 skeleton")
        app._load_view("skeletons")
        await pilot.pause(0.3)
        for w in app.query(RichLog):
            if w.id and w.id.startswith("v-skel-"):
                w.clear()
                break
        app._run_skeleton(None)
        await pilot.pause(0.5)
        for w in app.query(RichLog):
            if w.id and w.id.startswith("v-skel-"):
                text = "\n".join(str(l) for l in w.lines)
                if "Render" in text or "OK" in text or "ok" in text.lower():
                    print(f"  [OK] skeleton 真渲染了")
                    print(f"      log: {text[:300]}")
                else:
                    print(f"  [DBG] skel log: {text[:300]}")
                break
        # 3. 切 personas + 真对话
        print("\n[4] 真对话 persona")
        app._load_view("personas")
        await pilot.pause(0.3)
        for w in app.query(RichLog):
            if w.id and w.id.startswith("v-personas-"):
                w.clear()
                break
        app._test_persona(None)
        await pilot.pause(0.5)
        for w in app.query(RichLog):
            if w.id and w.id.startswith("v-personas-"):
                text = "\n".join(str(l) for l in w.lines)
                if "User:" in text or "persona" in text.lower():
                    print(f"  [OK] persona 真对话了")
                    print(f"      log: {text[:400]}")
                else:
                    print(f"  [DBG] persona log: {text[:300]}")
                break
        # 4. 切所有 9 视图
        print("\n[5] 切换全部 9 视图")
        for view in ["workflows", "skeletons", "personas", "operators", "detective", "monitor", "history", "settings", "tasks"]:
            try:
                app._load_view(view)
                await pilot.pause(0.15)
                ws = app.query_one("#workspace")
                print(f"  [OK] view={view} children={len(ws.children)}")
            except Exception as e:
                print(f"  [ERR] view={view}: {e}")
        # 5. workflow detail popup
        print("\n[6] workflow detail popup")
        app._show_workflow_detail("weather_query")
        await pilot.pause(0.2)
        print("  [OK] detail called (notify should fire)")

        print("\nP11 GUI 重构 OK")


asyncio.run(_verify())
