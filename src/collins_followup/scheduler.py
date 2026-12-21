"""Scheduler: sends due follow-ups on the cadence and skips anyone who replied."""

import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from .ai_writer import load_profile, write_followup
from .config import get_settings
from .mailbox import Mailbox, latest_thread
from .models import Status, now_utc

if TYPE_CHECKING:
    from .crm import CRMStore

logger = logging.getLogger(__name__)
RETRY_AFTER = timedelta(hours=1)


def next_followup_date(last_sent: datetime, step: int, cadence: list[int]) -> datetime | None:
    """When the next nudge is due, or None once the cadence is used up."""
    if step >= len(cadence):
        return None
    return last_sent + timedelta(days=cadence[step])


def run_due_followups(store: "CRMStore", mailbox: Mailbox) -> dict[str, int]:
    """Draft and send every due follow-up. Returns how many were sent and how many failed."""
    settings = get_settings()
    cadence = settings.cadence
    profile = load_profile()
    counts = {"sent": 0, "failed": 0}

    for contact in store.due_contacts(now_utc(), settings.max_followups_per_run):
        if not store.claim_followup(contact):
            continue
        history = store.history(contact.id)
        try:
            draft = write_followup(contact, history, profile, contact.followup_step, len(cadence))
        except Exception as error:
            # Nothing was sent, so trying again later is safe.
            logger.exception("Could not write a follow-up for contact %s", contact.id)
            store.postpone_followup(
                contact.id, now_utc() + RETRY_AFTER, f"Writing the email failed: {error}"[:500]
            )
            counts["failed"] += 1
            continue

        if not store.still_sending(contact.id):
            continue  # a reply came in, or the owner paused this contact, while we wrote
        thread = latest_thread(history)
        subject = thread.reply_subject if thread else draft.subject
        try:
            sent = mailbox.send(contact.email, subject, draft.body, thread)
        except Exception as error:
            # It may or may not have gone out. Never risk a double; let the owner look.
            logger.exception("Could not send a follow-up to contact %s", contact.id)
            store.set_status(
                contact.id, Status.NEEDS_OWNER, f"Sending failed, check Sent mail: {error}"[:500]
            )
            counts["failed"] += 1
            break  # the next one would likely fail the same way
        store.save_outbound(contact.id, sent, "followup", subject, draft.body)
        store.finish_followup(contact, now_utc(), cadence)
        counts["sent"] += 1
    return counts


def fast_forward(store: "CRMStore", mailbox: Mailbox, days: int) -> dict[str, int]:
    """Demo mode: play a multi-week cadence in a couple of minutes, one day at a time."""
    totals = {"days": 0, "sent": 0, "failed": 0}
    while totals["days"] < days and not totals["failed"]:
        store.shift_back(1)
        totals["days"] += 1
        for key, value in run_due_followups(store, mailbox).items():
            totals[key] += value
    return totals
