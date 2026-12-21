"""What the rest of the app needs from an email account.

GmailMailbox (gmail.py) is the real one. DemoMailbox keeps everything inside the app.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Protocol
from uuid import uuid4

from .config import Settings
from .models import now_utc

if TYPE_CHECKING:
    from .models import Message

logger = logging.getLogger(__name__)


@dataclass
class InboundMail:
    id: str
    thread_id: str
    from_address: str
    subject: str
    body: str
    rfc_id: str | None = None
    received_at: datetime = field(default_factory=now_utc)
    headers: dict[str, str] = field(default_factory=dict)  # lower-case names
    sent_by_us: bool = False
    has_attachments: bool = False


@dataclass
class SentMail:
    id: str
    thread_id: str
    rfc_id: str | None


@dataclass
class ThreadRef:
    """An existing conversation that a new email should join."""

    thread_id: str
    references: list[str]
    subject: str

    @property
    def reply_subject(self) -> str:
        return self.subject if self.subject.lower().startswith("re:") else f"Re: {self.subject}"


def latest_thread(history: Sequence["Message"]) -> ThreadRef | None:
    """Where the next email to a contact belongs, given the messages so far."""
    if not history:
        return None
    last = history[-1]
    references = [m.rfc_id for m in history if m.thread_id == last.thread_id and m.rfc_id]
    return ThreadRef(last.thread_id, references, last.subject)


class Mailbox(Protocol):
    address: str

    def list_new(self) -> list[str]: ...

    def get(self, mail_id: str) -> InboundMail: ...

    def mark_processed(self, mail_id: str) -> None: ...

    def flag_for_owner(self, mail_id: str) -> None: ...

    def send(
        self, to: str, subject: str, body: str, thread: ThreadRef | None = None
    ) -> SentMail: ...


class DemoMailbox:
    """Sends nothing. Replies are put in by hand through the dashboard."""

    address = "demo@localhost"

    def __init__(self) -> None:
        self._inbox: dict[str, InboundMail] = {}

    def receive(self, mail: InboundMail) -> None:
        self._inbox[mail.id] = mail

    def list_new(self) -> list[str]:
        return list(self._inbox)

    def get(self, mail_id: str) -> InboundMail:
        return self._inbox[mail_id]

    def mark_processed(self, mail_id: str) -> None:
        self._inbox.pop(mail_id, None)

    def flag_for_owner(self, mail_id: str) -> None:
        logger.info("Demo: flagged %s for the owner", mail_id)

    def send(self, to: str, subject: str, body: str, thread: ThreadRef | None = None) -> SentMail:
        logger.info("Demo: kept an email to %s: %s", to, subject)
        mail_id = f"demo-{uuid4()}"
        return SentMail(mail_id, thread.thread_id if thread else mail_id, f"<{mail_id}@localhost>")


def open_mailbox(settings: Settings) -> Mailbox:
    if settings.demo_mode:
        return DemoMailbox()
    if problems := settings.live_mode_problems():
        raise RuntimeError("Not ready to send real email: " + "; ".join(problems))
    from .gmail import GmailMailbox

    return GmailMailbox(settings)


# Lines where mail clients start quoting the earlier messages. Gmail wraps a long
# "On ... wrote:" line over two or three lines.
QUOTE_START = re.compile(
    r"^(On\s[^\n]{4,200}(\n[^\n]{0,200}){0,2}wrote:\s*$"
    r"|-{2,}\s*Original Message\s*-{2,}"
    r"|_{10,}\s*$"
    r"|From:\s.+\n(Sent|Date|To):\s)",
    re.IGNORECASE | re.MULTILINE,
)


def strip_quoted(text: str) -> str:
    """Drop the earlier messages that mail clients add below a reply.

    This matters: our own opt-out line is in that quote, and must not be read as theirs.
    """
    text = text.replace("\r\n", "\n")
    if match := QUOTE_START.search(text):
        text = text[: match.start()]
    return "\n".join(line for line in text.splitlines() if not line.startswith(">")).strip()
