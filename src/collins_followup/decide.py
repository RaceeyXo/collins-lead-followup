"""What happens with a reply. The models propose, this file decides.

It knows nothing about Gmail, so the evals and the playground call it directly.
"""

from typing import Literal

from pydantic import BaseModel

from .crm import CRMStore
from .models import ReplyLabel
from .reply_agent import write_reply
from .reply_classifier import classify_reply, quick_rules

# After this many automatic answers the owner takes over. It also ends a loop with another bot.
MAX_AUTO_ANSWERS = 3


class Decision(BaseModel):
    action: Literal["reply", "hand_over", "close", "opt_out"]
    label: ReplyLabel
    reason: str
    reply: str = ""


def decide(
    store: CRMStore,
    contact_name: str,
    latest: str,
    conversation: str,
    profile: dict,
    *,
    has_attachments: bool = False,
    answers_so_far: int = 0,
) -> Decision:
    if quick_rules(latest) is ReplyLabel.UNSUBSCRIBE:
        return Decision(
            action="opt_out", label=ReplyLabel.UNSUBSCRIBE, reason="Asked not to be emailed"
        )

    seen = classify_reply(conversation)

    def hand_over(reason: str) -> Decision:
        return Decision(action="hand_over", label=seen.label, reason=reason)

    # An opt-out always wins, even from someone who is also angry.
    if seen.label is ReplyLabel.UNSUBSCRIBE:
        return Decision(action="opt_out", label=seen.label, reason=seen.reason)
    if seen.needs_human or seen.label is ReplyLabel.HOT:
        return hand_over(seen.reason)
    if has_attachments:
        return hand_over("The email has attachments")
    if seen.label is ReplyLabel.COLD:
        return Decision(action="close", label=seen.label, reason=seen.reason)
    if answers_so_far >= MAX_AUTO_ANSWERS:
        return hand_over(f"Already answered automatically {answers_so_far} times")

    answer = write_reply(store, contact_name, conversation, profile)
    if answer.action == "hand_over":
        return hand_over(answer.reasoning)
    if not answer.enough_information:
        return hand_over("The knowledge base does not answer this")
    if answer.promises_an_action:
        return hand_over("The drafted answer promised something only the owner can promise")
    return Decision(
        action="reply", label=seen.label, reason=answer.reasoning, reply=answer.reply.strip()
    )
