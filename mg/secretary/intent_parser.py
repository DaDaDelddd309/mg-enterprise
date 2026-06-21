"""IntentParser - 意图解析 (轻量, 规则 + 关键词).

不调 LLM, 适合 MG 边缘场景.
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from mg.utils.logger import get_logger

_log = get_logger(__name__)


@dataclass
class ParsedIntent:
    """解析后的意图."""
    category: str  # query / workflow / operator / skeleton
    action: str  # 具体名称
    inputs: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    raw_text: str = ""
    matched_keywords: list[str] = field(default_factory=list)


# 规则库 (简化版)
INTENT_RULES: list[dict[str, Any]] = [
    # 查询类
    {"keywords": ["天气", "气温", "下雨", "下雪"], "category": "workflow", "action": "weather_query"},
    {"keywords": ["快递", "物流", "查快递"], "category": "workflow", "action": "express_query"},
    {"keywords": ["股票", "股价", "a股"], "category": "workflow", "action": "stock_query"},
    {"keywords": ["汇率", "美元", "人民币", "换算"], "category": "workflow", "action": "exchange_rate"},
    {"keywords": ["新闻", "头条", "热点"], "category": "workflow", "action": "news_query"},
    {"keywords": ["ip", "归属", "whois"], "category": "workflow", "action": "ip_whois"},
    {"keywords": ["航班", "机票", "航班查询"], "category": "workflow", "action": "flight_query"},
    {"keywords": ["github", "仓库"], "category": "workflow", "action": "github_repo"},
    # 资源类
    {"keywords": ["公众号", "微信文章", "微信"], "category": "workflow", "action": "wechat_article"},
    {"keywords": ["b站", "bilibili", "哔哩哔哩"], "category": "workflow", "action": "bilibili_video"},
    {"keywords": ["小红书"], "category": "workflow", "action": "xiaohongshu"},
    {"keywords": ["知乎"], "category": "workflow", "action": "zhihu"},
    {"keywords": ["豆瓣"], "category": "workflow", "action": "douban"},
    {"keywords": ["抖音视频"], "category": "workflow", "action": "douyin"},
    {"keywords": ["微博热搜", "微博"], "category": "workflow", "action": "weibo_hot"},
    {"keywords": ["抖音热搜"], "category": "workflow", "action": "douyin_hot"},
    # 自动化类
    {"keywords": ["备份", "压缩包"], "category": "workflow", "action": "backup"},
    {"keywords": ["批量重命名", "改文件名", "rename"], "category": "workflow", "action": "batch_rename"},
    {"keywords": ["压缩图片", "缩小图片"], "category": "workflow", "action": "image_compress"},
    {"keywords": ["整理文件", "分类文件"], "category": "workflow", "action": "file_organize"},
    {"keywords": ["截屏", "截屏翻译", "截图翻译"], "category": "workflow", "action": "screenshot_translate"},
    {"keywords": ["网页截图", "截网页"], "category": "workflow", "action": "web_screenshot"},
    {"keywords": ["整理桌面", "桌面整理"], "category": "workflow", "action": "desktop_organize"},
    # 媒体类
    {"keywords": ["视频转音频", "提取音频", "视频声音"], "category": "workflow", "action": "video_to_audio"},
    {"keywords": ["图片转文字", "ocr", "图片识别"], "category": "workflow", "action": "image_ocr"},
    {"keywords": ["文字转语音", "tts", "语音合成"], "category": "workflow", "action": "text_to_speech"},
    {"keywords": ["加水印"], "category": "workflow", "action": "watermark"},
    {"keywords": ["去水印"], "category": "workflow", "action": "image_unwatermark"},
    {"keywords": ["合并pdf", "pdf合并"], "category": "workflow", "action": "pdf_merge"},
    {"keywords": ["生成ppt", "做ppt", "做幻灯片"], "category": "workflow", "action": "ppt_generate"},
    {"keywords": ["裁剪视频", "视频裁剪"], "category": "workflow", "action": "video_trim"},
    # 数据类
    {"keywords": ["统计csv", "csv统计"], "category": "workflow", "action": "csv_stats"},
    {"keywords": ["画图", "可视化", "图表"], "category": "workflow", "action": "data_viz"},
    {"keywords": ["找重复", "重复文件", "去重"], "category": "workflow", "action": "duplicate_finder"},
    {"keywords": ["大文件", "找大文件"], "category": "workflow", "action": "large_file_scanner"},
    {"keywords": ["磁盘", "空间分析"], "category": "workflow", "action": "disk_analyzer"},
    {"keywords": ["分析日志", "日志分析"], "category": "workflow", "action": "log_analyzer"},
    {"keywords": ["合并csv"], "category": "workflow", "action": "csv_merge"},
    {"keywords": ["处理excel"], "category": "workflow", "action": "excel_process"},
    {"keywords": ["sql", "数据库", "sqlite"], "category": "workflow", "action": "sqlite_query"},
    # Skeleton
    {"keywords": ["旅游", "3天", "三日游", "出游", "旅行"], "category": "skeleton", "action": "travel_plan_3days"},
    {"keywords": ["okr", "目标管理"], "category": "skeleton", "action": "okr"},
    {"keywords": ["周报"], "category": "skeleton", "action": "weekly_report"},
    {"keywords": ["会议纪要", "会议记录"], "category": "skeleton", "action": "meeting_minutes"},
    {"keywords": ["代码评审", "code review"], "category": "skeleton", "action": "code_review"},
    {"keywords": ["bug分析", "bug排查"], "category": "skeleton", "action": "bug_analysis"},
    {"keywords": ["技术调研", "选型"], "category": "skeleton", "action": "tech_research"},
    {"keywords": ["小说大纲", "写小说"], "category": "skeleton", "action": "novel_outline"},
    {"keywords": ["短视频脚本"], "category": "skeleton", "action": "short_video_script"},
    {"keywords": ["微信文章"], "category": "skeleton", "action": "wechat_article"},
    {"keywords": ["简历"], "category": "skeleton", "action": "resume"},
    {"keywords": ["演讲稿", "发言稿"], "category": "skeleton", "action": "speech"},
    # 操作类
    {"keywords": ["点", "点击"], "category": "operator", "action": "mouse.click"},
    {"keywords": ["输入", "打字"], "category": "operator", "action": "keyboard.type"},
    {"keywords": ["截屏", "屏幕截图"], "category": "operator", "action": "screen.full_screenshot"},
]


class IntentParser:
    """意图解析器.

    规则:
        - 关键词匹配 (按出现顺序)
        - 第一个匹配的 action 即为意图
    """

    def __init__(self) -> None:
        self.rules = INTENT_RULES

    def parse(self, text: str) -> ParsedIntent:
        """解析文本 -> Intent."""
        text = text.strip()
        for rule in self.rules:
            keywords = rule["keywords"]
            matched = [k for k in keywords if k in text]
            if matched:
                # 提取 inputs (简化: 用正则)
                inputs = self._extract_inputs(text, rule)
                return ParsedIntent(
                    category=rule["category"],
                    action=rule["action"],
                    inputs=inputs,
                    confidence=min(1.0, 0.5 + 0.1 * len(matched)),
                    raw_text=text,
                    matched_keywords=matched,
                )
        # 默认: 兜底
        return ParsedIntent(
            category="unknown",
            action="",
            inputs={"text": text},
            confidence=0.0,
            raw_text=text,
        )

    def _extract_inputs(self, text: str, rule: dict) -> dict[str, Any]:
        """从文本提取参数 (简化)."""
        inputs: dict[str, Any] = {}
        # 城市: "北京天气" -> city=北京
        if rule["action"] == "weather_query":
            m = re.search(r"([\u4e00-\u9fa5]{2,4})(?=天气|气温)", text)
            if m:
                inputs["city"] = m.group(1)
        # 股票代码: "600519 股票"
        if rule["action"] == "stock_query":
            m = re.search(r"\b(\d{6})\b", text)
            if m:
                inputs["code"] = m.group(1)
        # 快递单号: SF1234567890
        if rule["action"] == "express_query":
            m = re.search(r"\b([A-Z]{2}\d{8,})\b", text)
            if m:
                inputs["nu"] = m.group(1)
        # 通用: 整个 text
        if not inputs:
            inputs["text"] = text
        return inputs

    def list_supported(self) -> list[dict[str, Any]]:
        """列出所有支持的意图."""
        return [
            {
                "category": r["category"],
                "action": r["action"],
                "keywords": r["keywords"],
            }
            for r in self.rules
        ]


__all__ = ["IntentParser", "ParsedIntent", "INTENT_RULES"]
