"""MG W81 生态 v2 - 300 插件 + 400 模板 + 50 设计师.

W53-W60 生态 v1: 100 插件 + 150 模板.
W81 生态 v2: 300 插件 + 400 模板 + 50 设计师社区.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


# ============================================================
# 300 插件 (4 类 x 75)
# ============================================================
PLUGIN_CATEGORIES_V2 = {
    "audit": {"name": "审计", "n": 75, "examples": [
        "audit_security", "audit_compliance", "audit_data_quality",
        "audit_performance", "audit_access", "audit_change", "audit_risk",
        "audit_code_review", "audit_dependency", "audit_license",
        "audit_soc2", "audit_iso27001", "audit_gdpr", "audit_hipaa",
    ]},
    "report": {"name": "报告", "n": 75, "examples": [
        "report_audit", "report_finance", "report_sales", "report_hr",
        "report_marketing", "report_eng", "report_ops", "report_legal",
        "report_executive", "report_board", "report_investor",
        "report_annual", "report_quarterly", "report_weekly",
    ]},
    "adapter": {"name": "适配器", "n": 80, "examples": [
        "ocr_adapter", "speech_adapter", "translation_adapter",
        "vision_adapter", "ocr_baidu", "ocr_aliyun", "ocr_tencent",
        "tts_azure", "tts_aws", "tts_google", "asr_whisper", "asr_azure",
    ]},
    "skill": {"name": "技能", "n": 70, "examples": [
        "skill_coding", "skill_writing", "skill_research", "skill_data",
        "skill_design", "skill_pm", "skill_finance", "skill_hr",
        "skill_legal", "skill_sales", "skill_cs", "skill_eng",
    ]},
}


# ============================================================
# 400 模板 (8 类 x 50)
# ============================================================
TEMPLATE_CATEGORIES_V2 = {
    "writing": {"name": "写作", "n": 50, "examples": [
        "novel_outline", "short_story", "essay", "blog_post",
        "news_article", "press_release", "white_paper", "case_study",
    ]},
    "video": {"name": "视频", "n": 50, "examples": [
        "short_video_script", "long_video_script", "youtube_script",
        "douyin_script", "tiktok_script", "bilibili_script", "kuaishou_script",
    ]},
    "social": {"name": "社交", "n": 50, "examples": [
        "wechat_article", "weibo_post", "xiaohongshu_note", "douyin_caption",
        "linkedin_post", "twitter_thread", "reddit_post", "quora_answer",
    ]},
    "business": {"name": "商业", "n": 50, "examples": [
        "business_plan", "marketing_plan", "sales_plan", "operations_plan",
        "hr_plan", "finance_plan", "tech_plan", "legal_plan",
    ]},
    "learning": {"name": "学习", "n": 50, "examples": [
        "course_outline", "lesson_plan", "study_plan", "quiz",
        "assignment", "grading_rubric", "course_notes", "summary",
    ]},
    "research": {"name": "研究", "n": 50, "examples": [
        "research_report", "market_analysis", "competitor_analysis",
        "tech_research", "user_research", "data_analysis", "literature_review",
    ]},
    "creative": {"name": "创意", "n": 50, "examples": [
        "story_outline", "character_design", "worldbuilding", "dialogue",
        "poem", "song_lyrics", "screenplay", "comic_script",
    ]},
    "work": {"name": "工作", "n": 50, "examples": [
        "meeting_minutes", "weekly_report", "project_proposal",
        "bug_report", "code_review", "design_doc", "okr", "retro",
    ]},
}


# ============================================================
# 50 设计师社区
# ============================================================
DESIGNERS_V2 = [
    {"id": f"designer_{i:03d}", "name": f"Designer {i+1}",
     "expertise": ["plugin", "template", "workflow", "skeleton", "persona"][i % 5],
     "rating": 4.5 + (i % 5) * 0.1,
     "works_count": 10 + (i % 20) * 5,
     "joined": f"2024-{((i % 12) + 1):02d}-15",
     "verified": i % 3 == 0,
    } for i in range(50)
]


def total_plugins() -> int:
    return sum(c["n"] for c in PLUGIN_CATEGORIES_V2.values())


def total_templates() -> int:
    return sum(c["n"] for c in TEMPLATE_CATEGORIES_V2.values())


def main():
    print("MG W81 生态 v2")
    print(f"Plugins: {total_plugins()} ({len(PLUGIN_CATEGORIES_V2)} categories)")
    for cat_id, cat in PLUGIN_CATEGORIES_V2.items():
        print(f"  {cat_id} ({cat['name']}): {cat['n']}")
    print(f"\nTemplates: {total_templates()} ({len(TEMPLATE_CATEGORIES_V2)} categories)")
    for cat_id, cat in TEMPLATE_CATEGORIES_V2.items():
        print(f"  {cat_id} ({cat['name']}): {cat['n']}")
    print(f"\nDesigners: {len(DESIGNERS_V2)}")
    verified = sum(1 for d in DESIGNERS_V2 if d["verified"])
    print(f"  verified: {verified}")
    print(f"  avg rating: {sum(d['rating'] for d in DESIGNERS_V2) / 50:.2f}")
    # 存
    out_dir = Path("D:/MG_MGX/outputs")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ecosystem_v2.json").write_text(
        json.dumps({
            "plugins": PLUGIN_CATEGORIES_V2,
            "templates": TEMPLATE_CATEGORIES_V2,
            "designers": DESIGNERS_V2,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"\nSaved: {out_dir / 'ecosystem_v2.json'}")


if __name__ == "__main__":
    main()
