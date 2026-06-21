"""Creative 骨架 (9 个): 小说大纲/短视频脚本/社媒/微信文章/营销/邮件/简历/演讲/通知."""

# noqa: A-G01 (god module by design)


from pydantic import BaseModel, Field
from mg.skeletons.base import BaseSkeleton, SkeletonStep


# 1. novel_outline
class NovelInput(BaseModel):
    genre: str = Field(default="科幻", description="类型")
    theme: str = Field(description="核心主题")
    length: str = Field(default="长篇", description="短篇/中篇/长篇")
    chapters: int = Field(default=20)


class NovelOutlineSkeleton(BaseSkeleton):
    name = "novel_outline"
    description = "小说大纲"
    category = "creative"
    input_schema = NovelInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="world", prompt="设计 {{ inputs.genre }} 小说世界设定, 主题: {{ inputs.theme }}", output_key="world"),
            SkeletonStep(name="characters", prompt="设计 3-5 个主要人物 (姓名+性格+动机)", output_key="characters", depends_on=["world"]),
            SkeletonStep(name="plot", prompt="设计主线剧情 (起承转合) 和副线", output_key="plot", depends_on=["characters"]),
            SkeletonStep(name="chapters", prompt="分 {{ inputs.chapters }} 章节, 写出每章标题和 1-2 句摘要", output_key="chapters", depends_on=["plot"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.genre }} 小说大纲

##  世界
{{ outputs.world }}

##  人物
{{ outputs.characters }}

##  主线
{{ outputs.plot }}

##  章节
{{ outputs.chapters }}
"""


# 2. short_video_script
class VideoScriptInput(BaseModel):
    topic: str
    duration_sec: int = Field(default=60, ge=15, le=300)
    platform: str = Field(default="抖音", description="抖音/快手/小红书/B站")


class ShortVideoScriptSkeleton(BaseSkeleton):
    name = "short_video_script"
    description = "短视频脚本"
    category = "creative"
    input_schema = VideoScriptInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="hook", prompt="为 {{ inputs.platform }} {{ inputs.duration_sec }}s 视频写 3 秒钩子 (前 3 秒决定留存)", output_key="hook"),
            SkeletonStep(name="body", prompt="写出主体内容 (分段 + 镜头)", output_key="body", depends_on=["hook"]),
            SkeletonStep(name="ending", prompt="设计结尾 (互动引导/反转/金句)", output_key="ending", depends_on=["body"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.topic }} · {{ inputs.duration_sec }}s 脚本

##  钩子 (0-3s)
{{ outputs.hook }}

##  主体
{{ outputs.body }}

##  结尾
{{ outputs.ending }}
"""


# 3. social_media_post
class SocialPostInput(BaseModel):
    platform: str = Field(default="小红书")
    topic: str
    style: str = Field(default="种草", description="种草/科普/吐槽/分享")


class SocialMediaPostSkeleton(BaseSkeleton):
    name = "social_media_post"
    description = "社媒贴文"
    category = "creative"
    input_schema = SocialPostInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="title", prompt="为 {{ inputs.platform }} 写 5 个爆款标题 ({{ inputs.style }} 风格)", output_key="title"),
            SkeletonStep(name="content", prompt="写正文, 用 emoji 分段, 加 #tag 建议", output_key="content", depends_on=["title"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.platform }} 帖子

## 标题候选
{{ outputs.title }}

## 正文
{{ outputs.content }}
"""


# 4. wechat_article
class WechatArticleInput(BaseModel):
    topic: str
    target_audience: str = Field(default="技术从业者")
    style: str = Field(default="深度", description="深度/快讯/教程/观点")


class WechatArticleSkeleton(BaseSkeleton):
    name = "wechat_article"
    description = "微信公众号文章"
    category = "creative"
    input_schema = WechatArticleInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="title", prompt="为公众号写 5 个标题 ({{ inputs.style }} 风格, 受众: {{ inputs.target_audience }})", output_key="title"),
            SkeletonStep(name="outline", prompt="设计文章大纲 (引言-主体-结论)", output_key="outline"),
            SkeletonStep(name="body", prompt="写完整正文 ({{ inputs.style }} 风格, 1500 字内)", output_key="body", depends_on=["outline"]),
        ]

    def render_template(self) -> str:
        return """# 微信文章: {{ inputs.topic }}

## 标题候选
{{ outputs.title }}

## 正文
{{ outputs.body }}
"""


# 5. marketing_copy
class MarketingInput(BaseModel):
    product: str
    target: str = Field(description="目标人群")
    channel: str = Field(default="朋友圈", description="朋友圈/小红书/微博/抖音")


class MarketingCopySkeleton(BaseSkeleton):
    name = "marketing_copy"
    description = "营销文案"
    category = "creative"
    input_schema = MarketingInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="hook", prompt="为 {{ inputs.product }} 写 3 条 {{ inputs.channel }} 文案, 痛点+利益+行动", output_key="hook"),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.product }} 文案

{{ outputs.hook }}
"""


# 6. email
class EmailInput(BaseModel):
    purpose: str = Field(description="邮件目的")
    recipient: str = Field(description="收件人/角色")
    key_points: str = Field(description="要点")


class EmailSkeleton(BaseSkeleton):
    name = "email"
    description = "商务邮件"
    category = "creative"
    input_schema = EmailInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="subject", prompt="写 3 个邮件主题 (清晰+不绕弯)", output_key="subject"),
            SkeletonStep(name="body", prompt="基于 {{ inputs.key_points }} 写正式商务邮件 (问候+目的+要点+CTA+署名)", output_key="body", depends_on=["subject"]),
        ]

    def render_template(self) -> str:
        return """**收件人**: {{ inputs.recipient }}

## 主题
{{ outputs.subject }}

## 正文
{{ outputs.body }}
"""


# 7. resume
class ResumeInput(BaseModel):
    name: str
    years: int = Field(default=3, description="工作年限")
    target: str = Field(description="目标岗位")
    highlights: str = Field(description="亮点 (项目/技能/成就)")


class ResumeSkeleton(BaseSkeleton):
    name = "resume"
    description = "简历 (STAR 法则)"
    category = "creative"
    input_schema = ResumeInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="summary", prompt="为 {{ inputs.name }} 写 100 字专业概要 ({{ inputs.years }} 年经验, 目标 {{ inputs.target }})", output_key="summary"),
            SkeletonStep(name="projects", prompt="基于亮点 {{ inputs.highlights }} 写出 3 个项目 (STAR 法则: 情境/任务/行动/结果)", output_key="projects"),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.name }} - {{ inputs.target }}

## 概要
{{ outputs.summary }}

## 项目经历
{{ outputs.projects }}
"""


# 8. speech
class SpeechInput(BaseModel):
    occasion: str = Field(description="场合 (婚礼/年会/毕业/技术分享)")
    duration_min: int = Field(default=5, ge=1, le=60)
    tone: str = Field(default="真诚", description="真诚/幽默/激励/庄重")
    key_points: str = Field(default="")


class SpeechSkeleton(BaseSkeleton):
    name = "speech"
    description = "演讲稿"
    category = "creative"
    input_schema = SpeechInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="structure", prompt="为 {{ inputs.occasion }} ({{ inputs.duration_min }} 分钟, {{ inputs.tone }}) 设计演讲结构 (开场-主体-金句-结尾)", output_key="structure"),
            SkeletonStep(name="draft", prompt="基于要点 {{ inputs.key_points }} 写完整演讲稿", output_key="draft", depends_on=["structure"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.occasion }} 演讲稿 ({{ inputs.duration_min }} 分钟)

{{ outputs.draft }}
"""


# 9. announcement
class AnnouncementInput(BaseModel):
    title: str
    change: str = Field(description="变更内容")
    impact: str = Field(default="", description="影响范围")
    effective_date: str = Field(default="")


class AnnouncementSkeleton(BaseSkeleton):
    name = "announcement"
    description = "公告/通知"
    category = "creative"
    input_schema = AnnouncementInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="body", prompt="写正式公告: {{ inputs.change }} (影响: {{ inputs.impact }}, 生效: {{ inputs.effective_date }})", output_key="body"),
            SkeletonStep(name="faq", prompt="生成 3 个常见问题解答", output_key="faq", depends_on=["body"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.title }}

{{ outputs.body }}

## 常见问题
{{ outputs.faq }}
"""


__all__ = [
    "NovelOutlineSkeleton", "ShortVideoScriptSkeleton", "SocialMediaPostSkeleton",
    "WechatArticleSkeleton", "MarketingCopySkeleton", "EmailSkeleton",
    "ResumeSkeleton", "SpeechSkeleton", "AnnouncementSkeleton",
]
