"""CRM storage: contacts, messages, inbox events and the knowledge base.

Every status change that can race with another process (a reply arriving while a nudge is
being sent, two workers at once) is a single conditional UPDATE, so the database decides.
"""

from datetime import datetime, timedelta
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings
from .importer import ContactData
from .mailbox import InboundMail, SentMail
from .models import (
    FOLLOWUP_STAGES,
    Base,
    Contact,
    Event,
    KnowledgeEntry,
    Message,
    Stage,
    Status,
    now_utc,
)
from .scheduler import next_followup_date

# A message still "processing" after this long belongs to a process that died.
STALE_AFTER = timedelta(minutes=10)


def make_engine(url: str) -> Engine:
    # Supabase hands out postgresql:// URLs; name the driver we install.
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url.removeprefix(prefix)
    engine = create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

        # Postgres gets its tables from supabase/migrations instead.
        Base.metadata.create_all(engine)
    return engine


class CRMStore:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.session = sessionmaker(engine, expire_on_commit=False)

    # Contacts

    def save_contact(self, data: ContactData, cadence: list[int]) -> tuple[Contact, bool]:
        """Add a contact, or update the details of a known one. Returns (contact, is_new).

        Updating never restarts follow-ups, so importing a list again cannot email
        someone who replied or opted out.
        """
        with self.session.begin() as db:
            contact = db.scalar(select(Contact).where(Contact.email == data.email))
            is_new = contact is None
            if contact is None:
                contact = Contact(email=data.email, status=Status.NOT_ENROLLED.value)
                db.add(contact)
            contact.name = data.name
            contact.stage = data.stage.value
            contact.notes = data.notes
            contact.deal_value = data.deal_value
            if contact.stage not in FOLLOWUP_STAGES:
                if contact.status == Status.ACTIVE.value:
                    contact.status, contact.next_followup_at = Status.NOT_ENROLLED.value, None
            elif is_new:
                _start_cadence(contact, cadence)
            return contact, is_new

    def get_contact(self, contact_id: int) -> Contact | None:
        with self.session() as db:
            return db.get(Contact, contact_id)

    def list_contacts(self, stage: Stage | None = None) -> list[Contact]:
        query = select(Contact).order_by(Contact.updated_at.desc(), Contact.id)
        if stage is not None:
            query = query.where(Contact.stage == stage.value)
        with self.session() as db:
            return list(db.scalars(query))

    def find_sender(self, mail: InboundMail) -> Contact | None:
        """The contact who wrote this: by address, else by the thread they answered in."""
        with self.session() as db:
            contact = db.scalar(select(Contact).where(Contact.email == mail.from_address))
            if contact is None:
                contact = db.scalar(
                    select(Contact)
                    .join(Message, Message.contact_id == Contact.id)
                    .where(Message.thread_id == mail.thread_id)
                    .limit(1)
                )
            return contact

    def set_status(
        self, contact_id: int, status: Status, reason: str = "", label: str | None = None
    ) -> None:
        """Take a contact off the cadence. An opt-out is final and is never overwritten."""
        values = {
            "status": status.value,
            "status_reason": reason,
            "next_followup_at": None,
            "updated_at": now_utc(),
        }
        if label is not None:
            values["label"] = label
        with self.session.begin() as db:
            query = update(Contact).where(Contact.id == contact_id)
            if status != Status.OPTED_OUT:
                query = query.where(Contact.status != Status.OPTED_OUT.value)
            db.execute(query.values(**values))

    def restart_followups(self, contact_id: int, cadence: list[int]) -> bool:
        """Put a contact back at the start of the cadence. False when that is not allowed."""
        with self.session.begin() as db:
            contact = db.get(Contact, contact_id, with_for_update=True)
            if (
                contact is None
                or contact.status == Status.OPTED_OUT.value
                or contact.stage not in FOLLOWUP_STAGES
            ):
                return False
            _start_cadence(contact, cadence)
            return True

    # Follow-ups

    def due_contacts(self, now: datetime, limit: int) -> list[Contact]:
        with self.session() as db:
            return list(
                db.scalars(
                    select(Contact)
                    .where(Contact.status == Status.ACTIVE.value, Contact.next_followup_at <= now)
                    .order_by(Contact.next_followup_at, Contact.id)
                    .limit(limit)
                )
            )

    def claim_followup(self, contact: Contact) -> bool:
        """Reserve one nudge. False when it was already taken or the contact replied."""
        with self.session.begin() as db:
            result = db.execute(
                update(Contact)
                .where(
                    Contact.id == contact.id,
                    Contact.status == Status.ACTIVE.value,
                    Contact.followup_step == contact.followup_step,
                )
                .values(status=Status.SENDING.value, updated_at=now_utc())
            )
            return result.rowcount == 1

    def still_sending(self, contact_id: int) -> bool:
        with self.session() as db:
            status = db.scalar(select(Contact.status).where(Contact.id == contact_id))
            return status == Status.SENDING.value

    def postpone_followup(self, contact_id: int, until: datetime, reason: str) -> None:
        """Give a claimed nudge back, because nothing was sent."""
        self._leave_sending(
            contact_id, status=Status.ACTIVE.value, next_followup_at=until, status_reason=reason
        )

    def finish_followup(self, contact: Contact, now: datetime, cadence: list[int]) -> None:
        """Move on after a sent nudge, unless a reply changed the status meanwhile."""
        step = contact.followup_step + 1
        next_at = next_followup_date(now, step, cadence)
        self._leave_sending(
            contact.id,
            status=(Status.ACTIVE if next_at else Status.FINISHED).value,
            followup_step=step,
            next_followup_at=next_at,
            status_reason="",
        )

    def _leave_sending(self, contact_id: int, **values) -> None:
        with self.session.begin() as db:
            db.execute(
                update(Contact)
                .where(Contact.id == contact_id, Contact.status == Status.SENDING.value)
                .values(**values, updated_at=now_utc())
            )

    # Messages

    def save_inbound(self, contact_id: int, mail: InboundMail, body: str) -> None:
        """Save a reply and stop the cadence, before any AI runs."""
        with self.session.begin() as db:
            if db.scalar(select(Message.id).where(Message.mail_id == mail.id)) is None:
                db.add(
                    Message(
                        contact_id=contact_id,
                        mail_id=mail.id,
                        thread_id=mail.thread_id,
                        rfc_id=mail.rfc_id,
                        direction="in",
                        kind="reply",
                        subject=mail.subject,
                        body=body,
                        sent_at=mail.received_at,
                    )
                )
            db.execute(
                update(Contact)
                .where(
                    Contact.id == contact_id,
                    Contact.status.not_in([Status.OPTED_OUT.value, Status.NEEDS_OWNER.value]),
                )
                .values(
                    status=Status.REPLIED.value,
                    status_reason="",
                    next_followup_at=None,
                    updated_at=now_utc(),
                )
            )

    def save_outbound(
        self, contact_id: int, sent: SentMail, kind: str, subject: str, body: str
    ) -> None:
        with self.session.begin() as db:
            db.add(
                Message(
                    contact_id=contact_id,
                    mail_id=sent.id,
                    thread_id=sent.thread_id,
                    rfc_id=sent.rfc_id,
                    direction="out",
                    kind=kind,
                    subject=subject,
                    body=body,
                )
            )

    def label_message(self, mail_id: str, label: str) -> None:
        with self.session.begin() as db:
            db.execute(update(Message).where(Message.mail_id == mail_id).values(label=label))

    def history(self, contact_id: int) -> list[Message]:
        with self.session() as db:
            return list(
                db.scalars(
                    select(Message)
                    .where(Message.contact_id == contact_id)
                    .order_by(Message.sent_at, Message.id)
                )
            )

    # Inbox events

    def start_event(self, mail_id: str) -> Event | None:
        """Claim an inbox message. None when it is finished or another process has it.

        A failed message can be claimed again, and so can one whose process died.
        """
        try:
            with self.session.begin() as db:
                new = Event(mail_id=mail_id)
                db.add(new)
            return new
        except IntegrityError:
            pass
        with self.session.begin() as db:
            claimed = db.execute(
                update(Event)
                .where(
                    Event.mail_id == mail_id,
                    (Event.status == "failed")
                    | (
                        (Event.status == "processing")
                        & (Event.updated_at < now_utc() - STALE_AFTER)
                    ),
                )
                .values(
                    status="processing",
                    attempts=Event.attempts + 1,
                    error=None,
                    updated_at=now_utc(),
                )
            )
            if claimed.rowcount != 1:
                return None
            return db.scalar(select(Event).where(Event.mail_id == mail_id))

    def event_is_finished(self, mail_id: str) -> bool:
        with self.session() as db:
            status = db.scalar(select(Event.status).where(Event.mail_id == mail_id))
            return status in ("processed", "skipped", "gave_up")

    def update_event(self, event_id: int, **values) -> None:
        with self.session.begin() as db:
            db.execute(
                update(Event).where(Event.id == event_id).values(**values, updated_at=now_utc())
            )

    def list_events(self, limit: int = 100) -> list[Event]:
        with self.session() as db:
            return list(db.scalars(select(Event).order_by(Event.id.desc()).limit(limit)))

    # Knowledge base

    def knowledge_sections(self) -> list[str]:
        with self.session() as db:
            query = select(KnowledgeEntry.section).distinct().order_by(KnowledgeEntry.section)
            return list(db.scalars(query))

    def knowledge(self, section: str | None = None) -> list[KnowledgeEntry]:
        query = select(KnowledgeEntry).order_by(KnowledgeEntry.section, KnowledgeEntry.id)
        if section is not None:
            query = query.where(KnowledgeEntry.section == section)
        with self.session() as db:
            return list(db.scalars(query))

    def upsert_knowledge(self, section: str, title: str, content: str) -> None:
        with self.session.begin() as db:
            entry = db.scalar(
                select(KnowledgeEntry).where(
                    KnowledgeEntry.section == section, KnowledgeEntry.title == title
                )
            )
            if entry is None:
                db.add(KnowledgeEntry(section=section, title=title, content=content))
            else:
                entry.content = content

    def update_knowledge(self, entry_id: int, title: str, content: str) -> KnowledgeEntry | None:
        """Edit one entry. Raises IntegrityError when the section already has that title."""
        with self.session.begin() as db:
            entry = db.get(KnowledgeEntry, entry_id)
            if entry is not None:
                entry.title, entry.content = title, content
            return entry

    # Numbers and demo

    def headline_numbers(self) -> dict[str, float]:
        """Follow-ups sent, reply rate and revived deals, for the dashboard."""
        with self.session() as db:
            sent = _count(db, select(Message.id).where(Message.kind == "followup"))
            nudged = (
                select(Message.contact_id).where(Message.kind == "followup").distinct().subquery()
            )
            contacted = _count(db, select(nudged.c.contact_id))
            replied = _count(
                db,
                select(Message.contact_id)
                .where(Message.direction == "in", Message.contact_id.in_(select(nudged)))
                .distinct(),
            )
            hot = select(Contact).where(Contact.label == "hot").subquery()
            revived_value = db.scalar(select(func.coalesce(func.sum(hot.c.deal_value), 0)))
            return {
                "followups_sent": sent,
                "contacted": contacted,
                "replied": replied,
                "reply_rate": round(replied / contacted, 3) if contacted else 0.0,
                "deals_revived": _count(db, select(hot.c.id)),
                "revived_value": float(revived_value),
            }

    def shift_back(self, days: int) -> None:
        """Demo mode: move every date into the past, as if `days` went by."""
        delta = timedelta(days=days)
        with self.session.begin() as db:
            for contact in db.scalars(select(Contact)):
                contact.created_at -= delta
                if contact.next_followup_at is not None:
                    contact.next_followup_at -= delta
            for message in db.scalars(select(Message)):
                message.sent_at -= delta


def _start_cadence(contact: Contact, cadence: list[int]) -> None:
    contact.status = Status.ACTIVE.value
    contact.status_reason = ""
    contact.followup_step = 0
    contact.next_followup_at = next_followup_date(now_utc(), 0, cadence)
    if contact.next_followup_at is None:
        contact.status = Status.FINISHED.value


def _count(db: Session, query) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0


@lru_cache
def get_store() -> CRMStore:
    return CRMStore(make_engine(get_settings().database_url))
