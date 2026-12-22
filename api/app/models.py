"""Define records for identity, knowledge, chat, tuition, enrolment, and payment."""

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


# Add owner-level cascade and indexing to records scoped to an account.
class Owned(Record):
    """Abstract base for records whose lifecycle belongs to a user account."""

    __abstract__ = True
    owner: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


# Knowledge sources are split into passage vectors for retrieval.
class Collection(Owned):
    """Named, owner-scoped folder for knowledge documents."""

    __tablename__ = "collections"
    __table_args__ = (UniqueConstraint("owner", "name"),)
    name: Mapped[str]
    color: Mapped[int]


class Source(Owned):
    """Versioned document or note used as an indexed knowledge source."""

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
    """Searchable source fragment paired with its embedding model and vector."""

    __tablename__ = "passages"
    source: Mapped[str] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), index=True
    )
    body: Mapped[str]
    embedding: Mapped[list] = mapped_column(Vector(512))
    model: Mapped[str]


# Conversation state and turns persist assistant progress across web and Telegram.
class Conversation(Owned):
    """Persisted assistant session, workflow state, and optional source context."""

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
    """One user/assistant exchange with channel, usage, and citation metadata."""

    channel: Mapped[str] = mapped_column(default="web")
    latency_ms: Mapped[int] = mapped_column(default=0)
    reference: Mapped[str | None]
    tokens: Mapped[int] = mapped_column(default=0)
    __tablename__ = "turns"
    usage: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    conversation: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str]
    answer: Mapped[str]
    mode: Mapped[str]
    citations: Mapped[list] = mapped_column(JSON)
    saved: Mapped[bool] = mapped_column(default=False)


# Family records link each learner to the parent account that manages enrolments.
class Student(Owned):
    """Parent-owned student profile with a supported school-year level."""

    __tablename__ = "students"
    name: Mapped[str]
    year: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (CheckConstraint("year between 1 and 6"),)


# Catalogue rows define lesson choices, capacity, and package eligibility.
class Subject(Record):
    """Active catalogue subject with English and Malay display names."""

    __tablename__ = "subjects"
    name: Mapped[str] = mapped_column(unique=True)
    malay: Mapped[str] = mapped_column(unique=True)
    active: Mapped[bool] = mapped_column(default=True)


class Class(Record):
    """Weekly subject session with year, tutor, schedule, and seat capacity."""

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
    """Monthly tuition plan with a price and maximum class count."""

    __tablename__ = "plans"
    name: Mapped[str] = mapped_column(unique=True)
    price: Mapped[int]
    limit: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (CheckConstraint('price>0 AND "limit">0'),)


class PlanSubject(Record):
    """Join row identifying a subject available in a tuition plan."""

    __tablename__ = "plan_subjects"
    plan: Mapped[str] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), index=True
    )
    subject: Mapped[str] = mapped_column(ForeignKey("subjects.id"))
    __table_args__ = (UniqueConstraint("plan", "subject"),)


# Enrolments store a quote snapshot and explicit lifecycle status for each booking.
# Enrolment rows snapshot a booking; item rows reserve its class slots.
class Enrolment(Owned):
    """Owner-scoped booking with immutable price details and lifecycle timestamps."""

    __tablename__ = "enrolments"
    renewal_of: Mapped[str | None] = mapped_column(
        ForeignKey("enrolments.id"), index=True
    )
    term_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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
    """Join row reserving one class slot for an enrolment."""

    __tablename__ = "enrolment_items"
    enrolment: Mapped[str] = mapped_column(ForeignKey("enrolments.id"), index=True)
    slot: Mapped[str] = mapped_column(ForeignKey("classes.id"), index=True)
    __table_args__ = (UniqueConstraint("enrolment", "slot"),)


# Payment events make provider callbacks idempotent and support notification history.
class Payment(Owned):
    """Owner-scoped payment and provider checkout state for one enrolment."""

    __tablename__ = "payments"
    enrolment: Mapped[str] = mapped_column(ForeignKey("enrolments.id"), unique=True)
    checkout: Mapped[str | None] = mapped_column(unique=True)
    url: Mapped[str | None]
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(default="PENDING")
    channel: Mapped[str]
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaymentEvent(Record):
    """Unique provider event used to safely ignore duplicate payment callbacks."""

    __tablename__ = "payment_events"
    event: Mapped[str] = mapped_column(unique=True)
    payment: Mapped[str] = mapped_column(ForeignKey("payments.id"))
    kind: Mapped[str]


class Notification(Owned):
    """Owner-scoped in-app message and external delivery state."""

    __tablename__ = "notifications"
    email_status: Mapped[str | None]
    retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    message: Mapped[str]
    reference: Mapped[str | None]
    read: Mapped[bool] = mapped_column(default=False)
    delivered: Mapped[bool] = mapped_column(default=False)


class Audit(Record):
    """Immutable record of an account action and its optional reference."""

    __tablename__ = "audit_logs"
    actor: Mapped[str] = mapped_column(ForeignKey("users.id"))
    description: Mapped[str]
    reference: Mapped[str | None]


class Ticket(Owned):
    """Parent support request and optional staff response."""

    __tablename__ = "tickets"
    question: Mapped[str]
    reply: Mapped[str | None]


class RenewalReminder(Record):
    """Separate real subscription decisions from short, demo-only reminders."""

    __tablename__ = "renewal_reminders"
    enrolment: Mapped[str] = mapped_column(
        ForeignKey("enrolments.id", ondelete="CASCADE")
    )
    test: Mapped[bool]
    due: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    notified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_status: Mapped[str] = mapped_column(default="scheduled")
    attempts: Mapped[int] = mapped_column(default=0)
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision: Mapped[str | None]
    __table_args__ = (UniqueConstraint("enrolment", "test"),)


class ModelRate(Record):
    """Company reporting rates in USD per million chat tokens."""

    __tablename__ = "model_rates"
    model: Mapped[str] = mapped_column(unique=True)
    prompt: Mapped[float]
    cached: Mapped[float]
    output: Mapped[float]
