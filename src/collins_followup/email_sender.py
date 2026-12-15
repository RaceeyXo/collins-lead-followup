"""Email channel: sends follow-ups and owner alerts (Resend or similar)."""


def send_email(to: str, subject: str, body: str) -> str:
    """Send one email and return the provider's message id."""
    raise NotImplementedError("TODO: call the provider set in EMAIL_PROVIDER")


def alert_owner(contact_name: str, reply_excerpt: str) -> None:
    """Email the owner when a contact replies hot."""
    raise NotImplementedError("TODO: send to OWNER_ALERT_EMAIL")
