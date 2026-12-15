"""AI writer: drafts each follow-up from the contact's stage, notes, last message
and the business profile."""

from dataclasses import dataclass

from .models import Contact, Message


@dataclass
class Draft:
    subject: str
    body: str


def build_prompt(contact: Contact, history: list[Message], profile: dict) -> str:
    """Assemble the prompt sent to the LLM. Tune the wording here."""
    last = history[-1].body if history else "(no earlier messages)"
    return (
        f"You write short follow-up emails for {profile.get('business_name', 'the business')}.\n"
        f"Offer: {profile.get('offer', '')}\n"
        f"Tone: {profile.get('tone', '')}\n"
        f"Contact: {contact.name}, stage {contact.stage.value}.\n"
        f"Notes: {contact.notes}\n"
        f"Last message: {last}\n"
        f"Call to action: {profile.get('call_to_action', '')}\n"
        "Write a subject line and a body of at most 120 words."
    )


def write_followup(contact: Contact, history: list[Message], profile: dict) -> Draft:
    """Call the LLM and return a draft follow-up."""
    raise NotImplementedError("TODO: call the LLM provider set in LLM_PROVIDER")
