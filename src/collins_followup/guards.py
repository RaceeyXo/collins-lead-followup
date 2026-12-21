"""Checks in plain Python that run before any AI, so the bot never answers a machine."""

from .mailbox import InboundMail


def is_bounce(mail: InboundMail) -> bool:
    local_part = mail.from_address.partition("@")[0]
    return local_part in {"mailer-daemon", "postmaster"} or mail.headers.get(
        "content-type", ""
    ).lower().startswith("multipart/report")


def is_permanent_bounce(mail: InboundMail) -> bool:
    """A delay notice also comes from the mailer daemon, but the address still works."""
    text = f"{mail.subject}\n{mail.body}".lower()
    return is_bounce(mail) and "delay" not in text and "will retry" not in text


def skip_reason(mail: InboundMail, own_address: str) -> str | None:
    """Why the bot must not act on this message, or None when it may."""
    if mail.sent_by_us:
        return "sent by us"
    if mail.from_address == own_address.lower():
        return "from our own address"
    if is_bounce(mail):
        return "delivery notice"
    # Out-of-office replies set Auto-Submitted (RFC 3834). They do not stop the cadence.
    auto_submitted = mail.headers.get("auto-submitted", "no").strip().lower()
    if auto_submitted != "no":
        return f"auto-submitted: {auto_submitted}"
    if "x-autoreply" in mail.headers or "x-autorespond" in mail.headers:
        return "automatic reply"
    if mail.headers.get("precedence", "").strip().lower() in {"bulk", "list", "junk", "auto_reply"}:
        return "bulk or list mail"
    return None
