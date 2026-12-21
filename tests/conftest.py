import os
from pathlib import Path

import pytest
from sqlalchemy import text

from collins_followup import config
from collins_followup.ai_writer import Draft
from collins_followup.crm import CRMStore, make_engine
from collins_followup.importer import ContactData
from collins_followup.mailbox import DemoMailbox, InboundMail
from collins_followup.models import Stage

ROOT = Path(__file__).parent.parent
MIGRATIONS = sorted((ROOT / "supabase" / "migrations").glob("*.sql"))


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    """Fixed settings, so a developer's own .env never changes a test or reaches Gmail."""
    test_settings = config.Settings(
        demo_mode=True,
        owner_alert_email="owner@example.com",
        business_profile_path=str(ROOT / config.EXAMPLE_PROFILE),
        followup_cadence_days="2,4",
        max_followups_per_run=20,
        dashboard_username="admin",
        dashboard_password="secret",
    )
    for module in ("ai_writer", "inbox", "main", "reply_agent", "reply_classifier", "scheduler"):
        monkeypatch.setattr(f"collins_followup.{module}.get_settings", lambda: test_settings)
    return test_settings


@pytest.fixture
def store(tmp_path):
    """SQLite, or Postgres built from the real migration when TEST_DATABASE_URL is set."""
    url = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    engine = make_engine(url)
    if engine.dialect.name == "postgresql":
        with engine.begin() as db:
            db.execute(text("drop schema public cascade; create schema public"))
            for path in MIGRATIONS:
                db.exec_driver_sql(path.read_text(encoding="utf-8"))
    yield CRMStore(engine)
    engine.dispose()


class FakeMailbox(DemoMailbox):
    """Records what was sent, and can fail on demand."""

    def __init__(self):
        super().__init__()
        self.sent = []
        self.flagged = []
        self.fail_send = False

    def send(self, to, subject, body, thread=None):
        if self.fail_send:
            raise ConnectionError("send failed")
        self.sent.append({"to": to, "subject": subject, "body": body, "thread": thread})
        return super().send(to, subject, body, thread)

    def flag_for_owner(self, mail_id):
        self.flagged.append(mail_id)


@pytest.fixture
def mailbox():
    return FakeMailbox()


@pytest.fixture
def ada(store, settings):
    data = ContactData("Ada", "ada@example.com", Stage.QUALIFIED_LEAD, "Asked in May", 2500)
    return store.save_contact(data, settings.cadence)[0]


@pytest.fixture
def writer(monkeypatch):
    """Replaces the follow-up model and counts its calls."""
    calls = []

    def write(contact, history, profile, step, total):
        calls.append(step)
        return Draft(subject=f"Nudge {step}", body=f"Hi {contact.name}, nudge {step}")

    monkeypatch.setattr("collins_followup.scheduler.write_followup", write)
    return calls


def reply(mail_id="r1", body="Tell me more", sender="ada@example.com", **fields):
    values = {"thread_id": "t1", "subject": "Re: Hello", "rfc_id": f"<{mail_id}@x>", **fields}
    return InboundMail(id=mail_id, from_address=sender, body=body, **values)
