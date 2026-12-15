"""Scheduler: sends due follow-ups on the cadence and skips anyone who replied."""

from datetime import datetime, timedelta

from .models import Contact


def next_followup_date(last_sent: datetime, step: int, cadence: list[int]) -> datetime | None:
    """When the next nudge is due, or None once the cadence is used up."""
    if step >= len(cadence):
        return None
    return last_sent + timedelta(days=cadence[step])


def due_contacts(contacts: list[Contact], now: datetime) -> list[Contact]:
    """Contacts whose next follow-up is due and who haven't replied."""
    return [
        c for c in contacts
        if not c.replied and c.next_followup_at is not None and c.next_followup_at <= now
    ]


def run_due_followups(now: datetime | None = None) -> int:
    """Draft and send every due follow-up. Returns how many were sent."""
    raise NotImplementedError("TODO: wire ai_writer + email_sender + crm")


def fast_forward(days: int) -> None:
    """Demo mode: play a multi-week cadence in a couple of minutes."""
    raise NotImplementedError("TODO: shift follow-up dates back and run due follow-ups")
