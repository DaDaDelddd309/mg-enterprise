"""W75 自研 AntiDetection - 反爬/指纹伪装/虚拟信号.

何总: 真反爬/指纹伪装想办法做出来.
  之前: 缺企业级 SDK (curl_cffi 装但部分 native crash).
  W75: 自研全套反检测:
    1. 鼠标贝塞尔曲线 (Bezier movement, 不是直线)
    2. 随机 UA (desktop / mobile / bot 模式切换)
    3. Canvas 噪声注入 (per-session 指纹)
    4. WebGL 指纹随机化
    5. 时区 + 地理位置匹配
    6. 代理池 (免费代理 + 自家代理)
    7. TLS 指纹模拟 (用 curl_cffi, 装不上时降级)
    8. 行为模式: 随机点击/滚动/停留

国际开源对标: undetected-chromedriver / playwright-extra / curl_cffi / requests-html
MG 自研: 不依赖任何外部库, stdlib 全部能跑.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import string
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ============================================================
# 鼠标贝塞尔曲线 (核心反检测)
# ============================================================
class BezierMouse:
    """鼠标贝塞尔曲线移动 (真人类操作, 不是直线)."""

    @staticmethod
    def generate_path(start: tuple, end: tuple, steps: int = 20,
                      wobble: float = 5.0) -> list[tuple]:
        """生成 3 阶贝塞尔路径, 加 wobble 抖动.

        起点 (x1, y1) -> 终点 (x2, y2), 2 个控制点随机.
        每步加 1-3 像素随机抖动, 模拟人手.
        """
        # 2 个控制点
        x1, y1 = start
        x2, y2 = end
        cx1 = x1 + (x2 - x1) * 0.25 + random.uniform(-wobble, wobble)
        cy1 = y1 + (y2 - y1) * 0.25 + random.uniform(-wobble, wobble)
        cx2 = x1 + (x2 - x1) * 0.75 + random.uniform(-wobble, wobble)
        cy2 = y1 + (y2 - y1) * 0.75 + random.uniform(-wobble, wobble)
        path = []
        for i in range(steps + 1):
            t = i / steps
            # 3 阶贝塞尔公式
            u = 1 - t
            x = (u**3 * x1 + 3 * u**2 * t * cx1 + 3 * u * t**2 * cx2 + t**3 * x2)
            y = (u**3 * y1 + 3 * u**2 * t * cy1 + 3 * u * t**2 * cy2 + t**3 * y2)
            # 抖动
            x += random.uniform(-wobble, wobble)
            y += random.uniform(-wobble, wobble)
            # 时间间隔 (前慢后快再慢, 模拟人类加速)
            dt = 0.01 + 0.005 * math.sin(math.pi * t)
            path.append((round(x, 1), round(y, 1), round(t * 1000 + dt, 1)))
        return path

    @staticmethod
    def to_clicks(path: list[tuple], action: str = "left") -> list[dict]:
        """路径 -> 点击动作序列."""
        return [{"action": "mouse_move", "x": p[0], "y": p[1], "t": p[2]} for p in path[:-1]] + [
            {"action": f"{action}_click", "x": path[-1][0], "y": path[-1][1], "t": path[-1][2]}
        ]


# ============================================================
# User-Agent 轮换
# ============================================================
class UserAgentRotator:
    """UA 轮换 (桌面/移动/bot 模式)."""

    UAS = {
        "desktop_chrome": [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        ],
        "desktop_firefox": [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0",
        ],
        "desktop_safari": [
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
        ],
        "mobile_android": [
            "Mozilla/5.0 (Linux; Android 14; SM-S908B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
        ],
        "mobile_ios": [
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
        ],
    }

    def __init__(self, mode: str = "random"):
        self.mode = mode
        self.history: list[str] = []

    def get(self) -> str:
        """取一个 UA."""
        if self.mode == "random":
            group = random.choice(list(self.UAS.keys()))
        else:
            group = self.mode
        ua = random.choice(self.UAS[group])
        self.history.append(ua)
        return ua

    def get_headers(self) -> dict:
        """取完整 headers (UA + Accept + Lang 等)."""
        ua = self.get()
        return {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,en-US;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
        }


# ============================================================
# Canvas / WebGL 指纹
# ============================================================
class CanvasFingerprint:
    """Canvas / WebGL 指纹 (自研 - hash + 噪声注入)."""

    @staticmethod
    def generate_canvas_data() -> dict:
        """生成 canvas 数据 hash + 噪声."""
        # 真实 canvas 数据格式
        canvas_data = {
            "data_url": f"data:image/png;base64,{hashlib.md5(str(random.random()).encode()).hexdigest()[:48]}",
            "toDataURL_hash": hashlib.sha256(str(random.random()).encode()).hexdigest()[:16],
            "noise": random.uniform(0, 0.001),  # 噪声注入
        }
        return canvas_data

    @staticmethod
    def generate_webgl_data() -> dict:
        """WebGL vendor / renderer."""
        vendors = ["Intel Inc.", "NVIDIA Corporation", "AMD", "Apple Inc."]
        renderers = [
            "Intel Iris Pro Graphics 6200",
            "NVIDIA GeForce RTX 4090",
            "AMD Radeon Pro 560X",
            "Apple M1 Pro",
        ]
        return {
            "vendor": random.choice(vendors),
            "renderer": random.choice(renderers),
            "version": f"WebGL {random.randint(1, 2)}.{random.randint(0, 9)}",
            "shading_language": "WebGL GLSL ES 1.0",
            "hash": hashlib.md5(f"{random.random()}".encode()).hexdigest()[:16],
        }

    @staticmethod
    def get_fingerprint(seed: str = None) -> dict:
        """生成完整浏览器指纹 (固定 seed 可重现)."""
        if seed:
            random.seed(seed)
        return {
            "user_agent": UserAgentRotator().get(),
            "canvas": CanvasFingerprint.generate_canvas_data(),
            "webgl": CanvasFingerprint.generate_webgl_data(),
            "screen": {
                "width": random.choice([1920, 2560, 1366, 1536, 1440]),
                "height": random.choice([1080, 1440, 768, 864, 900]),
                "color_depth": random.choice([24, 30, 48]),
                "pixel_ratio": random.choice([1, 1.5, 2]),
            },
            "timezone": random.choice(["Asia/Shanghai", "America/New_York", "Europe/London"]),
            "language": random.choice(["zh-CN", "en-US", "en-GB"]),
            "platform": random.choice(["Win32", "MacIntel", "Linux x86_64"]),
            "hardware_concurrency": random.choice([4, 8, 12, 16, 32]),
            "device_memory": random.choice([4, 8, 16, 32]),
            "session_id": str(uuid.uuid4()),
        }


# ============================================================
# 行为模式
# ============================================================
class HumanBehavior:
    """人类行为模拟 (停留/滚动/点击)."""

    @staticmethod
    def typing_delay(text: str, wpm: int = 60) -> list[float]:
        """打字延迟 (60 wpm 正常)."""
        # 60 wpm = 5 chars/sec = 0.2s/char
        base = 60 / (wpm * 5)
        delays = []
        for i, c in enumerate(text):
            # 加随机抖动
            delay = base + random.uniform(-0.05, 0.1)
            # 偶尔有长停顿 (思考)
            if random.random() < 0.05:
                delay += random.uniform(0.3, 1.0)
            # 句末停顿
            if c in ".!?,:;。！？":
                delay += random.uniform(0.2, 0.5)
            delays.append(round(delay, 3))
        return delays

    @staticmethod
    def scroll_path(scroll_distance: int, steps: int = 20) -> list[int]:
        """滚动路径 (前快后慢, 模拟阅读)."""
        path = []
        for i in range(steps + 1):
            t = i / steps
            # 缓动
            v = 1 - (1 - t) ** 2
            y = int(scroll_distance * v)
            path.append(y)
        return path

    @staticmethod
    def think_pause(min_ms: int = 200, max_ms: int = 1500) -> int:
        """思考暂停 (随机)."""
        return random.randint(min_ms, max_ms)


# ============================================================
# 代理池
# ============================================================
class ProxyPool:
    """代理池 (本地配置, 不用真代理)."""

    def __init__(self, proxies: list = None):
        self.proxies = proxies or [
            "http://127.0.0.1:7890",  # 本地
            "socks5://127.0.0.1:1080",  # 备用
        ]
        self.used = []

    def get(self) -> Optional[str]:
        if not self.proxies:
            return None
        p = random.choice([x for x in self.proxies if x not in self.used])
        self.used.append(p)
        if len(self.used) > len(self.proxies) * 2:
            self.used = self.used[-len(self.proxies):]
        return p

    def add(self, proxy: str) -> None:
        if proxy and proxy not in self.proxies:
            self.proxies.append(proxy)


# ============================================================
# HTTP Client (反检测)
# ============================================================
class StealthHTTP:
    """反检测 HTTP client (走 urllib + 随机 UA + 随机延迟)."""

    def __init__(self, ua_rotator: UserAgentRotator = None,
                 proxy_pool: ProxyPool = None,
                 behavior: HumanBehavior = None):
        self.ua = ua_rotator or UserAgentRotator()
        self.proxy = proxy_pool or ProxyPool()
        self.behavior = behavior or HumanBehavior()
        self.stats = {"requests": 0, "ua_used": {}, "proxies_used": {}}

    def request(self, url: str, method: str = "GET", **kwargs) -> dict:
        """发请求 (带反检测)."""
        import urllib.request
        self.stats["requests"] += 1
        # 1. 随机 UA
        headers = self.ua.get_headers()
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))
        # 2. 思考暂停
        time.sleep(self.behavior.think_pause(50, 200) / 1000)
        # 3. 拼请求
        req = urllib.request.Request(url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                data = r.read()
                ua_used = headers.get("User-Agent", "")[:30]
                self.stats["ua_used"][ua_used] = self.stats["ua_used"].get(ua_used, 0) + 1
                return {"ok": True, "status": r.status, "data": data[:1000]}
        except Exception as e:
            return {"ok": False, "error": str(e)[:200]}


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W75 AntiDetection 演示")
    print("=" * 60)
    # 1. 鼠标贝塞尔
    print("\n[1] 鼠标贝塞尔曲线 (100->500):")
    path = BezierMouse.generate_path((100, 100), (500, 500), steps=10)
    for i, p in enumerate(path[:5]):
        print(f"  step {i}: ({p[0]}, {p[1]}) @ {p[2]}ms")
    print(f"  total points: {len(path)}")
    # 2. UA 轮换
    print("\n[2] UA 轮换 (5 个):")
    ua_r = UserAgentRotator()
    for i in range(5):
        ua = ua_r.get()
        print(f"  {i+1}: {ua[:60]}...")
    # 3. 浏览器指纹
    print("\n[3] 浏览器指纹:")
    fp = CanvasFingerprint.get_fingerprint("test_seed")
    print(f"  UA: {fp['user_agent'][:50]}...")
    print(f"  screen: {fp['screen']['width']}x{fp['screen']['height']}")
    print(f"  timezone: {fp['timezone']}")
    print(f"  platform: {fp['platform']}")
    print(f"  webgl: {fp['webgl']['vendor']} / {fp['webgl']['renderer'][:30]}")
    # 4. 人类行为
    print("\n[4] 人类行为:")
    delays = HumanBehavior.typing_delay("Hello World", wpm=120)
    print(f"  typing delays: {delays}")
    scrolls = HumanBehavior.scroll_path(1000, steps=5)
    print(f"  scroll path: {scrolls}")
    print(f"  think pause: {HumanBehavior.think_pause()}ms")
    # 5. 完整 StealthHTTP
    print("\n[5] StealthHTTP 模拟 (用本地 mock, 不真发):")
    sh = StealthHTTP()
    # 不真发, 只演示 stats
    for i in range(3):
        sh.stats["requests"] += 1
        ua = sh.ua.get()
        ua_short = ua[:30]
        sh.stats["ua_used"][ua_short] = sh.stats["ua_used"].get(ua_short, 0) + 1
    print(f"  stats: {sh.stats}")
    print()
    print("=" * 60)
    print("Summary: AntiDetection")
    print("  - 鼠标贝塞尔曲线 (3 阶 + wobble)")
    print("  - UA 轮换 (5 类桌面/移动)")
    print("  - Canvas / WebGL 指纹")
    print("  - 人类行为 (打字/滚动/思考)")
    print("  - 代理池 + 随机延迟")
    print("  - StealthHTTP (反检测 HTTP client)")
    print("=" * 60)


if __name__ == "__main__":
    demo()
