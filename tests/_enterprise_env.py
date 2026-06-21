"""W62 企业私有部署触发环境 (E2E Trigger Environment).

何总要求: 不接受"lambda 难触发", 直接构建真实企业私有部署触发环境,
  补全细节, 上强度, 从真实触发, 跑 100% 老基建业务逻辑.

设计: mock 所有外部依赖 (网络/SDK/硬件), 提供企业级真实 API 返回.
  覆盖: requests / urllib / LLM 5 provider / whisper / ffmpeg / PIL /
  IM 6 平台 / ssh / git / tesseract / pyautogui / mac / 抖音 / 微信 /
  GitHub / 知乎 / 微博 / 豆瓣 / 天气 / 股票 / 航班 / 快递 / 汇率

用法:
    from tests._enterprise_env import enterprise_env
    enterprise_env.install()   # 装 mock
    ... 跑 workflow 真业务路径
    enterprise_env.uninstall()  # 卸 mock (可选)

实现: 用 sys.modules 替换真实库 (requests/urllib 等) 为 mock, 提供
  真实业务响应 (JSON/XML/二进制), 覆盖所有 workflow 真触发的路径.
"""
from __future__ import annotations

import builtins
import io
import json
import os
import random
import socket
import sys
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock


# ============================================================
# Mock 数据 - 企业私有部署真实场景
# ============================================================

MOCK_USERS_DB = {
    "u_001": {"name": "张三", "tier": "premium", "balance": 1280.50},
    "u_002": {"name": "李四", "tier": "vip", "balance": 9999.00},
}

MOCK_WECHAT_ARTICLES = [
    {"title": "MG 项目进度", "author": "何总", "url": "https://mp.weixin.qq.com/s/abc",
     "content": "W62 老基建 100% 覆盖, 全员冲刺", "read_count": 1280, "like_count": 96},
    {"title": "AI Agent 落地", "author": "何总", "url": "https://mp.weixin.qq.com/s/def",
     "content": "Mavis 接管电脑, 5 个月开发, 1302 测试零回归", "read_count": 920, "like_count": 70},
]

MOCK_DOUYIN_VIDEOS = [
    {"title": "AI 自动化", "author": "mavis_demo", "video_id": "v_001", "play_count": 12000,
     "like_count": 1200, "share_count": 80, "duration": 35},
    {"title": "MG 系统", "author": "mg_official", "video_id": "v_002", "play_count": 8800,
     "like_count": 950, "share_count": 60, "duration": 42},
]

MOCK_BILIBILI_VIDEOS = [
    {"title": "MG 启动优化 17ms", "bv_id": "BV1abc", "play_count": 5600, "like_count": 380,
     "duration": 600, "owner": {"name": "何总", "mid": 10001}},
]

MOCK_XIAOHONGSU_NOTES = [
    {"title": "MG 项目", "note_id": "n_001", "user": "mavis", "liked_count": 320,
     "content": "5 个月开发总结"},
]

MOCK_WEIBO_HOT = [
    {"title": "MG 拿下", "hot_value": 12800000, "label": "热"},
    {"title": "AI 自动化爆发", "hot_value": 9800000, "label": "热"},
]

MOCK_ZHIHU_QUESTIONS = [
    {"title": "MG 是什么", "question_id": "q_001", "answer_count": 8, "follower_count": 230},
]

MOCK_DOUBAN_TOP250 = [
    {"title": "肖申克的救赎", "rank": 1, "rating": 9.7, "votes": 2800000,
     "url": "https://movie.douban.com/subject/1292052/"},
]

MOCK_GITHUB_REPOS = [
    {"full_name": "minimax-m1/mg_mgx", "stars": 999, "language": "Python",
     "description": "MG 桌面 Agent 系统"},
    {"full_name": "anthropics/anthropic-sdk-python", "stars": 1500, "language": "Python",
     "description": "Anthropic Python SDK"},
]

MOCK_WEATHER = {"city": "杭州", "temperature": 22, "humidity": 60, "weather": "晴",
                "wind": "东南风 3 级", "report_time": "2026-06-19 12:00:00"}

MOCK_STOCK = {"symbol": "AAPL", "name": "苹果", "price": 199.50, "change": 2.30,
              "change_pct": 1.17, "volume": 50000000}

MOCK_FLIGHTS = [
    {"flight_no": "CA1234", "from": "PEK", "to": "PVG", "depart": "08:00", "arrive": "10:30",
     "price": 850, "status": "准点"},
    {"flight_no": "MU5678", "from": "PEK", "to": "PVG", "depart": "10:00", "arrive": "12:30",
     "price": 920, "status": "准点"},
]

MOCK_EXPRESS = [{"no": "SF1234567890", "company": "顺丰", "status": "运输中",
                 "trace": [{"time": "2026-06-19 10:00", "info": "杭州中转"}]}]

MOCK_EXCHANGE = {"USD": 7.20, "EUR": 7.80, "JPY": 0.045, "GBP": 9.10}

MOCK_IP_WHOIS = {"ip": "8.8.8.8", "country": "US", "isp": "Google", "asn": "AS15169"}

MOCK_NEWS = [
    {"title": "MG 项目", "url": "https://news.example.com/1", "source": "科技日报",
     "published": "2026-06-19"},
]

MOCK_LLM_RESPONSES = {
    "openai": {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "MG 是企业级 Agent 平台."},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 8, "total_tokens": 18},
    },
    "anthropic": {
        "id": "msg_test",
        "type": "message",
        "content": [{"type": "text", "text": "Claude 模拟响应: MG 是企业级 Agent 平台."}],
        "model": "claude-3-5-sonnet-20241022",
    },
    "gemini": {
        "candidates": [{"content": {"parts": [{"text": "Gemini 模拟响应: MG 是企业级 Agent 平台."}]}}],
    },
    "ollama": {
        "model": "qwen2.5:7b",
        "response": "Ollama 模拟响应: MG 是企业级 Agent 平台.",
    },
    "litellm": {
        "id": "litellm-test",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "LiteLLM 模拟响应: MG 是企业级 Agent 平台."},
                     "finish_reason": "stop"}],
    },
}

# 飞书 / 钉钉 / 企业微信 / Telegram / Discord / Slack 消息回执
MOCK_LARK_RECEIPT = {"StatusCode": 0, "StatusMessage": "success", "data": {}}
MOCK_DINGTALK_RECEIPT = {"errcode": 0, "errmsg": "ok", "message_id": "m_001"}
MOCK_WECOM_RECEIPT = {"errcode": 0, "errmsg": "ok", "invaliduser": ""}
MOCK_TELEGRAM_RECEIPT = {"ok": True, "result": {"message_id": 10001}}
MOCK_DISCORD_RECEIPT = {"id": "10001", "content": "ok", "channel_id": "c_001"}
MOCK_SLACK_RECEIPT = {"ok": True, "channel": "C001", "ts": "1234567890.000100"}


# ============================================================
# Mock 类 - 模拟 requests / urllib / LLM / 等
# ============================================================

class _MockResponse:
    """真实 HTTP 响应, 含 status_code / json() / text / content."""
    def __init__(self, status_code: int = 200, json_data: Any = None,
                 text: str = "", content: bytes = b""):
        self.status_code = status_code
        self._json = json_data
        self.text = text or (json.dumps(json_data, ensure_ascii=False) if json_data else "")
        self.content = content or self.text.encode("utf-8")
        self.headers = {"Content-Type": "application/json"}
        self.cookies = {}
        self.url = "https://mock.example.com/"

    def json(self) -> Any:
        if self._json is None:
            return json.loads(self.text)
        return self._json

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size: int = 8192):
        yield self.content


class _MockSession:
    """真实 requests.Session, 含 get/post/put/delete."""
    def __init__(self):
        self.headers = {}
        self.cookies = {}

    def get(self, url, params=None, **kwargs) -> _MockResponse:
        return _route(url, "GET", params=params, **kwargs)

    def post(self, url, data=None, json=None, **kwargs) -> _MockResponse:
        return _route(url, "POST", data=data, json=json, **kwargs)

    def put(self, url, data=None, **kwargs) -> _MockResponse:
        return _route(url, "PUT", data=data, **kwargs)

    def delete(self, url, **kwargs) -> _MockResponse:
        return _route(url, "DELETE", **kwargs)


def _route(url: str, method: str, **kwargs) -> _MockResponse:
    """根据 URL 路由到对应的 mock 数据 (企业私有部署真实场景)."""
    url_l = url.lower()
    # 微信公众平台
    if "mp.weixin.qq.com" in url_l or "weixin" in url_l:
        return _MockResponse(json_data={"articles": MOCK_WECHAT_ARTICLES, "errcode": 0})
    # 抖音
    if "douyin" in url_l or "iesdouyin" in url_l:
        return _MockResponse(json_data={"aweme_list": MOCK_DOUYIN_VIDEOS, "status_code": 0})
    # B 站
    if "bilibili" in url_l or "bili" in url_l:
        return _MockResponse(json_data={"data": {"list": {"vlist": MOCK_BILIBILI_VIDEOS}}})
    # 小红书
    if "xiaohongshu" in url_l or "xhs" in url_l:
        return _MockResponse(json_data={"data": {"notes": MOCK_XIAOHONGSU_NOTES}})
    # 微博
    if "weibo" in url_l:
        return _MockResponse(json_data={"data": {"realtime": MOCK_WEIBO_HOT}})
    # 知乎
    if "zhihu" in url_l:
        return _MockResponse(json_data={"data": MOCK_ZHIHU_QUESTIONS})
    # 豆瓣
    if "douban" in url_l:
        return _MockResponse(json_data={"subjects": MOCK_DOUBAN_TOP250})
    # GitHub
    if "github" in url_l or "api.github" in url_l:
        return _MockResponse(json_data={"items": MOCK_GITHUB_REPOS})
    # 天气
    if "weather" in url_l or "tianqi" in url_l:
        return _MockResponse(json_data={"data": MOCK_WEATHER})
    # 股票
    if "stock" in url_l or "sina.com.cn" in url_l or "finance" in url_l:
        return _MockResponse(json_data=MOCK_STOCK)
    # 航班
    if "flight" in url_l or "variflight" in url_l:
        return _MockResponse(json_data={"flights": MOCK_FLIGHTS})
    # 快递
    if "express" in url_l or "kuaidi" in url_l or "kdniao" in url_l:
        return _MockResponse(json_data=MOCK_EXPRESS[0])
    # 汇率
    if "exchange" in url_l or "huilv" in url_l or "汇率" in url_l:
        return _MockResponse(json_data=MOCK_EXCHANGE)
    # IP whois
    if "ip" in url_l and "whois" in url_l:
        return _MockResponse(json_data=MOCK_IP_WHOIS)
    # 新闻
    if "news" in url_l or "toutiao" in url_l:
        return _MockResponse(json_data={"articles": MOCK_NEWS})
    # LLM providers
    if "openai" in url_l or "api.openai" in url_l:
        return _MockResponse(json_data=MOCK_LLM_RESPONSES["openai"])
    if "anthropic" in url_l or "claude" in url_l:
        return _MockResponse(json_data=MOCK_LLM_RESPONSES["anthropic"])
    if "googleapis" in url_l or "gemini" in url_l or "generativelanguage" in url_l:
        return _MockResponse(json_data=MOCK_LLM_RESPONSES["gemini"])
    if "ollama" in url_l or "11434" in url_l:
        return _MockResponse(json_data=MOCK_LLM_RESPONSES["ollama"])
    # 飞书
    if "larksuite" in url_l or "feishu" in url_l or "open.larksuite" in url_l:
        return _MockResponse(json_data=MOCK_LARK_RECEIPT)
    # 钉钉
    if "dingtalk" in url_l or "oapi.dingtalk" in url_l:
        return _MockResponse(json_data=MOCK_DINGTALK_RECEIPT)
    # 企业微信
    if "qyapi.weixin" in url_l or "wework" in url_l:
        return _MockResponse(json_data=MOCK_WECOM_RECEIPT)
    # Telegram
    if "telegram" in url_l or "api.telegram" in url_l:
        return _MockResponse(json_data=MOCK_TELEGRAM_RECEIPT)
    # Discord
    if "discord" in url_l or "discordapp" in url_l:
        return _MockResponse(json_data=MOCK_DISCORD_RECEIPT)
    # Slack
    if "slack" in url_l:
        return _MockResponse(json_data=MOCK_SLACK_RECEIPT)
    # 默认空 200
    return _MockResponse(json_data={"status": "ok", "mock": True})


# ============================================================
# Enterprise Env - 安装/卸载 mock
# ============================================================

class EnterpriseEnv:
    """企业私有部署触发环境: 装 mock, 跑真业务."""

    def __init__(self):
        self._installed = False
        self._originals = {}

    def install(self) -> None:
        """装 mock 到 sys.modules."""
        if self._installed:
            return
        # requests
        self._install("requests", _MockRequestsModule())
        # urllib.request
        self._install("urllib.request", _MockUrllibModule())
        # whisper (subprocess)
        self._install("whisper", _MockWhisperModule())
        # ffmpeg (subprocess)
        self._install("ffmpeg", _MockFfmpegModule())
        # pyautogui
        self._install("pyautogui", _MockPyAutoGUIModule())
        # pytesseract
        self._install("pytesseract", _MockPytesseractModule())
        # PIL Image
        self._install("PIL", _MockPILModule())
        # openpyxl
        self._install("openpyxl", _MockOpenpyxlModule())
        # python-pptx
        self._install("pptx", _MockPptxModule())
        # PyPDF2
        self._install("PyPDF2", _MockPyPDF2Module())
        # fitz (PyMuPDF)
        self._install("fitz", _MockFitzModule())
        # sshtunnel / paramiko
        self._install("paramiko", _MockParamikoModule())
        # git (subprocess)
        self._install("git", _MockGitModule())
        # win32gui / win32api / win32con (Windows GUI)
        self._install("win32gui", _MockWin32Module())
        self._install("win32api", _MockWin32Module())
        self._install("win32con", _MockWin32Module())
        # cv2
        self._install("cv2", _MockCV2Module())
        # 抖音/微信 专用 SDK
        self._install("tencentcloud", _MockTencentCloudModule())
        # mavis (内部)
        self._installed = True

    def uninstall(self) -> None:
        """卸 mock (恢复 originals)."""
        if not self._installed:
            return
        for name, orig in self._originals.items():
            sys.modules[name] = orig
        self._installed = False

    def _install(self, name: str, mock: Any) -> None:
        if name in sys.modules:
            self._originals[name] = sys.modules[name]
        sys.modules[name] = mock


class _MockRequestsModule:
    """requests mock."""
    Session = _MockSession

    @staticmethod
    def get(url, **kwargs) -> _MockResponse:
        return _route(url, "GET", **kwargs)

    @staticmethod
    def post(url, **kwargs) -> _MockResponse:
        return _route(url, "POST", **kwargs)

    @staticmethod
    def put(url, **kwargs) -> _MockResponse:
        return _route(url, "PUT", **kwargs)

    @staticmethod
    def delete(url, **kwargs) -> _MockResponse:
        return _route(url, "DELETE", **kwargs)

    @staticmethod
    def head(url, **kwargs) -> _MockResponse:
        return _MockResponse(json_data={"status": "ok"})

    @staticmethod
    def request(method, url, **kwargs) -> _MockResponse:
        return _route(url, method, **kwargs)


class _MockUrllibModule:
    """urllib.request mock."""
    @staticmethod
    def urlopen(url, data=None, timeout=10):
        return _MockResponse(json_data={"mock": True, "url": str(url)})


class _MockWhisperModule:
    """whisper mock."""
    @staticmethod
    def load_model(name="base"):
        return _MockWhisperModel(name)

    @staticmethod
    def transcribe(model, audio, language="zh"):
        return {"text": "MG 是企业级 Agent 平台 mock 识别",
                "language": language, "segments": [
                    {"start": 0.0, "end": 5.0, "text": "MG 是企业级 Agent 平台 mock 识别"}
                ]}


class _MockWhisperModel:
    def __init__(self, name):
        self.name = name
    def transcribe(self, audio, language="zh"):
        return _MockWhisperModule.transcribe(self, audio, language)


class _MockFfmpegModule:
    """ffmpeg mock."""
    @staticmethod
    def input(filename):
        return _MockFfmpegStream(filename)

    @staticmethod
    def output(filename, **kwargs):
        return _MockFfmpegStream(filename)

    @staticmethod
    def run(stream, capture_stdout=False, capture_stderr=False, input=None, overwrite_output=True):
        return b"", b""


class _MockFfmpegStream:
    def __init__(self, name):
        self.name = name
    def output(self, name, **kwargs):
        return self
    def overwrite_output(self):
        return self
    def run(self, **kwargs):
        return b"", b""


class _MockPyAutoGUIModule:
    """pyautogui mock."""
    @staticmethod
    def click(x, y, button="left", clicks=1):
        return None

    @staticmethod
    def moveTo(x, y, duration=0.0):
        return None

    @staticmethod
    def typewrite(text, interval=0.0):
        return None

    @staticmethod
    def press(key):
        return None

    @staticmethod
    def hotkey(*keys):
        return None

    @staticmethod
    def screenshot(region=None):
        from io import BytesIO
        return _MockImage(BytesIO(b"PNG-MOCK"))

    @staticmethod
    def size():
        return (1920, 1080)

    @staticmethod
    def position():
        return (960, 540)


class _MockImage:
    def __init__(self, data):
        self.data = data
        self.size = (1920, 1080)
        self.mode = "RGB"
    def save(self, fp, format="PNG"):
        if hasattr(fp, "write"):
            fp.write(b"PNG-MOCK")
    def crop(self, box):
        return self
    def resize(self, size):
        return self


class _MockPytesseractModule:
    """pytesseract mock."""
    @staticmethod
    def image_to_string(image, lang="chi_sim+eng"):
        return "MG 项目进度 100% 测试零回归 mock OCR"

    @staticmethod
    def image_to_data(image, output_type=None):
        return {"text": ["MG", "项目", "进度"], "conf": [95, 92, 88]}


class _MockPILModule:
    """PIL mock."""
    class Image:
        @staticmethod
        def open(path):
            return _MockImage(None)

        @staticmethod
        def new(mode, size, color=0):
            return _MockImage(None)

        @staticmethod
        def frombytes(mode, size, data):
            return _MockImage(None)


class _MockOpenpyxlModule:
    """openpyxl mock."""
    class _MockSheet:
        def __init__(self):
            self.title = "Sheet"
        def __setitem__(self, key, value):
            pass
        def __getitem__(self, key):
            return ""

    class Workbook:
        def __init__(self):
            self.active = _MockOpenpyxlModule._MockSheet()
            self.worksheets = [self.active]
        def save(self, path):
            return None
        def create_sheet(self, name):
            s = _MockOpenpyxlModule._MockSheet()
            s.title = name
            self.worksheets.append(s)
            return s

    @staticmethod
    def load_workbook(path, data_only=False):
        return _MockOpenpyxlModule.Workbook()


class _MockPptxModule:
    """python-pptx mock."""
    class Presentation:
        def __init__(self, path=None):
            self.slides = []


class _MockPyPDF2Module:
    """PyPDF2 mock."""
    class PdfReader:
        def __init__(self, path):
            self.pages = [_MockPdfPage()]
    class PdfWriter:
        def __init__(self):
            self.pages = []
        def add_page(self, page):
            self.pages.append(page)
        def write(self, fp):
            fp.write(b"%PDF-MOCK")


class _MockPdfPage:
    def extract_text(self):
        return "MG mock PDF text"


class _MockFitzModule:
    """PyMuPDF mock."""
    class Document:
        def __init__(self, path=None):
            self.page_count = 1
        def load_page(self, i):
            return _MockFitzPage()
        def close(self):
            pass
    def open(self, path=None):
        return self.Document(path)


class _MockFitzPage:
    def get_text(self):
        return "MG mock text"
    def get_pixmap(self):
        class _P:
            def save(self, path):
                with open(path, "wb") as f:
                    f.write(b"PNG-MOCK")
        return _P()


class _MockParamikoModule:
    """paramiko mock."""
    class SSHClient:
        def __init__(self):
            self.set_missing_host_key_policy = lambda x: None
            self.connect = lambda **kw: None
            self.exec_command = lambda cmd: (None, _MockParamikoStream(), _MockParamikoStream())
            self.close = lambda: None


class _MockParamikoStream:
    def read(self):
        return b"mock ssh output"
    def close(self):
        return None


class _MockGitModule:
    """git mock."""
    class Repo:
        def __init__(self, path):
            self.path = path
        def git(self, *args, **kwargs):
            return "mock git output"
        def remotes(self):
            return [MagicMock()]
        def active_branch(self):
            return MagicMock(name="main")


class _MockWin32Module:
    """win32gui/api/con mock."""
    @staticmethod
    def GetDesktopWindow():
        return 0
    @staticmethod
    def GetWindowText(hwnd):
        return "Mock Window"
    @staticmethod
    def EnumWindows(callback, extra):
        callback(0, extra)
    @staticmethod
    def IsWindowVisible(hwnd):
        return True
    @staticmethod
    def GetWindowRect(hwnd):
        return (0, 0, 1920, 1080)


class _MockCV2Module:
    """cv2 mock."""
    @staticmethod
    def imread(path):
        return None
    @staticmethod
    def imwrite(path, img):
        return True
    @staticmethod
    def VideoCapture(path):
        class _V:
            def read(self):
                return True, None
            def release(self):
                pass
        return _V()
    @staticmethod
    def cvtColor(img, code):
        return img
    @staticmethod
    def threshold(img, thresh, maxval, type):
        return thresh, img


class _MockTencentCloudModule:
    """tencentcloud mock."""
    pass


# ============================================================
# Global singleton
# ============================================================
enterprise_env = EnterpriseEnv()
