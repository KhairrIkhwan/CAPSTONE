from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Record


class Owned(Record):
    __abstract__ = True
    owner: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class Collection(Owned):
    __tablename__ = "collections"
    __table_args__ = (UniqueConstraint("owner", "name"),)
    name: Mapped[str]
    color: Mapped[int]


class Source(Owned):
    version: Mapped[int] = mapped_column(default=1)
    active: Mapped[bool] = mapped_column(default=True)
    scope: Mapped[str] = mapped_column(default="family")
    __tablename__ = "sources"
    collection: Mapped[str] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str]
    kind: Mapped[str]
    body: Mapped[str]


class Passage(Record):
    __tablename__ = "passages"
    source: Mapped[str] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), index=True
    )
    body: Mapped[str]
    embedding: Mapped[list] = mapped_column(Vector(512))
    model: Mapped[str]


class Conversation(Owned):
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    archived: Mapped[bool] = mapped_column(default=False)
    __tablename__ = "conversations"
    title: Mapped[str]
    collection: Mapped[str | None] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE")
    )
    source: Mapped[str | None] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE")
    )


class Turn(Record):
    channel: Mapped[str] = mapped_column(default="web")
    latency_ms: Mapped[int] = mapped_column(default=0)
    reference: Mapped[str | None]
    tokens: Mapped[int] = mapped_column(default=0)
    __tablename__ = "turns"
    conversation: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str]
    answer: Mapped[str]
    mode: Mapped[str]
    citations: Mapped[list] = mapped_column(JSON)
    saved: Mapped[bool] = mapped_column(default=False)


class Student(Owned):
    __tablename__ = "students"
    name: Mapped[str]
    year: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (CheckConstraint("year between 1 and 6"),)


class Subject(Record):
    __tablename__ = "subjects"
    name: Mapped[str] = mapped_column(unique=True)
    malay: Mapped[str] = mapped_column(unique=True)
    active: Mapped[bool] = mapped_column(default=True)


class Class(Record):
    __tablename__ = "classes"
    subject: Mapped[str] = mapped_column(ForeignKey("subjects.id"), index=True)
    year: Mapped[int]
    tutor: Mapped[str]
    day: Mapped[int]
    start: Mapped[str]
    capacity: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (
        CheckConstraint(
            "capacity > 0 AND day between 0 and 6 AND year between 1 and 6"
        ),
        UniqueConstraint("subject", "year", "day", "start"),
    )


class Plan(Record):
    __tablename__ = "plans"
    name: Mapped[str] = mapped_column(unique=True)
    price: Mapped[int]
    limit: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (CheckConstraint('price>0 AND "limit">0'),)


class PlanSubject(Record):
    __tablename__ = "plan_subjects"
    plan: Mapped[str] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), index=True
    )
    subject: Mapped[str] = mapped_column(ForeignKey("subjects.id"))
    __table_args__ = (UniqueConstraint("plan", "subject"),)


class Enrolment(Owned):
    __tablename__ = "enrolments"
    reference: Mapped[str] = mapped_column(unique=True)
    student: Mapped[str] = mapped_column(ForeignKey("students.id"), index=True)
    plan: Mapped[str] = mapped_column(ForeignKey("plans.id"))
    status: Mapped[str] = mapped_column(index=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    amount: Mapped[int]
    request_key: Mapped[str]
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("owner", "request_key"),
        CheckConstraint(
            "status in ('PENDING_PAYMENT','CONFIRMED','PAYMENT_FAILED','EXPIRED','CANCELLED','COMPLETED')"
        ),
    )


class EnrolmentItem(Record):
    __tablename__ = "enrolment_items"
    enrolment: Mapped[str] = mapped_column(ForeignKey("enrolments.id"), index=True)
    slot: Mapped[str] = mapped_column(ForeignKey("classes.id"), index=True)
    __table_args__ = (UniqueConstraint("enrolment", "slot"),)


class Payment(Owned):
    __tablename__ = "payments"
    enrolment: Mapped[str] = mapped_column(ForeignKey("enrolments.id"), unique=True)
    checkout: Mapped[str | None] = mapped_column(unique=True)
    url: Mapped[str | None]
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(default="PENDING")
    channel: Mapped[str]
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaymentEvent(Record):
    __tablename__ = "payment_events"
    event: Mapped[str] = mapped_column(unique=True)
    payment: Mapped[str] = mapped_column(ForeignKey("payments.id"))
    kind: Mapped[str]


class Notification(Owned):
    __tablename__ = "notifications"
    message: Mapped[str]
    reference: Mapped[str | None]
    read: Mapped[bool] = mapped_column(default=False)
    delivered: Mapped[bool] = mapped_column(default=False)


class Audit(Record):
    __tablename__ = "audit_logs"
    actor: Mapped[str] = mapped_column(ForeignKey("users.id"))
    description: Mapped[str]
    reference: Mapped[str | None]


class Ticket(Owned):
    __tablename__ = "tickets"
    question: Mapped[str]
    reply: Mapped[str | None]
