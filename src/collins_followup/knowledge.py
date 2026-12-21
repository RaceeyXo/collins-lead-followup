"""Loads knowledge_base/*.md into the database: one file per section, one row per ## heading.

Run with: python -m collins_followup.knowledge
"""

import sys
from pathlib import Path

from .crm import CRMStore, get_store

FOLDER = Path("knowledge_base")


def parse(text: str) -> list[tuple[str, str]]:
    """Split a section file into (title, content) entries."""
    entries = []
    for block in ("\n" + text).split("\n## ")[1:]:
        title, _, content = block.partition("\n")
        entries.append((title.strip(), content.strip()))
    return entries


def seed(store: CRMStore, folder: Path = FOLDER) -> dict[str, int]:
    """Add or overwrite the entries from the files. Edits made in the dashboard are lost."""
    counts = {}
    for path in sorted(folder.glob("*.md")):
        entries = parse(path.read_text(encoding="utf-8"))
        for title, content in entries:
            store.upsert_knowledge(path.stem, title, content)
        counts[path.stem] = len(entries)
    return counts


if __name__ == "__main__":
    counts = seed(get_store())
    if not counts:
        sys.exit(f"No .md files in {FOLDER.resolve()}")
    for section, count in counts.items():
        print(f"{section}: {count} entries")
