"""注册所有内置骨架."""

# noqa: A-G01 (god module by design)


from mg.skeletons.templates.lifestyle import (
    TravelPlan3DaysSkeleton, FoodieMapSkeleton, CityGuideSkeleton,
    EveningSummarySkeleton, ShoppingListSkeleton, GiftRecommendationSkeleton,
    HealthLogSkeleton, DiarySkeleton,
)
from mg.skeletons.templates.work import (
    OKRSkeleton, ProjectProposalSkeleton, WeeklyReportSkeleton,
    MeetingMinutesSkeleton, CodeReviewSkeleton, BugAnalysisSkeleton,
    TechResearchSkeleton, PPTOutlineSkeleton,
)
from mg.skeletons.templates.learning import (
    StudyPlanSkeleton, BookSummarySkeleton, CourseNotesSkeleton,
    LanguageLearningSkeleton, SkillSkeleton, ReviewSessionSkeleton,
    ConceptCardSkeleton, QuickNoteSkeleton,
)
from mg.skeletons.templates.creative import (
    NovelOutlineSkeleton, ShortVideoScriptSkeleton, SocialMediaPostSkeleton,
    WechatArticleSkeleton, MarketingCopySkeleton, EmailSkeleton,
    ResumeSkeleton, SpeechSkeleton, AnnouncementSkeleton,
)


ALL_SKELETONS = [
    # lifestyle (8)
    TravelPlan3DaysSkeleton, FoodieMapSkeleton, CityGuideSkeleton,
    EveningSummarySkeleton, ShoppingListSkeleton, GiftRecommendationSkeleton,
    HealthLogSkeleton, DiarySkeleton,
    # work (8)
    OKRSkeleton, ProjectProposalSkeleton, WeeklyReportSkeleton,
    MeetingMinutesSkeleton, CodeReviewSkeleton, BugAnalysisSkeleton,
    TechResearchSkeleton, PPTOutlineSkeleton,
    # learning (8)
    StudyPlanSkeleton, BookSummarySkeleton, CourseNotesSkeleton,
    LanguageLearningSkeleton, SkillSkeleton, ReviewSessionSkeleton,
    ConceptCardSkeleton, QuickNoteSkeleton,
    # creative (9)
    NovelOutlineSkeleton, ShortVideoScriptSkeleton, SocialMediaPostSkeleton,
    WechatArticleSkeleton, MarketingCopySkeleton, EmailSkeleton,
    ResumeSkeleton, SpeechSkeleton, AnnouncementSkeleton,
]


def register_all() -> dict[str, type]:
    """注册到全局 Registry."""
    from mg.skeletons.registry import SkeletonRegistry
    reg = SkeletonRegistry()
    for cls in ALL_SKELETONS:
        reg.register(cls)
    return {cls.name: cls for cls in ALL_SKELETONS}


__all__ = ["ALL_SKELETONS", "register_all"]
