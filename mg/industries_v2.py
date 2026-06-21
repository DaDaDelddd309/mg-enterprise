"""MG W79 行业 v2 - 6 行业 x 10 场景 = 60 骨架模板.

W43-W44 行业 v1: 5 行业 (旅游/餐饮/客服/媒体/教育), 25 skeleton.
W79 行业 v2: 6 行业 + 10 场景/行业 = 60 骨架模板.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


# ============================================================
# 6 行业 × 10 场景 = 60 骨架
# ============================================================
INDUSTRIES_V2 = {
    "travel": {
        "name": "旅游",
        "scenarios": [
            {"id": "trip_plan_3days", "name": "3 日游规划", "skeleton": "trip_plan"},
            {"id": "trip_plan_7days", "name": "7 日游规划", "skeleton": "trip_plan_long"},
            {"id": "trip_plan_custom", "name": "自定义行程", "skeleton": "trip_plan_custom"},
            {"id": "hotel_recommend", "name": "酒店推荐", "skeleton": "hotel_recommend"},
            {"id": "flight_query", "name": "航班查询", "skeleton": "flight_search"},
            {"id": "attraction_list", "name": "景点清单", "skeleton": "poi_list"},
            {"id": "guide_translate", "name": "导游翻译", "skeleton": "translation"},
            {"id": "weather_check", "name": "天气查询", "skeleton": "weather_query"},
            {"id": "trip_budget", "name": "行程预算", "skeleton": "budget_calc"},
            {"id": "visa_apply", "name": "签证申请", "skeleton": "form_fill"},
        ],
    },
    "dining": {
        "name": "餐饮",
        "scenarios": [
            {"id": "menu_recommend", "name": "菜单推荐", "skeleton": "menu_recommend"},
            {"id": "table_reserve", "name": "订座", "skeleton": "form_fill"},
            {"id": "order_takeout", "name": "外卖下单", "skeleton": "order_create"},
            {"id": "queue_ticket", "name": "排队取号", "skeleton": "queue_create"},
            {"id": "review_analyze", "name": "评论分析", "skeleton": "review_summary"},
            {"id": "recipe_share", "name": "菜谱分享", "skeleton": "social_post"},
            {"id": "ingredient_buy", "name": "食材采购", "skeleton": "shopping_list"},
            {"id": "promotion_alert", "name": "优惠提醒", "skeleton": "notification"},
            {"id": "private_room", "name": "包间预订", "skeleton": "form_fill"},
            {"id": "nutrition_analysis", "name": "营养分析", "skeleton": "data_viz"},
        ],
    },
    "service": {
        "name": "客服",
        "scenarios": [
            {"id": "ticket_create", "name": "工单创建", "skeleton": "ticket_create"},
            {"id": "ticket_reply", "name": "工单回复", "skeleton": "message_reply"},
            {"id": "ticket_escalate", "name": "工单升级", "skeleton": "workflow_trigger"},
            {"id": "kb_search", "name": "知识库搜索", "skeleton": "rag_query"},
            {"id": "auto_response", "name": "自动回复", "skeleton": "auto_message"},
            {"id": "satisfaction_survey", "name": "满意度调查", "skeleton": "form_fill"},
            {"id": "refund_request", "name": "退款申请", "skeleton": "form_fill"},
            {"id": "complaint_handle", "name": "投诉处理", "skeleton": "workflow_trigger"},
            {"id": "vip_identify", "name": "VIP 识别", "skeleton": "data_query"},
            {"id": "agent_dashboard", "name": "客服仪表盘", "skeleton": "dashboard"},
        ],
    },
    "media": {
        "name": "媒体",
        "scenarios": [
            {"id": "wechat_article", "name": "公众号文章", "skeleton": "wechat_article"},
            {"id": "douyin_script", "name": "抖音脚本", "skeleton": "short_video_script"},
            {"id": "xiaohongshu_post", "name": "小红书笔记", "skeleton": "social_media_post"},
            {"id": "bilibili_video", "name": "B 站视频", "skeleton": "video_script"},
            {"id": "news_summary", "name": "新闻摘要", "skeleton": "article_summary"},
            {"id": "topic_research", "name": "选题研究", "skeleton": "research_report"},
            {"id": "kol_manage", "name": "KOL 管理", "skeleton": "contact_list"},
            {"id": "fan_analytics", "name": "粉丝分析", "skeleton": "data_viz"},
            {"id": "content_calendar", "name": "内容日历", "skeleton": "calendar"},
            {"id": "monetization_plan", "name": "变现方案", "skeleton": "business_plan"},
        ],
    },
    "education": {
        "name": "教育",
        "scenarios": [
            {"id": "course_create", "name": "课程创建", "skeleton": "course_outline"},
            {"id": "homework_assign", "name": "作业布置", "skeleton": "assignment"},
            {"id": "grade_assignments", "name": "批改作业", "skeleton": "grading"},
            {"id": "qa_session", "name": "答疑", "skeleton": "qa_answer"},
            {"id": "study_plan", "name": "学习计划", "skeleton": "study_plan"},
            {"id": "progress_track", "name": "进度跟踪", "skeleton": "progress_report"},
            {"id": "quiz_generate", "name": "题库出题", "skeleton": "quiz_gen"},
            {"id": "parent_report", "name": "家长报告", "skeleton": "report"},
            {"id": "online_class", "name": "在线课堂", "skeleton": "class_schedule"},
            {"id": "certificate_issue", "name": "证书发放", "skeleton": "certificate"},
        ],
    },
    "retail": {  # W79 新增
        "name": "零售",
        "scenarios": [
            {"id": "inventory_check", "name": "库存盘点", "skeleton": "data_query"},
            {"id": "price_compare", "name": "比价", "skeleton": "data_query"},
            {"id": "promotion_plan", "name": "促销方案", "skeleton": "business_plan"},
            {"id": "loyalty_program", "name": "会员体系", "skeleton": "form_fill"},
            {"id": "sales_dashboard", "name": "销售仪表盘", "skeleton": "dashboard"},
            {"id": "shelf_optimize", "name": "货架优化", "skeleton": "data_viz"},
            {"id": "supplier_manage", "name": "供应商管理", "skeleton": "contact_list"},
            {"id": "customer_segment", "name": "客户分群", "skeleton": "data_query"},
            {"id": "delivery_track", "name": "配送跟踪", "skeleton": "tracking"},
            {"id": "return_exchange", "name": "退换货", "skeleton": "workflow_trigger"},
        ],
    },
}


def total_scenarios() -> int:
    n = 0
    for ind in INDUSTRIES_V2.values():
        n += len(ind["scenarios"])
    return n


def get_skeleton_for(industry: str, scenario: str) -> dict:
    ind = INDUSTRIES_V2.get(industry)
    if not ind:
        return {}
    for s in ind["scenarios"]:
        if s["id"] == scenario:
            return s
    return {}


def main():
    print("MG W79 行业 v2 - 60 骨架模板")
    print(f"Total scenarios: {total_scenarios()}")
    print(f"Industries: {len(INDUSTRIES_V2)}")
    for ind_id, ind in INDUSTRIES_V2.items():
        print(f"  {ind_id} ({ind['name']}): {len(ind['scenarios'])} scenarios")
    # 存 JSON
    out = Path("D:/MG_MGX/outputs/industries_v2.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(INDUSTRIES_V2, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\nSaved: {out}")


if __name__ == "__main__":
    main()
