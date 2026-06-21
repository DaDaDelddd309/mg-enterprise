"""MG 4 行业方案 - 客服 MG (W44)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class TicketStatus(str, Enum):
    """工单状态."""
    NEW = "new"
    OPEN = "open"
    PENDING = "pending"
    SOLVED = "solved"
    CLOSED = "closed"


class TicketPriority(str, Enum):
    """工单优先级."""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


@dataclass
class Message:
    """消息."""
    channel: str  # email/sms/web/im
    content: str
    sender: str
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Ticket:
    """工单."""
    id: str
    subject: str
    status: TicketStatus = TicketStatus.NEW
    priority: TicketPriority = TicketPriority.NORMAL
    messages: list[Message] = field(default_factory=list)
    assignee: str = ""
    sla_hours: int = 24
    created_at: datetime = field(default_factory=datetime.now)
    closed_at: Optional[datetime] = None

    def add_message(self, msg: Message) -> None:
        self.messages.append(msg)

    def age_hours(self) -> float:
        return (datetime.now() - self.created_at).total_seconds() / 3600

    def sla_remaining_hours(self) -> float:
        return max(0, self.sla_hours - self.age_hours())


class CustomerServiceMG:
    """客服 MG 主入口."""

    def __init__(self) -> None:
        self.tickets: list[Ticket] = []
        self.knowledge_base: list[dict[str, Any]] = []

    def ingest(self, msg: Message) -> Ticket:
        """接入消息 - 创建或匹配工单."""
        t = Ticket(
            id=f"t{len(self.tickets)+1}",
            subject=msg.content[:50],
        )
        t.add_message(msg)
        self.tickets.append(t)
        return t

    def search_kb(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        """搜索知识库."""
        return [{"q": query, "score": 0.9}] * min(top_k, 1)

    def assign(self, ticket: Ticket, agent: str) -> None:
        """分配坐席."""
        ticket.assignee = agent
        ticket.status = TicketStatus.OPEN

    def escalate(self, ticket: Ticket) -> None:
        """升级."""
        ticket.priority = TicketPriority.URGENT

    def auto_reply(self, ticket: Ticket) -> Optional[Message]:
        """自动回复."""
        return Message(
            channel="auto",
            content=f"工单 {ticket.id} 已接收, 我们会尽快处理",
            sender="MG Bot",
        )


__all__ = [
    "TicketStatus", "TicketPriority", "Message", "Ticket", "CustomerServiceMG",
]
