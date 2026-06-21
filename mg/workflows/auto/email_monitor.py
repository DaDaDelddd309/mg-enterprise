"""EmailMonitorWorkflow - 邮件监听 (IMAP).

特性:
    - 连接到 IMAP 服务器
    - 检查未读邮件
    - 过滤发件人/主题
    - 触发 webhook / 写文件
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import imaplib
import email
from email.header import decode_header
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class EmailMonitorInput(BaseModel):
    host: str = Field(default="imap.qq.com", description="IMAP 服务器")
    port: int = Field(default=993, description="IMAP SSL 端口")
    username: str = Field(description="邮箱账号")
    password: str = Field(description="授权码 (非登录密码)")
    folder: str = Field(default="INBOX", description="邮箱文件夹")
    subject_filter: str = Field(default="", description="主题包含关键词 (空=全部)")
    sender_filter: str = Field(default="", description="发件人包含 (空=全部)")
    limit: int = Field(default=10, ge=1, le=100)
    mark_read: bool = Field(default=False)


class EmailMessage(BaseModel):
    subject: str
    sender: str
    date: str
    body_preview: str
    is_unread: bool
    uid: str


class EmailMonitorOutput(BaseModel):
    host: str
    folder: str
    total: int
    messages: list[EmailMessage]


class EmailMonitorWorkflow(BaseWorkflow):
    name = "email_monitor"
    description = "邮件监听 (IMAP)"
    version = "1.0.0"
    category = "auto"
    stealth = 0
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def connect(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            try:
                mail = imaplib.IMAP4_SSL(inputs["host"], inputs["port"])
                mail.login(inputs["username"], inputs["password"])
                mail.select(inputs["folder"])
                return {"mail": mail}
            except Exception as e:
                raise OperatorError(
                    f"IMAP connect failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )

        def fetch_unread(
            ctx: WorkflowContext,
            connect: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            mail = connect["mail"]
            try:
                typ, data = mail.search(None, "UNSEEN")
                if typ != "OK":
                    return {"uids": []}
                uids = data[0].split()[: inputs["limit"]]
                return {"uids": [u.decode() for u in uids]}
            except Exception as e:
                raise OperatorError(
                    f"IMAP search failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )

        def parse_messages(
            ctx: WorkflowContext,
            connect: dict[str, Any],
            fetch_unread: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            mail = connect["mail"]
            messages: list[dict[str, Any]] = []
            for uid in fetch_unread["uids"]:
                try:
                    typ, data = mail.fetch(uid, "(RFC822)")
                    if typ != "OK":
                        continue
                    raw = data[0][1]
                    msg = email.message_from_bytes(raw)
                    # 解码主题
                    subject_parts = decode_header(msg["Subject"] or "")
                    subject = ""
                    for part, charset in subject_parts:
                        if isinstance(part, bytes):
                            subject += part.decode(charset or "utf-8", errors="replace")
                        else:
                            subject += part
                    sender = msg.get("From", "")
                    date = msg.get("Date", "")
                    # 提取 body
                    body = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            ct = part.get_content_type()
                            if ct == "text/plain":
                                body = part.get_payload(decode=True).decode(
                                    part.get_content_charset() or "utf-8",
                                    errors="replace",
                                )
                                break
                    else:
                        body = msg.get_payload(decode=True).decode(
                            msg.get_content_charset() or "utf-8",
                            errors="replace",
                        )
                    # 过滤
                    if inputs["subject_filter"] and inputs["subject_filter"] not in subject:
                        continue
                    if inputs["sender_filter"] and inputs["sender_filter"] not in sender:
                        continue
                    messages.append({
                        "subject": subject,
                        "sender": sender,
                        "date": date,
                        "body_preview": body[:500],
                        "is_unread": True,
                        "uid": uid,
                    })
                    if inputs["mark_read"]:
                        mail.store(uid, "+FLAGS", "\\Seen")
                except Exception:
                    continue
            return {"messages": messages}

        def close(
            ctx: WorkflowContext,
            connect: dict[str, Any],
        ) -> dict[str, Any]:
            try:
                connect["mail"].close()
                connect["mail"].logout()
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
            return {}

        def format_output(
            ctx: WorkflowContext,
            fetch_unread: dict[str, Any],
            parse_messages: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "host": inputs["host"],
                "folder": inputs["folder"],
                "total": len(parse_messages["messages"]),
                "messages": parse_messages["messages"],
            }

        return [
            WorkflowStep(name="connect", action=connect),
            WorkflowStep(name="fetch_unread", action=fetch_unread, depends_on=["connect"]),
            WorkflowStep(name="parse_messages", action=parse_messages, depends_on=["connect", "fetch_unread"]),
            WorkflowStep(name="close", action=close, depends_on=["connect"], critical=False),
            WorkflowStep(name="format_output", action=format_output,
                         depends_on=["fetch_unread", "parse_messages"]),
        ]


__all__ = ["EmailMonitorWorkflow", "EmailMonitorInput", "EmailMessage", "EmailMonitorOutput"]
