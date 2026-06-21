"""BrowserOperator - 浏览器操作员.

特性:
    - 支持本地 Chrome / Edge / Firefox (跨浏览器)
    - CDP (Chrome DevTools Protocol) 控制
    - 多 backend: playwright / selenium / raw CDP
    - 默认 backend: playwright (mavis MCP 工具已经有)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import shutil
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


class BrowserOperator(BaseOperator):
    """浏览器操作员.

    能力:
        - 导航: open / navigate / refresh / back / forward / close
        - DOM:   title / url / content / evaluate / click / fill / screenshot
        - 等待:  wait_for_selector / wait_for_url
    """

    name = "browser"
    description = "浏览器操作 (open/navigate/DOM/eval/screenshot)"
    version = "1.0.0"

    def __init__(self, backend: str = "auto") -> None:
        super().__init__()
        self.backend_name = backend
        self._backend: Any = None

    def _get_backend(self) -> Any:
        """懒加载 backend."""
        if self._backend is not None:
            return self._backend

        # auto: 优先 playwright
        if self.backend_name in ("auto", "playwright"):
            try:
                from playwright.sync_api import sync_playwright
                self._backend = _PlaywrightBackend()
                return self._backend
            except ImportError:
                if self.backend_name == "playwright":
                    raise OperatorError(
                        "playwright not installed. Run: pip install playwright && playwright install",
                        code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    )

        # fallback: 直接调浏览器
        if self.backend_name in ("auto", "subprocess"):
            self._backend = _SubprocessBackend()
            return self._backend

        raise OperatorError(
            f"Unknown backend: {self.backend_name}",
            code=ErrorCode.OPERATOR_UNSAFE_ACTION,
        )

    # ==========================================================
    # 公共 API
    # ==========================================================

    def open(
        self,
        url: str,
        browser: str = "chrome",
        headless: bool = False,
    ) -> OperatorResult:
        """打开 URL (返回 session/handle)."""
        if not url:
            raise OperatorError("url cannot be empty", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        if not url.startswith(("http://", "https://", "file://", "about:")):
            raise OperatorError(
                f"URL must start with http(s):// file:// or about: got {url!r}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        return self._get_backend().open(url, browser=browser, headless=headless)

    def navigate(self, session: Any, url: str) -> OperatorResult:
        """在已打开的 session 中导航."""
        if not url.startswith(("http://", "https://", "file://", "about:")):
            raise OperatorError(
                f"URL must start with http(s):// file:// or about: got {url!r}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        return self._get_backend().navigate(session, url)

    def close(self, session: Any) -> OperatorResult:
        """关闭 session."""
        return self._get_backend().close(session)

    def title(self, session: Any) -> OperatorResult:
        """获取页面标题."""
        return self._get_backend().title(session)

    def url(self, session: Any) -> OperatorResult:
        """获取当前 URL."""
        return self._get_backend().url(session)

    def evaluate(self, session: Any, js: str) -> OperatorResult:
        """执行 JS."""
        if not js:
            raise OperatorError("js cannot be empty", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        return self._get_backend().evaluate(session, js)

    def click(self, session: Any, selector: str) -> OperatorResult:
        """点击元素."""
        if not selector:
            raise OperatorError("selector cannot be empty", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        return self._get_backend().click(session, selector)

    def fill(self, session: Any, selector: str, value: str) -> OperatorResult:
        """填表单."""
        if not selector:
            raise OperatorError("selector cannot be empty", code=ErrorCode.OPERATOR_UNSAFE_ACTION)
        return self._get_backend().fill(session, selector, value)

    def screenshot(
        self,
        session: Any,
        path: Optional[str | Path] = None,
        full_page: bool = False,
    ) -> OperatorResult:
        """截图."""
        if path is None:
            path = Path.cwd() / f"outputs/screenshots/browser_{session.get('pid', 'x')}_{int(time.time())}.png"
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return self._get_backend().screenshot(session, path, full_page)

    def wait_for(
        self,
        session: Any,
        selector: Optional[str] = None,
        url_contains: Optional[str] = None,
        timeout: float = 30.0,
    ) -> OperatorResult:
        """等待元素/URL."""
        if not selector and not url_contains:
            raise OperatorError(
                "wait_for() requires selector or url_contains",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        return self._get_backend().wait_for(
            session, selector=selector, url_contains=url_contains, timeout=timeout,
        )

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: 错误 (浏览器必须显式 open)."""
        raise OperatorError(
            "BrowserOperator.execute() requires explicit open(url)",
            code=ErrorCode.OPERATOR_UNSAFE_ACTION,
        )


# ==========================================================
# Backend: Playwright
# ==========================================================

class _PlaywrightBackend:
    """playwright 后端 (推荐)."""

    def __init__(self) -> None:
        try:
            from playwright.sync_api import sync_playwright
            self._sync_playwright = sync_playwright
        except ImportError as e:
            raise OperatorError(
                "playwright not installed",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                cause=e,
            )

    def _ensure_started(self) -> None:
        if not hasattr(self, "_pw") or self._pw is None:
            self._pw = self._sync_playwright().start()

    def _browser_obj(self, browser: str, headless: bool) -> Any:
        self._ensure_started()
        name = browser.lower()
        if name in ("chrome", "chromium"):
            return self._pw.chromium.launch(headless=headless, channel="chrome")
        if name == "edge":
            return self._pw.chromium.launch(headless=headless, channel="msedge")
        if name == "firefox":
            return self._pw.firefox.launch(headless=headless)
        if name == "webkit":
            return self._pw.webkit.launch(headless=headless)
        return self._pw.chromium.launch(headless=headless)

    def open(self, url: str, browser: str, headless: bool) -> OperatorResult:
        try:
            b = self._browser_obj(browser, headless)
            ctx = b.new_context()
            page = ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            return OperatorResult(
                success=True,
                data={
                    "session": {
                        "type": "playwright",
                        "browser": b, "context": ctx, "page": page,
                        "url": url, "title": page.title(),
                    },
                    "url": url, "title": page.title(),
                },
                operator="browser",
            )
        except Exception as e:
            raise OperatorError(
                f"Browser open failed: {e}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    def navigate(self, session: Any, url: str) -> OperatorResult:
        page = session["page"]
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        return OperatorResult(
            success=True,
            data={"url": page.url, "title": page.title()},
            operator="browser",
        )

    def close(self, session: Any) -> OperatorResult:
        try:
            session["context"].close()
            session["browser"].close()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        return OperatorResult(
            success=True, data={"closed": True}, operator="browser",
        )

    def title(self, session: Any) -> OperatorResult:
        return OperatorResult(success=True, data={"title": session["page"].title()}, operator="browser")

    def url(self, session: Any) -> OperatorResult:
        return OperatorResult(success=True, data={"url": session["page"].url}, operator="browser")

    def evaluate(self, session: Any, js: str) -> OperatorResult:
        result = session["page"].evaluate(js)
        return OperatorResult(success=True, data={"result": result}, operator="browser")

    def click(self, session: Any, selector: str) -> OperatorResult:
        session["page"].click(selector, timeout=10000)
        return OperatorResult(success=True, data={"clicked": selector}, operator="browser")

    def fill(self, session: Any, selector: str, value: str) -> OperatorResult:
        session["page"].fill(selector, value, timeout=10000)
        return OperatorResult(success=True, data={"filled": selector, "value": value}, operator="browser")

    def screenshot(self, session: Any, path: Path, full_page: bool) -> OperatorResult:
        session["page"].screenshot(path=str(path), full_page=full_page)
        return OperatorResult(
            success=True,
            data={"path": path, "size": path.stat().st_size, "full_page": full_page},
            operator="browser",
        )

    def wait_for(
        self,
        session: Any,
        selector: Optional[str],
        url_contains: Optional[str],
        timeout: float,
    ) -> OperatorResult:
        page = session["page"]
        if selector:
            page.wait_for_selector(selector, timeout=timeout * 1000)
        if url_contains:
            page.wait_for_url(f"**{url_contains}**", timeout=timeout * 1000)
        return OperatorResult(
            success=True,
            data={"selector": selector, "url_contains": url_contains, "found": True},
            operator="browser",
        )


# ==========================================================
# Backend: Subprocess (降级, 不需要 playwright)
# ==========================================================

class _SubprocessBackend:
    """降级: 直接调 chrome/chromium 打开 URL, 不支持 DOM.

    只支持: open / navigate / title / url / screenshot (全屏)
    其他方法 (click/fill/evaluate/wait_for) 抛 NotImplementedError
    """

    def open(self, url: str, browser: str, headless: bool) -> OperatorResult:
        if headless:
            raise OperatorError(
                "headless=True requires playwright backend",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )
        exe = self._find_browser(browser)
        if not exe:
            raise OperatorError(
                f"Browser {browser!r} not found in PATH",
                code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
            )
        # 异步启动 (不阻塞)
        proc = subprocess.Popen(
            [exe, url, "--new-window"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return OperatorResult(
            success=True,
            data={
                "session": {"type": "subprocess", "pid": proc.pid, "url": url, "exe": exe},
                "url": url, "pid": proc.pid,
            },
            operator="browser",
        )

    def _find_browser(self, browser: str) -> Optional[str]:
        name = browser.lower()
        # 标准 PATH
        for candidate in (
            {"chrome": ["chrome", "chrome.exe", "google-chrome", "google-chrome.exe"]}.get(name, []),
            {"edge": ["msedge", "msedge.exe"]}.get(name, []),
            {"firefox": ["firefox", "firefox.exe"]}.get(name, []),
        ):
            for c in candidate:
                found = shutil.which(c)
                if found:
                    return found
        # Windows 常见安装路径 fallback
        if name in ("chrome", "edge") and hasattr(shutil, "which"):
            candidates_win = [
                Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
                Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
            ]
            for c in candidates_win:
                if c.exists():
                    return str(c)
        return None

    def navigate(self, session: Any, url: str) -> OperatorResult:
        # subprocess 模式不能 navigate, 提示用户用 playwright
        raise OperatorError(
            "subprocess backend doesn't support navigate(). Use backend='playwright'",
            code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
        )

    def close(self, session: Any) -> OperatorResult:
        try:
            import psutil
            p = psutil.Process(session["pid"])
            p.terminate()
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        return OperatorResult(success=True, data={"closed": True}, operator="browser")

    def title(self, session: Any) -> OperatorResult:
        raise OperatorError("subprocess backend doesn't support title()", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)

    def url(self, session: Any) -> OperatorResult:
        return OperatorResult(success=True, data={"url": session["url"]}, operator="browser")

    def evaluate(self, session: Any, js: str) -> OperatorResult:
        raise OperatorError("subprocess backend doesn't support evaluate()", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)

    def click(self, session: Any, selector: str) -> OperatorResult:
        raise OperatorError("subprocess backend doesn't support click()", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)

    def fill(self, session: Any, selector: str, value: str) -> OperatorResult:
        raise OperatorError("subprocess backend doesn't support fill()", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)

    def screenshot(self, session: Any, path: Path, full_page: bool) -> OperatorResult:
        # subprocess 模式无法截特定页面, 让用户改用 pyautogui 截全屏
        raise OperatorError(
            "subprocess backend doesn't support screenshot(). Use ScreenOperator for full screen",
            code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
        )

    def wait_for(self, session: Any, selector: Optional[str], url_contains: Optional[str], timeout: float) -> OperatorResult:
        raise OperatorError("subprocess backend doesn't support wait_for()", code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED)


# ==========================================================
# 时间导入 (放这里避免循环)
# ==========================================================

import time  # noqa: E402

__all__ = ["BrowserOperator"]
