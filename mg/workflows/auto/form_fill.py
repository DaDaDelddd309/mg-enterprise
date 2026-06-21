"""FormFillWorkflow - 自动填表 (Playwright).

设计: 整个填表流程在子线程跑 (open + fill + submit + close 一次性完成),
避免主线程 playwright sync API "in asyncio loop" 冲突.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import sys
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class FormField(BaseModel):
    selector: str = Field(description="CSS/XPath selector")
    value: str = Field(default="")
    action: str = Field(default="fill", description="fill/click/check/select")


class FormFillInput(BaseModel):
    url: str = Field(description="表单页 URL")
    fields: list[FormField] = Field(description="要填字段列表")
    submit_selector: str = Field(default="button[type='submit']")
    wait_after_sec: float = Field(default=1.0)


class FormFillOutput(BaseModel):
    fields_filled: int
    submitted: bool
    final_url: str


class FormFillWorkflow(BaseWorkflow):
    name = "form_fill"
    description = "自动填表 (Playwright)"
    version = "1.0.0"
    category = "auto"
    max_duration = 90.0

    def define_steps(self) -> list[WorkflowStep]:
        def run_in_thread(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import threading as _th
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
                    page = browser.new_page()
                    page.goto(inputs["url"], wait_until="domcontentloaded", timeout=30000)
                    filled = 0
                    for f in inputs["fields"]:
                        if isinstance(f, dict):
                            _action = f.get("action", "fill")
                            _sel = f.get("selector", "")
                            _val = f.get("value", "")
                        else:
                            _action = getattr(f, "action", "fill")
                            _sel = getattr(f, "selector", "")
                            _val = getattr(f, "value", "")
                        try:
                            if _action == "fill":
                                page.fill(_sel, _val, timeout=10000)
                            elif _action == "click":
                                page.click(_sel, timeout=10000)
                            elif _action == "check":
                                page.check(_sel, timeout=10000)
                            elif _action == "select":
                                page.select_option(_sel, _val, timeout=10000)
                            filled += 1
                        except Exception as e:
                            try:
                                browser.close(); pw.stop()
                            except Exception:
                                get_logger(__name__).debug("swallowed", exc_info=True)
                            result_box["error"] = OperatorError(
                                f"Field action failed: {_sel} = {_val!r}: {e}",
                                code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                                cause=e,
                            )
                            return
                    submitted = False
                    try:
                        if inputs.get("submit_selector"):
                            page.click(inputs["submit_selector"], timeout=10000)
                            submitted = True
                            import time as _t
                            _t.sleep(inputs.get("wait_after_sec", 1.0))
                            try:
                                page.wait_for_load_state("domcontentloaded", timeout=15000)
                            except Exception:
                                get_logger(__name__).debug("swallowed", exc_info=True)
                    except Exception:
                        get_logger(__name__).debug("swallowed", exc_info=True)
                    final_url = page.url
                    try:
                        browser.close(); pw.stop()
                    except Exception:
                        get_logger(__name__).debug("swallowed", exc_info=True)
                    result_box.update({
                        "fields_filled": filled,
                        "submitted": submitted,
                        "final_url": final_url,
                    })
                except Exception as e:
                    result_box["error"] = OperatorError(
                        f"Form fill failed: {e}",
                        code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                        cause=e,
                    )

            th = _th.Thread(target=_worker, daemon=True)
            th.start(); th.join(timeout=90)
            if "error" in result_box:
                raise result_box["error"]
            return result_box

        return [WorkflowStep(name="run_in_thread", action=run_in_thread)]


__all__ = ["FormFillWorkflow", "FormFillInput", "FormFillOutput", "FormField"]
