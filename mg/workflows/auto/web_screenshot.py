"""WebScreenshotWorkflow - 网页截图 (Playwright).

设计: 整个截图流程在子线程跑 (open + shoot + close 一次性完成),
避免主线程 playwright sync API "in asyncio loop" 冲突.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import sys
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class WebScreenshotInput(BaseModel):
    url: str = Field(description="目标 URL")
    output: str = Field(description="输出图片路径")
    width: int = Field(default=1280, description="视口宽")
    height: int = Field(default=720, description="视口高")
    full_page: bool = Field(default=True, description="是否截全页")
    wait_for: str = Field(default="", description="等待 selector 出现再截图")
    delay_sec: float = Field(default=1.0, description="goto 后等待秒数")


class WebScreenshotOutput(BaseModel):
    output: str
    size: int
    width: int
    height: int


class WebScreenshotWorkflow(BaseWorkflow):
    name = "web_screenshot"
    description = "网页截图 (Playwright headless)"
    version = "1.0.0"
    category = "auto"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def run_in_thread(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import threading as _th
            from pathlib import Path as _P
            result_box: dict = {}

            def _worker() -> None:
                import asyncio as _aio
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
                    browser = pw.chromium.launch(headless=True)
                    context = browser.new_context(
                        viewport={"width": inputs["width"], "height": inputs["height"]},
                    )
                    page = context.new_page()
                    page.goto(inputs["url"], wait_until="domcontentloaded", timeout=30000)
                    if inputs.get("wait_for"):
                        page.wait_for_selector(inputs["wait_for"], timeout=15000)
                    else:
                        import time as _t
                        _t.sleep(inputs.get("delay_sec", 1.0))
                    out_path = _P(inputs["output"])
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(out_path), full_page=inputs["full_page"])
                    size = out_path.stat().st_size
                    try:
                        browser.close(); pw.stop()
                    except Exception:
                        get_logger(__name__).debug("swallowed", exc_info=True)
                    result_box.update({
                        "output": str(out_path),
                        "size": size,
                        "width": inputs["width"],
                        "height": inputs["height"],
                    })
                except Exception as e:
                    result_box["error"] = OperatorError(
                        f"Web screenshot failed: {e}",
                        code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                        cause=e,
                    )

            th = _th.Thread(target=_worker, daemon=True)
            th.start(); th.join(timeout=60)
            if "error" in result_box:
                raise result_box["error"]
            return result_box

        return [WorkflowStep(name="run_in_thread", action=run_in_thread)]


__all__ = ["WebScreenshotWorkflow", "WebScreenshotInput", "WebScreenshotOutput"]
