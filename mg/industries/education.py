"""MG 行业方案 - 教育 MG (W42 #18 故事 5).

行业特点:
    - 课程管理 (K12/职教/兴趣)
    - 学员管理 (报名/续费/分级)
    - 作业 + 提交 + 批改
    - 答疑 + 1v1
    - 学习报告 (家长)
    - 多媒体课件 (视频/PPT/代码)

方案组件:
    - 25+ 教育 skeleton
    - 4 persona (老师型/学生型/家长型/教务型)
    - 1 部署包
    - 1 培训视频
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Optional


class CourseStatus(str, Enum):
    """课程状态."""
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    ENDED = "ended"


class CourseLevel(str, Enum):
    """课程等级."""
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class GradeStatus(str, Enum):
    """批改状态."""
    PENDING = "pending"
    GRADING = "grading"
    GRADED = "graded"
    RETURNED = "returned"


@dataclass
class Course:
    """课程."""
    id: str
    name: str
    teacher: str
    level: CourseLevel = CourseLevel.BEGINNER
    lessons: int = 0
    status: CourseStatus = CourseStatus.DRAFT
    price: float = 0.0
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Student:
    """学生."""
    id: str
    name: str
    age: int = 0
    enrolled_courses: list[str] = field(default_factory=list)
    parent_contact: str = ""
    progress: dict[str, float] = field(default_factory=dict)


@dataclass
class Homework:
    """作业."""
    id: str
    course_id: str
    title: str
    due_date: datetime
    due_days: int = 7
    description: str = ""
    total_score: float = 100.0


@dataclass
class Submission:
    """作业提交."""
    id: str
    homework_id: str
    student_id: str
    code: str = ""
    answer: str = ""
    submitted_at: datetime = field(default_factory=datetime.now)
    grade: Optional[float] = None
    feedback: str = ""
    status: GradeStatus = GradeStatus.PENDING


@dataclass
class QA:
    """答疑."""
    id: str
    course_id: str
    student_id: str
    question: str
    answer: str = ""
    answered_at: Optional[datetime] = None
    rating: float = 0.0


class EducationMG:
    """教育 MG 主入口."""

    def __init__(self) -> None:
        self.courses: dict[str, Course] = {}
        self.students: dict[str, Student] = {}
        self.homeworks: dict[str, Homework] = {}
        self.submissions: dict[str, Submission] = {}
        self.qas: dict[str, QA] = {}
        self._next_id = 1

    def _id(self) -> str:
        i = self._next_id
        self._next_id += 1
        return f"edu{i}"

    def create_course(
        self, name: str, teacher: str, level: str = "beginner", lessons: int = 12,
        price: float = 0.0,
    ) -> Course:
        """创建课程."""
        c = Course(
            id=self._id(),
            name=name, teacher=teacher,
            level=CourseLevel(level),
            lessons=lessons,
            price=price,
            status=CourseStatus.ACTIVE,
            start_date=datetime.now(),
        )
        self.courses[c.id] = c
        return c

    def enroll(self, course: Course, name: str, age: int = 10,
               parent_contact: str = "") -> Student:
        """报名."""
        s = Student(
            id=self._id(), name=name, age=age, parent_contact=parent_contact,
        )
        s.enrolled_courses.append(course.id)
        self.students[s.id] = s
        return s

    def assign_homework(self, course: Course, title: str, due_days: int = 7,
                         description: str = "", total_score: float = 100.0) -> Homework:
        """布置作业."""
        h = Homework(
            id=self._id(),
            course_id=course.id,
            title=title,
            due_date=datetime.now() + timedelta(days=due_days),
            due_days=due_days,
            description=description,
            total_score=total_score,
        )
        self.homeworks[h.id] = h
        return h

    def submit_homework(self, hw: Homework, student: Student,
                        code: str = "", answer: str = "") -> Submission:
        """提交作业 (mock 评分: code 长度 / 10)."""
        s = Submission(
            id=self._id(),
            homework_id=hw.id,
            student_id=student.id,
            code=code,
            answer=answer,
        )
        # mock 评分
        if code:
            s.grade = min(hw.total_score, len(code) / 10)
            s.status = GradeStatus.GRADED
        else:
            s.grade = min(hw.total_score, len(answer) / 5)
            s.status = GradeStatus.GRADED
        s.feedback = f"代码长度 {len(code)} 字符, 评分 {s.grade}"
        self.submissions[s.id] = s
        return s

    def ask_question(self, course_id: str, student_id: str, question: str) -> QA:
        """提问."""
        q = QA(id=self._id(), course_id=course_id, student_id=student_id, question=question)
        self.qas[q.id] = q
        return q

    def answer_question(self, qa: QA, answer: str) -> QA:
        """回答."""
        qa.answer = answer
        qa.answered_at = datetime.now()
        return qa

    def get_progress(self, student: Student, course_id: str) -> float:
        """学习进度."""
        return student.progress.get(course_id, 0.0)


__all__ = [
    "CourseStatus", "CourseLevel", "GradeStatus",
    "Course", "Student", "Homework", "Submission", "QA", "EducationMG",
]
