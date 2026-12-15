"""CRM storage: contacts, deals, messages and follow-up steps.

TODO: back this with SQLAlchemy (SQLite locally, Postgres or Supabase in deploys).
The in-memory store keeps the app runnable until then.
"""

from .models import Contact, Message, Stage


class CRMStore:
    def __init__(self) -> None:
        self._contacts: dict[int, Contact] = {}
        self._messages: list[Message] = []
        self._next_id = 1

    def add_contact(self, contact: Contact) -> Contact:
        contact.id = self._next_id
        self._contacts[contact.id] = contact
        self._next_id += 1
        return contact

    def get_contact(self, contact_id: int) -> Contact | None:
        return self._contacts.get(contact_id)

    def list_contacts(self, stage: Stage | None = None) -> list[Contact]:
        contacts = list(self._contacts.values())
        return [c for c in contacts if stage is None or c.stage == stage]

    def add_message(self, message: Message) -> None:
        self._messages.append(message)

    def history(self, contact_id: int) -> list[Message]:
        return [m for m in self._messages if m.contact_id == contact_id]

    def headline_numbers(self) -> dict[str, int]:
        """Follow-ups sent, replies and hot contacts, for the CRM dashboard."""
        sent = sum(1 for m in self._messages if m.direction == "outbound")
        replies = sum(1 for m in self._messages if m.direction == "inbound")
        hot = sum(1 for m in self._messages if m.label and m.label.value == "hot")
        return {"followups_sent": sent, "replies": replies, "hot": hot}
