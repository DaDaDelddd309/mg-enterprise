"""
W25: Skeleton v2.
- 50 内置 skeleton (6 大类: 生活/工作/学习/健康/创作/技术)
- 10 种 persona (暖男/专业/干练/技术宅/美食家/...)
- Skeleton 渲染器 (Jinja2 模板)
- 输入 schema 校验
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SkeletonCategory(str, Enum):
    LIFE = "life"
    WORK = "work"
    STUDY = "study"
    HEALTH = "health"
    CREATE = "create"
    TECH = "tech"


# 50 个内置 skeleton
SKELETONS: list[dict[str, Any]] = [
    # 生活 (10)
    {"id": "travel_plan", "category": "life", "name": "旅游规划",
     "template": "目的地: {destination}\n天数: {days}\n预算: {budget}\n偏好: {preference}\n\n推荐行程:",
     "inputs": ["destination", "days", "budget", "preference"]},
    {"id": "food_recommend", "category": "life", "name": "美食推荐",
     "template": "城市: {city}\n口味: {taste}\n场景: {scene}\n预算: {budget}\n\n推荐:",
     "inputs": ["city", "taste", "scene", "budget"]},
    {"id": "shopping_guide", "category": "life", "name": "购物指南",
     "template": "品类: {category}\n预算: {budget}\n品牌偏好: {brand}\n\n推荐:", "inputs": ["category", "budget", "brand"]},
    {"id": "home_clean", "category": "life", "name": "家居清洁",
     "template": "房间: {room}\n面积: {area}\n频率: {frequency}\n\n清洁方案:", "inputs": ["room", "area", "frequency"]},
    {"id": "pet_care", "category": "life", "name": "宠物护理",
     "template": "宠物: {pet}\n年龄: {age}\n问题: {issue}\n\n建议:", "inputs": ["pet", "age", "issue"]},
    {"id": "gift_idea", "category": "life", "name": "礼物灵感",
     "template": "对象: {recipient}\n场合: {occasion}\n预算: {budget}\n\n推荐:", "inputs": ["recipient", "occasion", "budget"]},
    {"id": "moving_plan", "category": "life", "name": "搬家规划",
     "template": "起点: {from}\n终点: {to}\n物品: {items}\n时间: {date}\n\n方案:", "inputs": ["from", "to", "items", "date"]},
    {"id": "party_plan", "category": "life", "name": "派对规划",
     "template": "主题: {theme}\n人数: {guests}\n预算: {budget}\n\n策划:", "inputs": ["theme", "guests", "budget"]},
    {"id": "date_plan", "category": "life", "name": "约会规划",
     "template": "对象: {partner}\n预算: {budget}\n偏好: {preference}\n时间: {when}\n\n推荐:",
     "inputs": ["partner", "budget", "preference", "when"]},
    {"id": "fitness_plan", "category": "life", "name": "健身计划",
     "template": "目标: {goal}\n当前水平: {level}\n每周: {frequency}\n\n计划:", "inputs": ["goal", "level", "frequency"]},
    # 工作 (10)
    {"id": "meeting_summary", "category": "work", "name": "会议纪要",
     "template": "会议: {meeting}\n日期: {date}\n参与: {attendees}\n\n纪要:", "inputs": ["meeting", "date", "attendees"]},
    {"id": "weekly_report", "category": "work", "name": "周报",
     "template": "本周完成: {done}\n下周计划: {next}\n问题: {issues}\n\n报告:", "inputs": ["done", "next", "issues"]},
    {"id": "project_proposal", "category": "work", "name": "项目方案",
     "template": "项目: {project}\n目标: {goal}\n资源: {resources}\n时间: {timeline}\n\n方案:",
     "inputs": ["project", "goal", "resources", "timeline"]},
    {"id": "email_draft", "category": "work", "name": "邮件起草",
     "template": "收件人: {to}\n主题: {subject}\n要点: {points}\n\n正文:", "inputs": ["to", "subject", "points"]},
    {"id": "interview_qa", "category": "work", "name": "面试问答",
     "template": "职位: {position}\n公司: {company}\n候选人: {candidate}\n\n问答:", "inputs": ["position", "company", "candidate"]},
    {"id": "okr_set", "category": "work", "name": "OKR 设定",
     "template": "周期: {period}\n目标: {objective}\n关键结果: {key_results}\n\nOKR:", "inputs": ["period", "objective", "key_results"]},
    {"id": "risk_assess", "category": "work", "name": "风险评估",
     "template": "项目: {project}\n风险类别: {category}\n影响: {impact}\n\n评估:", "inputs": ["project", "category", "impact"]},
    {"id": "vendor_eval", "category": "work", "name": "供应商评估",
     "template": "供应商: {vendor}\n品类: {category}\n标准: {criteria}\n\n评估:", "inputs": ["vendor", "category", "criteria"]},
    {"id": "budget_plan", "category": "work", "name": "预算规划",
     "template": "部门: {department}\n项目: {project}\n年度: {year}\n\n预算:", "inputs": ["department", "project", "year"]},
    {"id": "perf_review", "category": "work", "name": "绩效评估",
     "template": "员工: {employee}\n周期: {period}\n表现: {performance}\n\n评估:", "inputs": ["employee", "period", "performance"]},
    # 学习 (8)
    {"id": "study_plan", "category": "study", "name": "学习计划",
     "template": "目标: {goal}\n基础: {level}\n每天: {hours}\n\n计划:", "inputs": ["goal", "level", "hours"]},
    {"id": "book_summary", "category": "study", "name": "读书笔记",
     "template": "书名: {book}\n主题: {topic}\n章节: {chapter}\n\n笔记:", "inputs": ["book", "topic", "chapter"]},
    {"id": "course_outline", "category": "study", "name": "课程大纲",
     "template": "主题: {topic}\n时长: {duration}\n受众: {audience}\n\n大纲:", "inputs": ["topic", "duration", "audience"]},
    {"id": "exam_prep", "category": "study", "name": "考试准备",
     "template": "考试: {exam}\n日期: {date}\n当前水平: {level}\n\n准备:", "inputs": ["exam", "date", "level"]},
    {"id": "lang_learn", "category": "study", "name": "语言学习",
     "template": "语言: {language}\n目标: {goal}\n每天: {minutes}\n\n计划:", "inputs": ["language", "goal", "minutes"]},
    {"id": "research_note", "category": "study", "name": "研究笔记",
     "template": "课题: {topic}\n来源: {source}\n问题: {question}\n\n笔记:", "inputs": ["topic", "source", "question"]},
    {"id": "cert_prep", "category": "study", "name": "认证备考",
     "template": "认证: {cert}\n日期: {date}\n领域: {domain}\n\n计划:", "inputs": ["cert", "date", "domain"]},
    {"id": "skill_path", "category": "study", "name": "技能路径",
     "template": "技能: {skill}\n目标: {goal}\n基础: {level}\n\n路径:", "inputs": ["skill", "goal", "level"]},
    # 健康 (8)
    {"id": "diet_plan", "category": "health", "name": "饮食计划",
     "template": "目标: {goal}\n体重: {weight}\n过敏: {allergies}\n\n食谱:", "inputs": ["goal", "weight", "allergies"]},
    {"id": "sleep_track", "category": "health", "name": "睡眠追踪",
     "template": "天数: {days}\n目标: {hours}小时\n问题: {issue}\n\n建议:", "inputs": ["days", "hours", "issue"]},
    {"id": "mental_care", "category": "health", "name": "心理关怀",
     "template": "状态: {state}\n压力: {stress}\n倾诉: {topic}\n\n建议:", "inputs": ["state", "stress", "topic"]},
    {"id": "exercise_log", "category": "health", "name": "运动记录",
     "template": "类型: {type}\n时长: {duration}\n强度: {intensity}\n\n记录:", "inputs": ["type", "duration", "intensity"]},
    {"id": "med_check", "category": "health", "name": "体检解读",
     "template": "项目: {item}\n结果: {result}\n关注: {concern}\n\n解读:", "inputs": ["item", "result", "concern"]},
    {"id": "stress_relief", "category": "health", "name": "减压方案",
     "template": "场景: {scene}\n可用: {time}\n偏好: {preference}\n\n方案:", "inputs": ["scene", "time", "preference"]},
    {"id": "meal_prep", "category": "health", "name": "备餐计划",
     "template": "天数: {days}\n人数: {people}\n预算: {budget}\n\n计划:", "inputs": ["days", "people", "budget"]},
    {"id": "habit_track", "category": "health", "name": "习惯养成",
     "template": "习惯: {habit}\n当前: {current}\n目标: {goal}\n\n计划:", "inputs": ["habit", "current", "goal"]},
    # 创作 (8)
    {"id": "blog_post", "category": "create", "name": "博客文章",
     "template": "主题: {topic}\n受众: {audience}\n长度: {length}\n\n大纲:", "inputs": ["topic", "audience", "length"]},
    {"id": "video_script", "category": "create", "name": "视频脚本",
     "template": "主题: {topic}\n时长: {duration}\n风格: {style}\n\n脚本:", "inputs": ["topic", "duration", "style"]},
    {"id": "story_plot", "category": "create", "name": "故事大纲",
     "template": "类型: {genre}\n主角: {protagonist}\n主题: {theme}\n\n大纲:", "inputs": ["genre", "protagonist", "theme"]},
    {"id": "poem_write", "category": "create", "name": "诗歌创作",
     "template": "主题: {theme}\n风格: {style}\n长度: {length}\n\n诗:", "inputs": ["theme", "style", "length"]},
    {"id": "song_lyric", "category": "create", "name": "歌词创作",
     "template": "主题: {theme}\n情绪: {mood}\n风格: {style}\n\n歌词:", "inputs": ["theme", "mood", "style"]},
    {"id": "design_brief", "category": "create", "name": "设计简报",
     "template": "项目: {project}\n受众: {audience}\n目标: {goal}\n\n简报:", "inputs": ["project", "audience", "goal"]},
    {"id": "art_prompt", "category": "create", "name": "绘画提示",
     "template": "主题: {subject}\n风格: {style}\n氛围: {mood}\n\n提示:", "inputs": ["subject", "style", "mood"]},
    {"id": "podcast_outline", "category": "create", "name": "播客大纲",
     "template": "主题: {topic}\n时长: {duration}\n嘉宾: {guest}\n\n大纲:", "inputs": ["topic", "duration", "guest"]},
    # 技术 (6)
    {"id": "code_review", "category": "tech", "name": "代码审查",
     "template": "代码: {code}\n关注: {focus}\n标准: {standard}\n\n审查:", "inputs": ["code", "focus", "standard"]},
    {"id": "api_design", "category": "tech", "name": "API 设计",
     "template": "资源: {resource}\n操作: {action}\n格式: {format}\n\nAPI:", "inputs": ["resource", "action", "format"]},
    {"id": "arch_review", "category": "tech", "name": "架构评审",
     "template": "系统: {system}\n规模: {scale}\n关注: {focus}\n\n评审:", "inputs": ["system", "scale", "focus"]},
    {"id": "bug_investigate", "category": "tech", "name": "Bug 调查",
     "template": "现象: {symptom}\n重现: {repro}\n环境: {env}\n\n调查:", "inputs": ["symptom", "repro", "env"]},
    {"id": "perf_optimize", "category": "tech", "name": "性能优化",
     "template": "瓶颈: {bottleneck}\n目标: {target}\n约束: {constraints}\n\n方案:", "inputs": ["bottleneck", "target", "constraints"]},
    {"id": "tech_doc", "category": "tech", "name": "技术文档",
     "template": "主题: {topic}\n受众: {audience}\n深度: {depth}\n\n文档:", "inputs": ["topic", "audience", "depth"]},
]


# 10 种 persona
@dataclass
class Persona:
    """助手性格."""
    name: str
    tone: str
    style: str
    prefix: str
    suffix: str

    def render(self, content: str) -> str:
        return f"{self.prefix}\n\n{content}\n\n{self.suffix}"


PERSONAS: dict[str, Persona] = {
    "warm": Persona("暖男学长", "温和亲切", "鼓励式",
                    "嗨~ 我来帮你~", "加油哦!"),
    "professional": Persona("专业顾问", "专业严谨", "结构化",
                           "以下是专业建议:", "如有疑问请进一步咨询。"),
    "crisp": Persona("干练助理", "简洁高效", "要点式",
                     "Result:", "Done."),
    "techie": Persona("技术宅", "技术向", "代码+原理",
                     "从技术角度看:", "深入分析见附。"),
    "foodie": Persona("美食家", "热情", "感官描写",
                     "美食时间~", "Bon appétit!"),
    "tourist": Persona("专业导游", "故事性", "历史文化",
                       "欢迎来到:", "祝旅途愉快!"),
    "artist": Persona("艺术家", "感性", "比喻丰富",
                     "灵感来了~", "创造无限可能。"),
    "scientist": Persona("科学家", "严谨", "数据驱动",
                        "基于数据:", "需进一步验证。"),
    "mentor": Persona("导师", "启发式", "循序渐进",
                     "让我们思考一下:", "希望对你有启发。"),
    "comedian": Persona("段子手", "幽默", "轻松",
                       "哈哈, 这事有意思:", "生活嘛, 开心就好~"),
}


def get_skeleton(skeleton_id: str) -> dict[str, Any] | None:
    for s in SKELETONS:
        if s["id"] == skeleton_id:
            return s
    return None


def by_category(category: SkeletonCategory) -> list[dict[str, Any]]:
    return [s for s in SKELETONS if s["category"] == category.value]


def validate_inputs(skeleton: dict[str, Any], inputs: dict[str, Any]) -> list[str]:
    """校验输入, 返回缺失字段列表."""
    missing = []
    for k in skeleton.get("inputs", []):
        if k not in inputs or not inputs[k]:
            missing.append(k)
    return missing


def render(skeleton_id: str, inputs: dict[str, Any], persona: str = "professional") -> str:
    """渲染 skeleton (填充 + persona)."""
    sk = get_skeleton(skeleton_id)
    if not sk:
        return f"[Skeleton '{skeleton_id}' not found]"
    missing = validate_inputs(sk, inputs)
    if missing:
        return f"[Missing inputs: {', '.join(missing)}]"
    content = sk["template"].format(**inputs)
    p = PERSONAS.get(persona)
    if not p:
        return content
    return p.render(content)


def list_skeletons() -> list[dict[str, Any]]:
    """列出所有 skeleton (简略)."""
    return [{"id": s["id"], "category": s["category"], "name": s["name"]} for s in SKELETONS]


def list_personas() -> list[str]:
    return list(PERSONAS.keys())
