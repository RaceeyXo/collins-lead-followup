"""Database tables and the enums they use.

On Postgres the tables come from supabase/migrations, which also turns on row level
security. A test checks that both describe the same columns.
"""

from datetime import UTC, datetime
from enum import Enum
from typing import ClassVar

from sqlalchemy import JSON, DateTime, ForeignKey, Text, TypeDecorator, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Stage(str, Enum):
    QUALIFIED_LEAD = "qualified_lead"
    ACTIVE_CUSTOMER = "active_customer"
    PAST_CUSTOMER = "past_customer"


# Active customers are in the CRM, but they never get automatic nudges.
FOLLOWUP_STAGES = {Stage.QUALIFIED_LEAD.value, Stage.PAST_CUSTOMER.value}


class ReplyLabel(str, Enum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    UNSUBSCRIBE = "unsubscribe"


class Status(str, Enum):
    """Where a contact stands. Only `active` contacts are ever nudged."""

    NOT_ENROLLED = "not_enrolled"  # active customers
    ACTIVE = "active"  # on the cadence, waiting for the next nudge
    SENDING = "sending"  # a nudge is being written or sent right now
    FINISHED = "finished"  # cadence used up without a reply
    PAUSED = "paused"  # stopped by the owner
    REPLIED = "replied"  # answered; the cadence is over
    NEEDS_OWNER = "needs_owner"  # the owner has to act
    OPTED_OUT = "opted_out"  # asked not to be emailed
    BOUNCED = "bounced"  # the address does not work


def now_utc() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator):
    """Timezone-aware on every database. SQLite drops the timezone, so put it back."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC) if value is not None else None

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {
        str: Text,
        datetime: UTCDateTime,
        dict: JSON().with_variant(JSONB, "postgresql"),
    }

    def as_dict(self) -> dict:
        return {column.name: getattr(self, column.name) for column in self.__table__.columns}


class Contact(Base):
    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    stage: Mapped[str]
    notes: Mapped[str] = mapped_column(default="")
    deal_value: Mapped[float] = mapped_column(default=0.0)
    status: Mapped[str] = mapped_column(default=Status.NOT_ENROLLED.value)
    status_reason: Mapped[str] = mapped_column(default="")
    label: Mapped[str | None]
    followup_step: Mapped[int] = mapped_column(default=0)
    next_followup_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(default=now_utc, onupdate=now_utc)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("contacts.id", ondelete="CASCADE"), index=True
    )
    mail_id: Mapped[str] = mapped_column(unique=True)
    thread_id: Mapped[str] = mapped_column(index=True)
    rfc_id: Mapped[str | None]  # the Message-ID header, needed to reply in the thread
    direction: Mapped[str]  # "in" or "out"
    kind: Mapped[str]  # "followup", "reply" or "answer"
    subject: Mapped[str] = mapped_column(default="")
    body: Mapped[str]
    label: Mapped[str | None]
    sent_at: Mapped[datetime] = mapped_column(default=now_utc)


class Event(Base):
    """One row per inbox message. The unique mail_id stops double handling."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    mail_id: Mapped[str] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(default="processing")
    attempts: Mapped[int] = mapped_column(default=1)
    answer_started: Mapped[bool] = mapped_column(default=False)
    error: Mapped[str | None]
    result: Mapped[dict | None]
    created_at: Mapped[datetime] = mapped_column(default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(default=now_utc)


class KnowledgeEntry(Base):
    __tablename__ = "knowledge_base"
    __table_args__ = (UniqueConstraint("section", "title"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    section: Mapped[str]
    title: Mapped[str]
    content: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(default=now_utc, onupdate=now_utc)
