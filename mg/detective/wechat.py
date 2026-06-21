"""WechatStealth - 微信公众号专项隐身.

行为模拟 (反检测):
    - 模拟真人阅读 (2-5 分钟 + 随机滚动)
    - 偶尔点赞 (30% 概率)
    - 痕迹清理 (清 cookies / localStorage)
    - 随机停留时间
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import random
import time
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger
from mg.detective.base import (
    BaseDetective, StealthProfile, StealthLevel,
)
from mg.detective.virtual_signal import VirtualSignalSimulator

_log = get_logger(__name__)


class WechatStealth(BaseDetective):
    """微信专项隐身."""

    name = "wechat_stealth"
    description = "微信公众号隐身阅读 (真人模拟)"
    version = "1.0.0"
    stealth_level = StealthLevel.DEEP

    def __init__(self, profile: Optional[StealthProfile] = None) -> None:
        super().__init__(profile)
        self.signal = VirtualSignalSimulator()

    def execute(self, inputs: dict[str, Any]) -> dict[str, Any]:
        """主入口: 模拟阅读."""
        page = inputs.get("page")
        if not page:
            raise OperatorError("page required (Playwright page)", code=ErrorCode.WORKFLOW_INVALID_INPUT)
        action = inputs.get("action", "read")
        if action == "read":
            return self.simulate_reading(page, **inputs)
        elif action == "like":
            return self.simulate_like(page)
        elif action == "cleanup":
            return self.cleanup_traces(page)
        else:
            raise OperatorError(
                f"Unknown action: {action!r}. Use read/like/cleanup",
                code=ErrorCode.WORKFLOW_INVALID_INPUT,
            )

    def simulate_reading(
        self,
        page: Any,
        min_sec: float = 120.0,
        max_sec: float = 300.0,
        scroll_count: int = 8,
    ) -> dict[str, Any]:
        """模拟真人阅读.

        Args:
            page: Playwright page
            min_sec: 最少阅读时间 (秒)
            max_sec: 最长阅读时间 (秒)
            scroll_count: 滚动次数
        """
        duration = random.uniform(min_sec, max_sec)
        start = time.time()
        actions_done: list[str] = []
        # 随机滚动
        for i in range(scroll_count):
            # 计算滚动量
            scroll_y = random.randint(200, 800)
            # 生成滚动路径
            track = self.signal.scroll_path(scroll_y, duration=random.uniform(0.5, 1.5))
            for delta, t in track:
                try:
                    page.mouse.wheel(0, delta)
                except Exception:
                    get_logger(__name__).debug("swallowed", exc_info=True)
                time.sleep(0.05)
            # 偶尔停顿读
            pause = self.signal.scroll_pause()
            time.sleep(pause)
            actions_done.append(f"scroll_{i}_y={scroll_y}_pause={pause:.1f}s")
            # 30% 概率点赞
            if random.random() < 0.3:
                self._random_like(page)
                actions_done.append(f"like_{i}")
        # 偶尔停留看完
        tail_pause = random.uniform(2, 8)
        time.sleep(tail_pause)
        actions_done.append(f"tail_pause={tail_pause:.1f}s")
        elapsed = time.time() - start
        return {
            "duration_sec": elapsed,
            "target_duration_sec": duration,
            "actions": actions_done,
            "scroll_count": scroll_count,
            "like_count": sum(1 for a in actions_done if a.startswith("like_")),
        }

    def simulate_like(self, page: Any) -> dict[str, Any]:
        """随机点赞 (30% 概率, 模拟真人)."""
        if random.random() > 0.3:
            return {"liked": False, "reason": "random_skip"}
        # 找点赞按钮 (模拟)
        try:
            # 微信点赞按钮通常是 #js_like
            like_btn = page.query_selector("#js_like, .like_btn, [data-action='like']")
            if like_btn:
                like_btn.click()
                return {"liked": True, "method": "selector"}
        except Exception:
            get_logger(__name__).debug("swallowed", exc_info=True)
        return {"liked": False, "reason": "button_not_found"}

    def _random_like(self, page: Any) -> None:
        """内部: 随机点赞 (静默)."""
        self.simulate_like(page)

    def cleanup_traces(self, page: Any) -> dict[str, Any]:
        """清理痕迹 (cookies / localStorage / sessionStorage)."""
        cleaned: dict[str, int] = {}
        try:
            # 清 cookies
            context = page.context
            cookies = context.cookies()
            context.clear_cookies()
            cleaned["cookies"] = len(cookies)
        except Exception:
            cleaned["cookies"] = 0
        try:
            # 清 localStorage
            page.evaluate("() => localStorage.clear()")
            cleaned["localStorage"] = 1
        except Exception:
            cleaned["localStorage"] = 0
        try:
            # 清 sessionStorage
            page.evaluate("() => sessionStorage.clear()")
            cleaned["sessionStorage"] = 1
        except Exception:
            cleaned["sessionStorage"] = 0
        return cleaned


__all__ = ["WechatStealth"]
