"""Core data shapes. Swap these for SQLAlchemy tables when the database lands."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


class Stage(str, Enum):
    QUALIFIED_LEAD = "qualified_lead"
    ACTIVE_CUSTOMER = "active_customer"
    PAST_CUSTOMER = "past_customer"


class ReplyLabel(str, Enum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    UNSUBSCRIBE = "unsubscribe"


@dataclass
class Contact:
    name: str
    email: str
    stage: Stage
    notes: str = ""
    deal_value: float = 0.0
    id: int | None = None
    next_followup_at: datetime | None = None
    replied: bool = False


@dataclass
class Message:
    contact_id: int
    direction: str  # "outbound" or "inbound"
    subject: str
    body: str
    sent_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    label: ReplyLabel | None = None
