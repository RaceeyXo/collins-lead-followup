"""Contact import: CSV upload and the add-contact form."""

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from io import StringIO

from .models import Stage

REQUIRED_COLUMNS = {"name", "email", "stage"}


@dataclass
class ContactData:
    """A contact as it arrives from outside, before it is saved."""

    name: str
    email: str
    stage: Stage
    notes: str = ""
    deal_value: float = 0.0


def parse_contacts_csv(text: str) -> list[ContactData]:
    """Turn CSV text into contacts. Columns: name, email, stage, deal_value, notes."""
    reader = csv.DictReader(StringIO(text))
    missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(sorted(missing))}")
    contacts = []
    for row in reader:
        try:
            contacts.append(row_to_contact(row))
        except ValueError as exc:
            raise ValueError(f"Line {reader.line_num}: {exc}") from exc
    return contacts


def row_to_contact(row: dict[str, str]) -> ContactData:
    """Build a contact from one CSV row or from the add-contact form."""
    name = (row.get("name") or "").strip()
    email = (row.get("email") or "").strip().lower()
    if not name:
        raise ValueError("name is empty")
    if email.count("@") != 1 or any(c.isspace() or c in ",;<>" for c in email):
        raise ValueError(f"'{email}' is not an email address")
    return ContactData(
        name=name,
        email=email,
        stage=Stage((row.get("stage") or "").strip()),
        notes=(row.get("notes") or "").strip(),
        deal_value=float(row.get("deal_value") or 0),
    )


def dedupe(contacts: Iterable[ContactData]) -> list[ContactData]:
    """Keep the first contact for each email address."""
    seen: set[str] = set()
    out: list[ContactData] = []
    for c in contacts:
        if c.email not in seen:
            seen.add(c.email)
            out.append(c)
    return out
