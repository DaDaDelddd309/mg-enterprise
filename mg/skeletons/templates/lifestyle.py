"""Lifestyle 骨架 (8 个): 旅游/美食/城市指南/晚间/购物/礼物/健康/日记."""

# noqa: A-G01 (god module by design)


from pydantic import BaseModel, Field
from mg.skeletons.base import BaseSkeleton, SkeletonStep


# ==========================================================
# 1. travel_plan_3days - 3 天旅游计划
# ==========================================================
class TravelInput(BaseModel):
    destination: str = Field(description="目的地")
    days: int = Field(default=3, ge=1, le=14)
    budget: str = Field(default="中等", description="预算: 低/中/高")
    preferences: str = Field(default="", description="偏好 (如: 历史/美食/自然/购物)")


class TravelPlan3DaysSkeleton(BaseSkeleton):
    name = "travel_plan_3days"
    description = "3 天旅游计划"
    category = "lifestyle"
    output_format = "markdown"
    input_schema = TravelInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(
                name="overview",
                prompt="为 {{ inputs.destination }} 写一段 {{ inputs.days }} 天旅游概览, 预算 {{ inputs.budget }}",
                output_key="overview",
            ),
            SkeletonStep(
                name="day_by_day",
                prompt="为 {{ inputs.destination }} 规划 {{ inputs.days }} 天每日行程 (景点+美食+住宿)",
                output_key="itinerary",
                depends_on=["overview"],
            ),
            SkeletonStep(
                name="tips",
                prompt="给出 {{ inputs.destination }} 旅游实用贴士 (交通/天气/注意事项), 偏好: {{ inputs.preferences }}",
                output_key="tips",
                depends_on=["overview"],
            ),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.destination }} {{ inputs.days }} 日游

## 概览
{{ outputs.overview }}

## 每日行程
{{ outputs.itinerary }}

## 实用贴士
{{ outputs.tips }}
"""


# ==========================================================
# 2. foodie_map - 美食地图
# ==========================================================
class FoodieInput(BaseModel):
    city: str
    cuisines: str = Field(default="", description="偏好菜系")
    meal_types: list[str] = Field(default=["早餐", "午餐", "下午茶", "晚餐"])


class FoodieMapSkeleton(BaseSkeleton):
    name = "foodie_map"
    description = "美食地图 (按区域+餐次)"
    category = "lifestyle"
    input_schema = FoodieInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="districts", prompt="列出 {{ inputs.city }} 主要美食区域, 菜系: {{ inputs.cuisines }}", output_key="districts"),
            SkeletonStep(name="restaurants", prompt="为 {{ inputs.city }} 推荐 {{ inputs.meal_types }} 各 2-3 家餐厅", output_key="restaurants", depends_on=["districts"]),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.city }} 美食地图

## 区域
{{ outputs.districts }}

## 推荐
{{ outputs.restaurants }}
"""


# ==========================================================
# 3. city_guide - 城市指南
# ==========================================================
class CityGuideInput(BaseModel):
    city: str
    duration_days: int = 2


class CityGuideSkeleton(BaseSkeleton):
    name = "city_guide"
    description = "城市综合指南"
    category = "lifestyle"
    input_schema = CityGuideInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="highlights", prompt="{{ inputs.city }} 必去景点 TOP 10", output_key="highlights"),
            SkeletonStep(name="food", prompt="{{ inputs.city }} 必吃美食", output_key="food"),
            SkeletonStep(name="transport", prompt="{{ inputs.city }} 交通指南", output_key="transport"),
            SkeletonStep(name="culture", prompt="{{ inputs.city }} 文化与注意事项", output_key="culture"),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.city }} 城市指南

## 景点
{{ outputs.highlights }}

## 美食
{{ outputs.food }}

## 交通
{{ outputs.transport }}

## 文化
{{ outputs.culture }}
"""


# ==========================================================
# 4. evening_summary - 晚间总结
# ==========================================================
class EveningInput(BaseModel):
    today_done: str = Field(description="今天做的事")
    tomorrow_plan: str = Field(description="明天计划")


class EveningSummarySkeleton(BaseSkeleton):
    name = "evening_summary"
    description = "晚间总结 (回顾+明日计划)"
    category = "lifestyle"
    input_schema = EveningInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="highlights", prompt="总结今天 {{ inputs.today_done }} 的 3 个亮点", output_key="highlights"),
            SkeletonStep(name="improvements", prompt="分析今天可改进的 1-2 点", output_key="improvements"),
            SkeletonStep(name="tomorrow", prompt="细化明天计划: {{ inputs.tomorrow_plan }}, 给优先级", output_key="tomorrow"),
        ]

    def render_template(self) -> str:
        return """# 晚间总结

## 今天亮点
{{ outputs.highlights }}

## 可改进
{{ outputs.improvements }}

## 明天计划
{{ outputs.tomorrow }}
"""


# ==========================================================
# 5. shopping_list - 购物清单
# ==========================================================
class ShoppingInput(BaseModel):
    occasion: str = Field(description="场合 (如: 露营/家庭聚餐/旅行)")
    people_count: int = Field(default=2, ge=1)
    budget: str = Field(default="中等")


class ShoppingListSkeleton(BaseSkeleton):
    name = "shopping_list"
    description = "购物清单 (按场合)"
    category = "lifestyle"
    input_schema = ShoppingInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="items", prompt="为 {{ inputs.occasion }} ({{ inputs.people_count }} 人, 预算 {{ inputs.budget }}) 列出采购清单, 按类别", output_key="items"),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.occasion }} 采购清单 ({{ inputs.people_count }} 人)

{{ outputs.items }}
"""


# ==========================================================
# 6. gift_recommendation - 礼物推荐
# ==========================================================
class GiftInput(BaseModel):
    recipient: str = Field(description="收礼人 (如: 父亲/女友/同事)")
    age: int = Field(default=30, ge=1)
    occasion: str = Field(default="生日")
    budget: str = Field(default="中等")


class GiftRecommendationSkeleton(BaseSkeleton):
    name = "gift_recommendation"
    description = "礼物推荐"
    category = "lifestyle"
    input_schema = GiftInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="recommend", prompt="为 {{ inputs.age }} 岁 {{ inputs.recipient }} ({{ inputs.occasion }}, 预算 {{ inputs.budget }}) 推荐 5 份礼物, 写明理由", output_key="recommend"),
        ]

    def render_template(self) -> str:
        return """# 礼物推荐: {{ inputs.recipient }} ({{ inputs.occasion }})

{{ outputs.recommend }}
"""


# ==========================================================
# 7. health_log - 健康日志
# ==========================================================
class HealthLogInput(BaseModel):
    date: str = Field(description="日期 (YYYY-MM-DD)")
    sleep_hours: float = Field(default=7.0)
    exercise: str = Field(default="")
    mood: str = Field(default="一般", description="很好/好/一般/差/很差")
    meals: str = Field(default="")
    symptoms: str = Field(default="", description="不适症状")


class HealthLogSkeleton(BaseSkeleton):
    name = "health_log"
    description = "健康日志 + AI 建议"
    category = "lifestyle"
    input_schema = HealthLogInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="analysis", prompt="分析 {{ inputs.date }} 健康数据: 睡眠 {{ inputs.sleep_hours }}h, 运动 {{ inputs.exercise }}, 情绪 {{ inputs.mood }}, 症状 {{ inputs.symptoms }}", output_key="analysis"),
            SkeletonStep(name="suggestions", prompt="基于上面分析给出 3-5 条健康建议", output_key="suggestions", depends_on=["analysis"]),
        ]

    def render_template(self) -> str:
        return """# 健康日志 {{ inputs.date }}

## 数据分析
{{ outputs.analysis }}

## 建议
{{ outputs.suggestions }}
"""


# ==========================================================
# 8. diary - 日记
# ==========================================================
class DiaryInput(BaseModel):
    date: str = Field(description="日期")
    content: str = Field(description="今天想记录的事")
    mood: str = Field(default="一般")


class DiarySkeleton(BaseSkeleton):
    name = "diary"
    description = "日记 (含 AI 感悟)"
    category = "lifestyle"
    input_schema = DiaryInput

    def define_pipeline(self) -> list[SkeletonStep]:
        return [
            SkeletonStep(name="summary", prompt="用诗意的语言总结日记: {{ inputs.content }}", output_key="summary"),
            SkeletonStep(name="insight", prompt="从 {{ inputs.content }} 中提炼 1 句感悟", output_key="insight"),
        ]

    def render_template(self) -> str:
        return """# {{ inputs.date }} - 心情: {{ inputs.mood }}

{{ inputs.content }}

---

## 诗意总结
{{ outputs.summary }}

> {{ outputs.insight }}
"""


__all__ = [
    "TravelPlan3DaysSkeleton", "FoodieMapSkeleton", "CityGuideSkeleton",
    "EveningSummarySkeleton", "ShoppingListSkeleton", "GiftRecommendationSkeleton",
    "HealthLogSkeleton", "DiarySkeleton",
]
