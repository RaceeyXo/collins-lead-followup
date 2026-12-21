from collins_followup.importer import ContactData
from collins_followup.models import Stage, Status, now_utc
from collins_followup.scheduler import fast_forward, run_due_followups
from collins_followup.worker import run_once

from .conftest import reply


def test_nothing_goes_out_right_after_import(store, mailbox, ada, writer):
    assert run_due_followups(store, mailbox) == {"sent": 0, "failed": 0}
    assert mailbox.sent == []


def test_full_cadence_stays_in_one_thread_and_stops(store, mailbox, ada, writer):
    # Cadence 2,4: due on day 2 and day 6, then never again.
    assert fast_forward(store, mailbox, 1)["sent"] == 0
    assert fast_forward(store, mailbox, 29)["sent"] == 2
    first, second = mailbox.sent
    assert (first["subject"], second["subject"]) == ("Nudge 0", "Re: Nudge 0")
    assert first["thread"] is None and second["thread"].references
    assert store.get_contact(ada.id).status == Status.FINISHED.value


def test_active_customers_are_never_nudged(store, mailbox, settings, writer):
    store.save_contact(ContactData("Chi", "c@x.co", Stage.ACTIVE_CUSTOMER), settings.cadence)
    assert fast_forward(store, mailbox, 30)["sent"] == 0


def test_a_nudge_can_only_be_claimed_once(store, ada):
    assert store.claim_followup(ada) is True
    assert store.claim_followup(ada) is False


def test_reply_while_writing_stops_the_send(store, mailbox, ada, monkeypatch):
    def write(contact, *_):
        store.save_inbound(contact.id, reply(), "Hi")

    monkeypatch.setattr("collins_followup.scheduler.write_followup", write)
    assert fast_forward(store, mailbox, 2)["sent"] == 0
    assert mailbox.sent == []
    assert store.get_contact(ada.id).status == Status.REPLIED.value


def test_writing_failure_is_retried_later(store, mailbox, ada, monkeypatch):
    def write(*_):
        raise TimeoutError("model is down")

    monkeypatch.setattr("collins_followup.scheduler.write_followup", write)
    assert fast_forward(store, mailbox, 2)["failed"] == 1
    contact = store.get_contact(ada.id)
    assert contact.status == Status.ACTIVE.value and contact.followup_step == 0
    assert contact.next_followup_at > now_utc()
    assert "model is down" in contact.status_reason


def test_send_failure_is_never_retried_automatically(store, mailbox, ada, writer):
    mailbox.fail_send = True
    fast_forward(store, mailbox, 2)
    mailbox.fail_send = False
    assert store.get_contact(ada.id).status == Status.NEEDS_OWNER.value
    assert fast_forward(store, mailbox, 20)["sent"] == 0


def test_followups_wait_when_a_message_could_not_be_read(store, mailbox, ada, writer):
    store.shift_back(3)
    mailbox.receive(reply())
    mailbox.get = lambda _: (_ for _ in ()).throw(ConnectionError("gmail is down"))
    assert run_once(store, mailbox) == {"messages": 0, "sent": 0, "failed": 1}
    assert writer == []


def test_importing_again_does_not_restart_an_opt_out(store, mailbox, ada, settings, writer):
    store.set_status(ada.id, Status.OPTED_OUT, "asked")
    again = ContactData("Ada B", "ada@example.com", Stage.QUALIFIED_LEAD)
    contact, is_new = store.save_contact(again, settings.cadence)
    assert (contact.name, is_new, contact.status) == ("Ada B", False, Status.OPTED_OUT.value)
    assert store.restart_followups(ada.id, settings.cadence) is False
    store.set_status(ada.id, Status.NEEDS_OWNER)
    assert store.get_contact(ada.id).status == Status.OPTED_OUT.value


def test_restart_after_a_reply(store, mailbox, ada, settings, writer):
    store.set_status(ada.id, Status.REPLIED)
    assert store.restart_followups(ada.id, settings.cadence) is True
    assert fast_forward(store, mailbox, 2)["sent"] == 1
