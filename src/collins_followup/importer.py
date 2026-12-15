"""Contact import: CSV upload and the add-contact form."""

import csv
from collections.abc import Iterable
from io import StringIO

from .models import Contact, Stage

REQUIRED_COLUMNS = {"name", "email", "stage"}


def parse_contacts_csv(text: str) -> list[Contact]:
    """Turn CSV text into contacts. Columns: name, email, stage, deal_value, notes."""
    reader = csv.DictReader(StringIO(text))
    missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(sorted(missing))}")
    return [_row_to_contact(row) for row in reader]


def _row_to_contact(row: dict[str, str]) -> Contact:
    return Contact(
        name=row["name"].strip(),
        email=row["email"].strip().lower(),
        stage=Stage(row["stage"].strip()),
        notes=(row.get("notes") or "").strip(),
        deal_value=float(row.get("deal_value") or 0),
    )


def add_contact_from_form(data: dict[str, str]) -> Contact:
    """Build a contact from the add-contact form."""
    return _row_to_contact(data)


def dedupe(contacts: Iterable[Contact]) -> list[Contact]:
    """Keep the first contact for each email address."""
    seen: set[str] = set()
    out: list[Contact] = []
    for c in contacts:
        if c.email not in seen:
            seen.add(c.email)
            out.append(c)
    return out
