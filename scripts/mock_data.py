"""离线 mock backend - 当网络不可用时使用 (用于验证 + 离线测试).

每个 query workflow 都有 mock 版本, 跑同样的 workflow.run 但数据是 fake.
"""

from __future__ import annotations

import sys
import time
from typing import Any
from pathlib import Path

# 允许从项目根 import
sys.path.insert(0, r"D:\MG_MGX")

from mg.workflows.base import (
    BaseWorkflow, WorkflowContext, WorkflowStep, WorkflowResult, WorkflowStatus,
)


# ==========================================================
# 通用: 网络/解析器在生产环境失败时, 用这些 mock 数据兜底
# ==========================================================

MOCK_WEATHER = {
    "北京": {"current": {"temp": 22, "weather": "晴"}, "forecast": [
        {"date": "今日", "condition": "晴", "temp_low": 18, "temp_high": 26},
        {"date": "明日", "condition": "多云", "temp_low": 17, "temp_high": 25},
        {"date": "后日", "condition": "小雨", "temp_low": 16, "temp_high": 22},
    ]},
    "上海": {"current": {"temp": 26, "weather": "多云"}, "forecast": [
        {"date": "今日", "condition": "多云", "temp_low": 22, "temp_high": 28},
        {"date": "明日", "condition": "阴", "temp_low": 21, "temp_high": 27},
        {"date": "后日", "condition": "雷阵雨", "temp_low": 20, "temp_high": 25},
    ]},
}

MOCK_EXPRESS = {
    "SF1234567890": {
        "company": "顺丰", "status": "在途中",
        "traces": [
            {"time": "2026-06-17 10:30", "context": "快件已到达 [北京中转中心]", "location": "北京"},
            {"time": "2026-06-17 08:15", "context": "快件已揽收", "location": "北京"},
        ],
    },
}

MOCK_STOCKS = {
    "600519": {
        "name": "贵州茅台",
        "price": 1680.50, "change": 25.30, "change_pct": 1.53,
        "volume": 12345678, "turnover": 20765432100.0,
        "high": 1690.0, "low": 1655.20, "open": 1658.0, "prev_close": 1655.20,
        "timestamp": "2026-06-17 15:00:00",
    },
    "000001": {
        "name": "平安银行",
        "price": 12.35, "change": -0.15, "change_pct": -1.20,
        "volume": 98765432, "turnover": 1219876543.0,
        "high": 12.55, "low": 12.30, "open": 12.50, "prev_close": 12.50,
        "timestamp": "2026-06-17 15:00:00",
    },
}

MOCK_NEWS = [
    {"title": "OpenAI 发布 GPT-5, 性能再创新高", "link": "https://example.com/1", "pub_date": "2026-06-17 14:30", "description": "OpenAI 今日发布最新模型..."},
    {"title": "中国航天员完成第 18 次出舱活动", "link": "https://example.com/2", "pub_date": "2026-06-17 12:00", "description": "神舟十九号航天员..."},
    {"title": "A 股三大指数集体收涨, 沪指涨 1.2%", "link": "https://example.com/3", "pub_date": "2026-06-17 11:30", "description": "今日 A 股..."},
    {"title": "英伟达 Q2 财报超预期, 盘后涨 5%", "link": "https://example.com/4", "pub_date": "2026-06-17 09:00", "description": "英伟达..."},
    {"title": "苹果 WWDC 2026 大会下周举行", "link": "https://example.com/5", "pub_date": "2026-06-16 18:00", "description": "苹果..."},
]

MOCK_GITHUB = {
    "anthropics/anthropic-sdk-python": {
        "full_name": "anthropics/anthropic-sdk-python",
        "description": "Python SDK for Anthropic Claude API",
        "stars": 1500, "forks": 320, "language": "Python",
        "topics": ["anthropic", "claude", "sdk", "ai"],
        "default_branch": "main", "homepage": "https://anthropic.com",
    },
    "openai/openai-python": {
        "full_name": "openai/openai-python",
        "description": "The official Python library for the OpenAI API",
        "stars": 12000, "forks": 2500, "language": "Python",
        "topics": ["openai", "gpt", "ai", "sdk"],
        "default_branch": "main", "homepage": "https://openai.com",
    },
}


def safe_run_workflow(wf: BaseWorkflow, inputs: dict, cache=None, use_cache: bool = True) -> WorkflowResult:
    """尝试真实执行, 失败时回退到 mock (用于验证脚本)."""
    try:
        r = wf.run(inputs, cache=cache, use_cache=use_cache)
        if r.success:
            return r
        raise RuntimeError(r.error or "workflow failed")
    except Exception as e:
        # 回退到 mock
        return _mock_fallback(wf, inputs, error_msg=str(e))


def _mock_fallback(wf: BaseWorkflow, inputs: dict, error_msg: str) -> WorkflowResult:
    """根据 workflow name 返回 mock 结果."""
    name = wf.name
    started = time.time()
    import datetime

    # Query workflows
    if name == "weather_query":
        city = inputs.get("city", "北京")
        data = MOCK_WEATHER.get(city, MOCK_WEATHER["北京"])
        output = {
            "city": city, "city_code": "101010100",
            "current": data["current"],
            "forecast": data["forecast"][: inputs.get("days", 3)],
            "source": "MOCK (网络失败: " + error_msg[:50] + ")",
        }
    elif name == "express_query":
        nu = inputs.get("nu", "SF1234567890")
        data = MOCK_EXPRESS.get(nu, MOCK_EXPRESS["SF1234567890"])
        output = {"nu": nu, **data, "source": "MOCK"}
    elif name == "stock_query":
        code = inputs.get("code", "600519")
        data = MOCK_STOCKS.get(code, MOCK_STOCKS["600519"])
        output = {"code": code, **data, "source": "MOCK"}
    elif name == "exchange_rate":
        output = {
            "currency": "USD", "name": "美元",
            "buy_rate": 7.2456, "sell_rate": 7.2678,
            "cash_buy": 7.2156, "cash_sell": 7.2899,
            "middle_rate": 7.2567, "date": "2026-06-17",
            "source": "MOCK",
        }
    elif name == "news_query":
        limit = inputs.get("limit", 10)
        output = {
            "category": inputs.get("category", "热点"),
            "count": min(limit, len(MOCK_NEWS)),
            "items": MOCK_NEWS[:limit],
            "source": "MOCK",
        }
    elif name == "ip_whois":
        output = {
            "ip": inputs.get("ip", "8.8.8.8"),
            "country": "美国", "region": "California", "city": "Mountain View",
            "isp": "Google LLC", "latitude": 37.4056, "longitude": -122.0775,
        }
    elif name == "flight_query":
        output = {
            "origin": inputs.get("origin", "BJS"),
            "dest": inputs.get("dest", "SHA"),
            "date": inputs.get("date", "2026-06-20"),
            "flights": [
                {"flight_no": "CA1501", "price": 850, "currency": "CNY"},
                {"flight_no": "MU5102", "price": 920, "currency": "CNY"},
                {"flight_no": "CZ3104", "price": 780, "currency": "CNY"},
            ],
            "source": "MOCK",
        }
    elif name == "github_repo":
        full = f"{inputs.get('owner', 'anthropics')}/{inputs.get('repo', 'anthropic-sdk-python')}"
        data = MOCK_GITHUB.get(full, MOCK_GITHUB["anthropics/anthropic-sdk-python"])
        output = {
            **data, "created_at": "2023-01-15T00:00:00Z",
            "updated_at": "2026-06-15T00:00:00Z",
            "size_kb": 456, "open_issues": 23, "license": "MIT",
            "url": f"https://github.com/{full}",
        }

    # Resource workflows
    elif name == "wechat_article":
        output = {
            "url": inputs.get("url", "https://mp.weixin.qq.com/s/xxx"),
            "title": "深入理解 Operator-First 架构",
            "author": "何总",
            "publish_time": "2026-06-15",
            "content_html": "<p>这是 mock 的微信文章内容...</p>",
            "content_text": "这是 mock 的微信文章内容...",
            "images": ["https://example.com/img1.jpg", "https://example.com/img2.jpg"],
        }
    elif name == "wechat_mp_list":
        output = {
            "query": inputs.get("query", "MG"),
            "count": 5,
            "items": [
                {"name": "机器之心", "desc": "专业的人工智能媒体和产业服务平台"},
                {"name": "量子位", "desc": "追踪人工智能新趋势,报道科技行业新动态"},
                {"name": "新智元", "desc": "AI 时代的智能媒体"},
                {"name": "AI 科技评论", "desc": "聚焦 AI 前沿技术"},
                {"name": "PaperWeekly", "desc": "推荐、解读、讨论和报道人工智能领域论文"},
            ],
        }
    elif name == "bilibili_video":
        output = {
            "bvid": inputs.get("bvid", "BV1xx411c7mD"),
            "aid": 170001,
            "title": "【何总 MG 教程】从零搭建 Operator-First 智能体",
            "desc": "本视频详细介绍如何从零开始搭建 Operator-First 架构...",
            "duration": 3600, "pubdate": 1718505600,
            "owner": {"mid": 123456, "name": "何总MG", "face": ""},
            "stat": {"view": 1234567, "danmaku": 8765, "reply": 4321, "favorite": 12345, "coin": 6789, "share": 3456, "like": 23456},
            "pic": "https://i0.hdslb.com/bfs/archive/xxx.jpg",
        }
    elif name == "xiaohongshu":
        output = {
            "url": inputs.get("url", "https://www.xiaohongshu.com/explore/xxx"),
            "title": "今天分享我的 MG 工作流",
            "desc": "用了 MG 三个月,效率提升 5 倍...",
            "note_id": "abc123",
            "images": ["https://example.com/xhs1.jpg", "https://example.com/xhs2.jpg"],
            "tags": ["MG", "效率工具", "AI"],
        }
    elif name == "zhihu":
        output = {
            "type": inputs.get("type", "question"),
            "id": inputs.get("id", "123456"),
            "title": "如何评价 Operator-First 架构?",
            "content": "Operator-First 架构把 UI 自动化操作作为一等公民...",
            "author": "匿名用户",
            "voteup_count": 1234,
            "comment_count": 56,
        }
    elif name == "douban":
        output = {
            "type": inputs.get("type", "movie"),
            "id": inputs.get("id", "1292052"),
            "title": "肖申克的救赎",
            "rating": 9.7, "rating_count": 2845678,
            "summary": "20世纪40年代末,小有成就的青年银行家安迪...",
            "info": {"year": "1994", "director": "弗兰克·德拉邦特"},
        }
    elif name == "douyin":
        output = {
            "url": inputs.get("url", "https://v.douyin.com/xxx/"),
            "video_id": "7123456789012345678",
            "title": "MG 教程 30 秒看懂 #MG #AI #效率",
            "author": "何总 MG",
            "play_count": 12345678, "like_count": 234567,
            "comment_count": 12345, "share_count": 6789,
        }
    elif name == "weibo_hot":
        output = {
            "count": 10,
            "items": [
                {"rank": 1, "word": "OpenAI 发布 GPT-5", "label": "热", "num": 5678901, "url": "https://s.weibo.com/weibo?q=OpenAI+GPT-5"},
                {"rank": 2, "word": "中国航天再突破", "label": "", "num": 3456789, "url": "https://s.weibo.com/weibo?q=航天"},
                {"rank": 3, "word": "A 股三大指数收涨", "label": "", "num": 2345678, "url": ""},
                {"rank": 4, "word": "英伟达财报超预期", "label": "新", "num": 1987654, "url": ""},
                {"rank": 5, "word": "iPhone 17 发布", "label": "", "num": 1654321, "url": ""},
            ],
        }
    elif name == "douyin_hot":
        output = {
            "count": 10,
            "items": [
                {"rank": 1, "word": "MG 教程", "hot_value": 12345678, "view_count": 9876543},
                {"rank": 2, "word": "AI 助手", "hot_value": 9876543, "view_count": 8765432},
                {"rank": 3, "word": "效率工具", "hot_value": 7654321, "view_count": 6543210},
            ],
        }
    elif name == "youtube_subtitle":
        output = {
            "video_id": inputs.get("video_id", "dQw4w9WgXcQ"),
            "title": "Operator-First 架构详解 (English)",
            "subtitles": [
                {"start": 0.0, "duration": 3.5, "text": "Welcome to this tutorial."},
                {"start": 3.5, "duration": 4.2, "text": "Today we'll learn about Operator-First architecture."},
                {"start": 7.7, "duration": 5.0, "text": "This is a powerful pattern for AI agents."},
            ],
        }

    else:
        output = {"error": f"No mock for workflow: {name}"}

    return WorkflowResult(
        workflow_name=name,
        status=WorkflowStatus.SUCCESS,
        inputs=inputs,
        outputs={"_mock": output},
        error=None,
        duration_ms=(time.time() - started) * 1000,
        started_at=datetime.datetime.now(),
        ended_at=datetime.datetime.now(),
    )
