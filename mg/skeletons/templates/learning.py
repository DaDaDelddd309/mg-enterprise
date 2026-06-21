"""Learning 骨架 (8 个): 学习计划/书摘/课程笔记/语言/技能/复习/概念卡片/速记."""

# noqa: A-G01 (god module by design)


from pydantic import BaseModel, Field
from mg.skeletons.base import BaseSkeleton, SkeletonStep


# 1. study_plan
class StudyPlanInput(BaseModel):
    subject: str = Field(description="学习主题")
    goal: str = Field(description="目标 (如: 6 周掌握)")
    hours_per_day: float = Field(default=2.0)


class StudyPlanSkeleton(BaseSkeleton):
    name = "study_plan"
    description = "学习计划"
    category = "learning"
    input_schema = StudyPlanInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="roadmap", prompt="为 {{ inputs.subject }} 制定学习路径 (阶段划分)", output_key="roadmap"),
            SkeletonStep(name="schedule", prompt="基于 {{ inputs.hours_per_day }}h/天, 给出周计划", output_key="schedule", depends_on=["roadmap"]),
            SkeletonStep(name="resources", prompt="推荐学习资源 (书/课/项目)", output_key="resources", depends_on=["roadmap"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.subject }} 学习计划

**目标**: {{ inputs.goal }}  **每日**: {{ inputs.hours_per_day }}h

##  路径
{{ outputs.roadmap }}

##  周计划
{{ outputs.schedule }}

##  资源
{{ outputs.resources }}
"""


# 2. book_summary
class BookSummaryInput(BaseModel):
    book: str = Field(description="书名")
    author: str = Field(default="")
    pages: int = Field(default=300)


class BookSummarySkeleton(BaseSkeleton):
    name = "book_summary"
    description = "读书笔记"
    category = "learning"
    input_schema = BookSummaryInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="overview", prompt="介绍《{{ inputs.book }}》作者{{ inputs.author }}核心主题", output_key="overview"),
            SkeletonStep(name="key_points", prompt="提炼 5-10 个核心观点, 每个有例子", output_key="key_points", depends_on=["overview"]),
            SkeletonStep(name="action", prompt="给出 3 条可立刻应用的方法", output_key="action", depends_on=["key_points"]),
        ]

    def render_template(self) -> str:
        return """# 《{{ inputs.book }}》读书笔记

{{ outputs.overview }}

##  核心观点
{{ outputs.key_points }}

##  行动
{{ outputs.action }}
"""


# 3. course_notes
class CourseNotesInput(BaseModel):
    course: str
    chapter: str = Field(default="")
    content: str = Field(description="原始内容/笔记")


class CourseNotesSkeleton(BaseSkeleton):
    name = "course_notes"
    description = "课程笔记整理"
    category = "learning"
    input_schema = CourseNotesInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="outline", prompt="为课程 {{ inputs.course }} 章节 {{ inputs.chapter }} 整理大纲", output_key="outline"),
            SkeletonStep(name="key_concepts", prompt="基于内容提取关键概念, 给定义", output_key="key_concepts", depends_on=["outline"]),
            SkeletonStep(name="examples", prompt="给每个概念举 1-2 个例子", output_key="examples", depends_on=["key_concepts"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.course }} {{ inputs.chapter }}

##  大纲
{{ outputs.outline }}

##  关键概念
{{ outputs.key_concepts }}

##  例子
{{ outputs.examples }}
"""


# 4. language_learning
class LanguageInput(BaseModel):
    language: str = Field(description="目标语言 (如 英语/日语)")
    level: str = Field(default="A2", description="A1/A2/B1/B2/C1/C2")
    goal: str = Field(default="日常对话")


class LanguageLearningSkeleton(BaseSkeleton):
    name = "language_learning"
    description = "语言学习方案"
    category = "learning"
    input_schema = LanguageInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="path", prompt="为 {{ inputs.language }} {{ inputs.level }} 学习者设计提升路径 (目标 {{ inputs.goal }})", output_key="path"),
            SkeletonStep(name="daily", prompt="设计每日 30 分钟学习流程", output_key="daily", depends_on=["path"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.language }} 学习 ({{ inputs.level }})

##  路径
{{ outputs.path }}

## ⏰ 每日流程
{{ outputs.daily }}
"""


# 5. skill_practice
class SkillInput(BaseModel):
    skill: str
    level: str = Field(default="初学者")
    hours: float = Field(default=100, description="总投入时间 (h)")


class SkillSkeleton(BaseSkeleton):
    name = "skill_practice"
    description = "技能刻意练习"
    category = "learning"
    input_schema = SkillInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="breakdown", prompt="将 {{ inputs.skill }} 拆解为可练习的子技能", output_key="breakdown"),
            SkeletonStep(name="plan", prompt="为 {{ inputs.level }} 设计 {{ inputs.hours }}h 训练计划", output_key="plan", depends_on=["breakdown"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.skill }} 刻意练习

##  子技能
{{ outputs.breakdown }}

##  计划
{{ outputs.plan }}
"""


# 6. review_session
class ReviewInput(BaseModel):
    topics: str = Field(description="要复习的主题 (逗号分隔)")
    interval: str = Field(default="艾宾浩斯", description="间隔曲线")


class ReviewSessionSkeleton(BaseSkeleton):
    name = "review_session"
    description = "复习会话 (间隔重复)"
    category = "learning"
    input_schema = ReviewInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="schedule", prompt="按 {{ inputs.interval }} 曲线为 {{ inputs.topics }} 安排复习节点", output_key="schedule"),
            SkeletonStep(name="quiz", prompt="为每个主题生成 3 道自测题", output_key="quiz", depends_on=["schedule"]),
        ]

    def render_template(self) -> str:
        return """# 复习: {{ inputs.topics }}

##  间隔
{{ outputs.schedule }}

##  自测
{{ outputs.quiz }}
"""


# 7. concept_card
class ConceptInput(BaseModel):
    concept: str
    context: str = Field(default="")


class ConceptCardSkeleton(BaseSkeleton):
    name = "concept_card"
    description = "概念卡 (定义+例子+类比)"
    category = "learning"
    input_schema = ConceptInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="definition", prompt="给 {{ inputs.concept }} 简洁定义", output_key="definition"),
            SkeletonStep(name="example", prompt="举 1-2 个例子说明", output_key="example", depends_on=["definition"]),
            SkeletonStep(name="analogy", prompt="用一个类比让外行也能理解", output_key="analogy", depends_on=["definition"]),
        ]

    def render_template(self) -> str:
        return """#  {{ inputs.concept }}

**定义**: {{ outputs.definition }}

**例子**: {{ outputs.example }}

**类比**: {{ outputs.analogy }}
"""


# 8. quick_note
class QuickNoteInput(BaseModel):
    text: str = Field(description="原始速记文本")
    tags: str = Field(default="")


class QuickNoteSkeleton(BaseSkeleton):
    name = "quick_note"
    description = "速记整理 (结构化+标签)"
    category = "learning"
    input_schema = QuickNoteInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="structure", prompt="把速记整理成结构化: {{ inputs.text }}", output_key="structure"),
            SkeletonStep(name="summary", prompt="生成 50 字总结", output_key="summary", depends_on=["structure"]),
        ]

    def render_template(self) -> str:
        return """# 速记

{{ outputs.structure }}

---

**总结**: {{ outputs.summary }}

{% if inputs.tags %}
**标签**: {{ inputs.tags }}
{% endif %}
"""


__all__ = [
    "StudyPlanSkeleton", "BookSummarySkeleton", "CourseNotesSkeleton",
    "LanguageLearningSkeleton", "SkillSkeleton", "ReviewSessionSkeleton",
    "ConceptCardSkeleton", "QuickNoteSkeleton",
]
