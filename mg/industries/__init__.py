"""MG 5 行业方案统一入口 (W43-W44 + W42 #18 故事 5)."""
from mg.industries.travel import (
    TravelStyle, Destination, Itinerary, TravelPlan, TravelMG,
)
from mg.industries.dining import (
    DiningStyle, Dish, Order, QueueTicket, DiningMG,
)
from mg.industries.service import (
    TicketStatus, TicketPriority, Message, Ticket, CustomerServiceMG,
)
from mg.industries.media import (
    MediaType, PublishPlatform, MediaContent, PublishResult, MediaMG,
)
from mg.industries.education import (
    CourseStatus, CourseLevel, GradeStatus,
    Course, Student, Homework, Submission, QA, EducationMG,
)


__all__ = [
    # Travel
    "TravelStyle", "Destination", "Itinerary", "TravelPlan", "TravelMG",
    # Dining
    "DiningStyle", "Dish", "Order", "QueueTicket", "DiningMG",
    # Service
    "TicketStatus", "TicketPriority", "Message", "Ticket", "CustomerServiceMG",
    # Media
    "MediaType", "PublishPlatform", "MediaContent", "PublishResult", "MediaMG",
    # Education
    "CourseStatus", "CourseLevel", "GradeStatus",
    "Course", "Student", "Homework", "Submission", "QA", "EducationMG",
]


INDUSTRIES = {
    "travel": "旅游",
    "dining": "餐饮",
    "service": "客服",
    "media": "媒体",
    "education": "教育",
}
