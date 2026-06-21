"""LoginWorkflow - 自动登录 (stealth + cookies).

设计: 由于 playwright sync API 在主线程报 "in asyncio loop" 错
(playwright 安装后改了 WindowsProactorEventLoopPolicy + 其他 workflow 可能残留 loop),
整个 login 流程在子线程跑, 一次性完成 open + fill + submit + save + close.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import sys
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class LoginInput(BaseModel):
    url: str = Field(description="登录页 URL")
    username_selector: str = Field(default="input[name='username']")
    password_selector: str = Field(default="input[name='password']")
    submit_selector: str = Field(default="button[type='submit']")
    username: str = Field(default="")
    password: str = Field(default="")
    cookies_save_path: str = Field(default="")
    success_indicator: str = Field(default="", description="URL 或 selector 判定登录成功")
    stealth: bool = Field(default=False, description="stealth 反检测")


class LoginOutput(BaseModel):
    final_url: str
    success: bool
    cookies_saved: int
    duration_ms: float


class LoginWorkflow(BaseWorkflow):
    name = "login"
    description = "自动登录 (Playwright + stealth)"
    version = "1.0.0"
    category = "auto"
    max_duration = 90.0

    def define_steps(self) -> list[WorkflowStep]:
        def run_in_thread(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import threading as _th
            result_box: dict = {}

            def _worker() -> None:
                import asyncio as _aio
                # 重置 policy + 清掉 running loop
                try:
                    _aio.set_event_loop_policy(_aio.DefaultEventLoopPolicy())
                except Exception:
                    get_logger(__name__).debug("swallowed", exc_info=True)
                try:
                    _aio.set_event_loop(None)
                except Exception:
                    get_logger(__name__).debug("swallowed", exc_info=True)
                try:
                    from playwright.sync_api import sync_playwright
                    pw = sync_playwright().start()
                    launch_kwargs = {"headless": True}
                    if inputs.get("stealth"):
                        launch_kwargs["args"] = [
                            "--disable-blink-features=AutomationControlled",
                            "--no-sandbox",
                        ]
                    browser = pw.chromium.launch(**launch_kwargs)
                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                   "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    )
                    if inputs.get("stealth"):
                        context.add_init_script(
                            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                        )
                    page = context.new_page()
                    page.goto(inputs["url"], wait_until="domcontentloaded", timeout=30000)
                    # fill
                    try:
                        page.fill(inputs["username_selector"], inputs["username"], timeout=10000)
                        page.fill(inputs["password_selector"], inputs["password"], timeout=10000)
                    except Exception as e:
                        try:
                            browser.close(); pw.stop()
                        except Exception:
                            get_logger(__name__).debug("swallowed", exc_info=True)
                        result_box["error"] = OperatorError(
                            f"Fill credentials failed: {e}",
                            code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                            cause=e,
                        )
                        return
                    # submit
                    try:
                        page.click(inputs["submit_selector"], timeout=10000)
                    except Exception as e:
                        try:
                            browser.close(); pw.stop()
                        except Exception:
                            get_logger(__name__).debug("swallowed", exc_info=True)
                        result_box["error"] = OperatorError(
                            f"Submit failed: {e}",
                            code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                            cause=e,
                        )
                        return
                    import time as _t
                    _t.sleep(2)
                    try:
                        page.wait_for_load_state("domcontentloaded", timeout=15000)
                    except Exception:
                        get_logger(__name__).debug("swallowed", exc_info=True)
                    final_url = page.url
                    success = True
                    if inputs.get("success_indicator") and inputs["success_indicator"] not in final_url:
                        success = False
                    # save cookies
                    save_path = inputs.get("cookies_save_path", "")
                    cookies_saved = 0
                    if save_path:
                        try:
                            import json
                            from pathlib import Path
                            p = Path(save_path)
                            p.parent.mkdir(parents=True, exist_ok=True)
                            cookies = context.cookies()
                            p.write_text(json.dumps(cookies, ensure_ascii=False, indent=2), encoding="utf-8")
                            cookies_saved = len(cookies)
                        except Exception:
                            get_logger(__name__).debug("swallowed", exc_info=True)
                    try:
                        browser.close(); pw.stop()
                    except Exception:
                        get_logger(__name__).debug("swallowed", exc_info=True)
                    result_box.update({
                        "final_url": final_url,
                        "success": success,
                        "cookies_saved": cookies_saved,
                    })
                except Exception as e:
                    result_box["error"] = OperatorError(
                        f"Login flow failed: {e}",
                        code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                        cause=e,
                    )

            th = _th.Thread(target=_worker, daemon=True)
            th.start(); th.join(timeout=60)
            if "error" in result_box:
                raise result_box["error"]
            return result_box

        def format_output(
            ctx: WorkflowContext,
            run_in_thread: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "final_url": run_in_thread.get("final_url", ""),
                "success": run_in_thread.get("success", False),
                "cookies_saved": run_in_thread.get("cookies_saved", 0),
                "duration_ms": ctx.outputs.get("run_in_thread", {}).get("duration_ms", 0),
            }

        return [
            WorkflowStep(name="run_in_thread", action=run_in_thread),
            WorkflowStep(name="format_output", action=format_output, depends_on=["run_in_thread"]),
        ]


__all__ = ["LoginWorkflow", "LoginInput", "LoginOutput"]
