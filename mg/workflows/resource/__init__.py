"""资源拉取 Workflow: wechat_article, bilibili, xiaohongshu, zhihu, douban, douyin, weibo, youtube."""

# noqa: A-G01 (god module by design)

# 自动 import 所有子模块, 确保 Workflow Registry 注册
from mg.workflows.resource import (
    bilibili_video, douban, douyin, douyin_hot, wechat_article,
    wechat_mp_list, weibo_hot, xiaohongshu, youtube_subtitle, zhihu,
)
