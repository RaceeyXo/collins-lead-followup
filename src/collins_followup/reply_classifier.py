"""Reply sorting: labels a reply hot, warm, cold or unsubscribe."""

from .models import ReplyLabel

UNSUBSCRIBE_WORDS = ("unsubscribe", "stop emailing", "remove me")


def quick_rules(reply_text: str) -> ReplyLabel | None:
    """Cheap checks before spending an LLM call."""
    text = reply_text.lower()
    if any(w in text for w in UNSUBSCRIBE_WORDS):
        return ReplyLabel.UNSUBSCRIBE
    return None


def classify_reply(reply_text: str) -> ReplyLabel:
    """Return the label for a reply, using quick rules then the LLM."""
    label = quick_rules(reply_text)
    if label is not None:
        return label
    raise NotImplementedError("TODO: LLM call that returns hot, warm or cold")
