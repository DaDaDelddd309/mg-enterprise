"""Work 骨架 (8 个): OKR/项目提案/周报/会议纪要/代码评审/bug 分析/技术调研/PPT 大纲."""

# noqa: A-G01 (god module by design)


from pydantic import BaseModel, Field
from mg.skeletons.base import BaseSkeleton, SkeletonStep


# 1. OKR
class OKRInput(BaseModel):
    quarter: str = Field(description="季度 (如 2026Q2)")
    team: str = Field(description="团队")
    company_objectives: str = Field(default="", description="公司目标")


class OKRSkeleton(BaseSkeleton):
    name = "okr"
    description = "OKR 制定 (公司→团队→个人)"
    category = "work"
    input_schema = OKRInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="company", prompt="基于公司目标 {{ inputs.company_objectives }}, 推导 {{ inputs.quarter }} 公司层 O (3 条)", output_key="company"),
            SkeletonStep(name="team", prompt="为 {{ inputs.team }} 团队推导 O 1-2 条 + KR 各 3 条", output_key="team", depends_on=["company"]),
            SkeletonStep(name="risks", prompt="识别 OKR 风险与依赖", output_key="risks", depends_on=["team"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.quarter }} OKR · {{ inputs.team }}

##  公司 O
{{ outputs.company }}

##  团队 O + KR
{{ outputs.team }}

## ️ 风险与依赖
{{ outputs.risks }}
"""


# 2. project_proposal
class ProjectProposalInput(BaseModel):
    project_name: str
    background: str = Field(description="项目背景")
    goals: str = Field(description="目标")
    duration_months: int = Field(default=3)


class ProjectProposalSkeleton(BaseSkeleton):
    name = "project_proposal"
    description = "项目立项提案"
    category = "work"
    input_schema = ProjectProposalInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="summary", prompt="为项目 {{ inputs.project_name }} 写立项摘要 (背景+目标+价值)", output_key="summary"),
            SkeletonStep(name="scope", prompt="设计项目范围/里程碑 ({{ inputs.duration_months }} 个月)", output_key="scope"),
            SkeletonStep(name="resources", prompt="评估所需资源 (人力/预算/技术)", output_key="resources", depends_on=["scope"]),
            SkeletonStep(name="risks", prompt="列出风险与缓解措施", output_key="risks", depends_on=["scope"]),
        ]

    def render_template(self) -> str:
        return """# 项目立项: {{ inputs.project_name }}

##  摘要
{{ outputs.summary }}

##  范围与里程碑
{{ outputs.scope }}

##  资源
{{ outputs.resources }}

## ️ 风险
{{ outputs.risks }}
"""


# 3. weekly_report
class WeeklyReportInput(BaseModel):
    week: str = Field(description="周次 (如 2026-W25)")
    work_done: str = Field(description="本周完成")
    next_week: str = Field(default="", description="下周计划")


class WeeklyReportSkeleton(BaseSkeleton):
    name = "weekly_report"
    description = "周报"
    category = "work"
    input_schema = WeeklyReportInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="highlights", prompt="从本周完成 {{ inputs.work_done }} 提炼 3 个亮点", output_key="highlights"),
            SkeletonStep(name="data", prompt="统计本周数据 (如: 任务数/工时/产出)", output_key="data"),
            SkeletonStep(name="issues", prompt="识别本周遇到的问题和解决方案", output_key="issues", depends_on=["highlights"]),
            SkeletonStep(name="next", prompt="基于下周计划 {{ inputs.next_week }} 给出优先级", output_key="next"),
        ]

    def render_template(self) -> str:
        return """# 周报 · {{ inputs.week }}

##  本周亮点
{{ outputs.highlights }}

##  数据
{{ outputs.data }}

##  问题
{{ outputs.issues }}

##  下周计划
{{ outputs.next }}
"""


# 4. meeting_minutes
class MeetingInput(BaseModel):
    title: str = Field(description="会议名")
    date: str
    attendees: str = Field(description="参会人")
    topics: str = Field(description="讨论主题")


class MeetingMinutesSkeleton(BaseSkeleton):
    name = "meeting_minutes"
    description = "会议纪要"
    category = "work"
    input_schema = MeetingInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="discussions", prompt="为会议 {{ inputs.title }} 整理 {{ inputs.topics }} 的讨论要点", output_key="discussions"),
            SkeletonStep(name="decisions", prompt="提取会议达成的决策", output_key="decisions", depends_on=["discussions"]),
            SkeletonStep(name="action_items", prompt="列出待办事项 (谁/做什么/截止)", output_key="action_items", depends_on=["decisions"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.title }} ({{ inputs.date }})

**参会**: {{ inputs.attendees }}

##  讨论
{{ outputs.discussions }}

##  决策
{{ outputs.decisions }}

##  待办
{{ outputs.action_items }}
"""


# 5. code_review
class CodeReviewInput(BaseModel):
    pr_url: str = Field(default="", description="PR 链接")
    language: str = Field(default="Python")
    diff: str = Field(description="代码 diff")
    focus: str = Field(default="性能/可读/安全", description="关注点")


class CodeReviewSkeleton(BaseSkeleton):
    name = "code_review"
    description = "代码评审"
    category = "work"
    input_schema = CodeReviewInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="summary", prompt="总结这段 {{ inputs.language }} diff 的目的: {{ inputs.diff }}", output_key="summary"),
            SkeletonStep(name="issues", prompt="从 {{ inputs.focus }} 角度找问题, 标严重度 (高/中/低)", output_key="issues", depends_on=["summary"]),
            SkeletonStep(name="suggestions", prompt="给出具体修改建议和示例代码", output_key="suggestions", depends_on=["issues"]),
        ]

    def render_template(self) -> str:
        return """# Code Review

{{ outputs.summary }}

## ️ 问题
{{ outputs.issues }}

##  建议
{{ outputs.suggestions }}
"""


# 6. bug_analysis
class BugAnalysisInput(BaseModel):
    title: str
    description: str = Field(description="bug 描述")
    stack_trace: str = Field(default="", description="堆栈")


class BugAnalysisSkeleton(BaseSkeleton):
    name = "bug_analysis"
    description = "Bug 分析 (根因+修复)"
    category = "work"
    input_schema = BugAnalysisInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="reproduce", prompt="分析 bug 复现步骤和触发条件: {{ inputs.description }}", output_key="reproduce"),
            SkeletonStep(name="root_cause", prompt="基于堆栈 {{ inputs.stack_trace }} 和描述, 推断根因", output_key="root_cause", depends_on=["reproduce"]),
            SkeletonStep(name="fix", prompt="给出修复方案 (代码 + 单元测试)", output_key="fix", depends_on=["root_cause"]),
            SkeletonStep(name="prevention", prompt="如何防止类似 bug 再次发生", output_key="prevention", depends_on=["root_cause"]),
        ]

    def render_template(self) -> str:
        return """# Bug: {{ inputs.title }}

##  复现
{{ outputs.reproduce }}

##  根因
{{ outputs.root_cause }}

##  修复
{{ outputs.fix }}

##  预防
{{ outputs.prevention }}
"""


# 7. tech_research
class TechResearchInput(BaseModel):
    topic: str = Field(description="技术主题")
    use_case: str = Field(description="应用场景")
    constraints: str = Field(default="", description="约束")


class TechResearchSkeleton(BaseSkeleton):
    name = "tech_research"
    description = "技术调研"
    category = "work"
    input_schema = TechResearchInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="overview", prompt="介绍 {{ inputs.topic }} 的核心原理", output_key="overview"),
            SkeletonStep(name="compare", prompt="对比 3-5 个 {{ inputs.topic }} 相关方案, 给评分", output_key="compare", depends_on=["overview"]),
            SkeletonStep(name="recommend", prompt="针对场景 {{ inputs.use_case }} (约束: {{ inputs.constraints }}) 推荐方案", output_key="recommend", depends_on=["compare"]),
        ]

    def render_template(self) -> str:
        return """# 技术调研: {{ inputs.topic }}

##  原理
{{ outputs.overview }}

## ️ 对比
{{ outputs.compare }}

##  推荐
{{ outputs.recommend }}
"""


# 8. ppt_outline
class PPTOutlineInput(BaseModel):
    title: str
    audience: str = Field(default="管理层", description="受众")
    key_points: str = Field(description="核心要点 (逗号分隔)")


class PPTOutlineSkeleton(BaseSkeleton):
    name = "ppt_outline"
    description = "PPT 大纲 (结构+每页要点)"
    category = "work"
    input_schema = PPTOutlineInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="structure", prompt="为 PPT {{ inputs.title }} 设计结构 (开场-N-结尾), 受众: {{ inputs.audience }}", output_key="structure"),
            SkeletonStep(name="pages", prompt="基于核心要点 {{ inputs.key_points }} 写出每页的内容点", output_key="pages", depends_on=["structure"]),
        ]

    def render_template(self) -> str:
        return """# PPT 大纲: {{ inputs.title }}

##  结构
{{ outputs.structure }}

##  每页要点
{{ outputs.pages }}
"""


__all__ = [
    "OKRSkeleton", "ProjectProposalSkeleton", "WeeklyReportSkeleton",
    "MeetingMinutesSkeleton", "CodeReviewSkeleton", "BugAnalysisSkeleton",
    "TechResearchSkeleton", "PPTOutlineSkeleton",
]
