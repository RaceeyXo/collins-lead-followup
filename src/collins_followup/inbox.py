"""Handles one inbox message from start to finish."""

import logging

from .ai_writer import format_history, load_profile
from .config import get_settings
from .crm import CRMStore
from .decide import decide
from .guards import is_permanent_bounce, skip_reason
from .mailbox import InboundMail, Mailbox, latest_thread, strip_quoted
from .models import Contact, Event, Status

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3


def handle_message(store: CRMStore, mailbox: Mailbox, mail_id: str) -> dict | None:
    """Handle one message once. Returns what was done, or None when there was nothing to do."""
    event = store.start_event(mail_id)
    if event is None:
        # Label it only when it is really done, not while another process works on it.
        if store.event_is_finished(mail_id):
            mailbox.mark_processed(mail_id)
        return None
    try:
        result = process(store, mailbox, event)
        store.update_event(
            event.id, status="skipped" if "skipped" in result else "processed", result=result
        )
    except Exception as error:
        gave_up = event.attempts >= MAX_ATTEMPTS
        store.update_event(
            event.id, status="gave_up" if gave_up else "failed", error=str(error)[:2000]
        )
        if gave_up:
            _give_up(store, mailbox, mail_id)
        raise
    # A failure here is harmless: the event is finished, so the next pass only adds the label.
    mailbox.mark_processed(mail_id)
    logger.info("%s %s", mail_id, result)
    return result


def process(store: CRMStore, mailbox: Mailbox, event: Event) -> dict:
    mail = mailbox.get(event.mail_id)
    contact = store.find_sender(mail)

    if contact and is_permanent_bounce(mail):
        store.set_status(contact.id, Status.BOUNCED, "The email address does not work")
        return {"action": "bounced", "contact_id": contact.id}
    if reason := skip_reason(mail, mailbox.address):
        return {"skipped": reason}
    if contact is None:
        return {"skipped": "not a contact"}
    if mail.received_at < contact.created_at:
        return {"skipped": "older than the contact"}

    # First stop the cadence. Whatever fails after this, nobody who replied gets a nudge.
    store.save_inbound(contact.id, mail, strip_quoted(mail.body))

    if contact.status in (Status.NEEDS_OWNER.value, Status.OPTED_OUT.value):
        # The owner has this conversation, so the AI stays out of it.
        reason = contact.status_reason or "Wrote again"
        return _to_owner(store, mailbox, mail, contact, reason, contact.label)
    if event.answer_started:
        reason = "An answer may already have been sent, check Sent mail"
        return _to_owner(store, mailbox, mail, contact, reason, contact.label)

    history = store.history(contact.id)
    decision = decide(
        store,
        contact.name,
        strip_quoted(mail.body),
        format_history(history),
        load_profile(),
        has_attachments=mail.has_attachments,
        answers_so_far=sum(m.kind == "answer" for m in history),
    )
    label = decision.label.value
    store.label_message(mail.id, label)

    if decision.action == "hand_over":
        return _to_owner(store, mailbox, mail, contact, decision.reason, label)
    if decision.action == "opt_out":
        store.set_status(contact.id, Status.OPTED_OUT, decision.reason, label)
    elif decision.action == "close":
        store.set_status(contact.id, Status.REPLIED, decision.reason, label)
    else:
        thread = latest_thread([m for m in history if m.thread_id == mail.thread_id])
        # Noted before sending: after a crash, a retry must not send the answer twice.
        store.update_event(event.id, answer_started=True)
        sent = mailbox.send(mail.from_address, thread.reply_subject, decision.reply, thread)
        store.save_outbound(contact.id, sent, "answer", thread.reply_subject, decision.reply)
        store.set_status(contact.id, Status.REPLIED, decision.reason, label)
    return {
        "action": decision.action,
        "label": label,
        "reason": decision.reason,
        "contact_id": contact.id,
    }


def _to_owner(
    store: CRMStore,
    mailbox: Mailbox,
    mail: InboundMail,
    contact: Contact,
    reason: str,
    label: str | None,
) -> dict:
    store.set_status(contact.id, Status.NEEDS_OWNER, reason, label)
    mailbox.flag_for_owner(mail.id)
    alert_owner(mailbox, contact, mail, reason, label)
    return {"action": "hand_over", "label": label, "reason": reason, "contact_id": contact.id}


def alert_owner(
    mailbox: Mailbox, contact: Contact, mail: InboundMail, reason: str, label: str | None
) -> None:
    """Email the owner when a contact needs them, with enough to act on right away."""
    kind = "Hot lead" if label == "hot" else "Reply for you"
    deal = f"{contact.deal_value:,.0f}" if contact.deal_value else "not set"
    mailbox.send(
        get_settings().owner_alert_email,
        f"{kind}: {contact.name}",
        f"{contact.name} <{mail.from_address}> replied.\n\n"
        f"Why you: {reason}\nStage: {contact.stage.replace('_', ' ')}\nDeal value: {deal}\n"
        f"Notes: {contact.notes or '-'}\n\nTheir message:\n{strip_quoted(mail.body)[:2000]}\n\n"
        f"Answer them from the {mailbox.address} inbox. Automatic emails to them have stopped.",
    )


def _give_up(store: CRMStore, mailbox: Mailbox, mail_id: str) -> None:
    """After the last attempt, put the reply in front of the owner instead of losing it."""
    try:
        mail = mailbox.get(mail_id)
        contact = store.find_sender(mail)
        if contact and skip_reason(mail, mailbox.address) is None:
            reason = "The reply could not be sorted automatically"
            store.set_status(contact.id, Status.NEEDS_OWNER, reason)
            mailbox.flag_for_owner(mail_id)
            alert_owner(mailbox, contact, mail, reason, None)
        mailbox.mark_processed(mail_id)
    except Exception:
        logger.exception("Could not hand %s to the owner", mail_id)
