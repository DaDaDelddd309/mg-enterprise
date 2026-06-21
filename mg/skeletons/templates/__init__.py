"""MG 内置骨架模板 (33 个).

按 category 分:
    - lifestyle (8): 旅游/美食/城市指南/晚间/购物/礼物/健康
    - work (8): OKR/提案/周报/会议/代码评审/bug 分析/技术调研/PPT 大纲
    - learning (8): 学习计划/书摘/课程笔记/语言/技能/复习/笔记/卡片
    - creative (9): 小说大纲/短视频脚本/社媒贴/微信文章/营销/邮件/简历/演讲/通知
"""

# noqa: A-G01 (god module by design)

# 触发所有模板 register (W61+ 老基建补完)
from mg.skeletons.templates import creative, learning, lifestyle, work  # noqa: F401
from mg.skeletons.templates import _register  # noqa: F401
