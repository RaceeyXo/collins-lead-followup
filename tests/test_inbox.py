from datetime import timedelta

import pytest

from collins_followup import decide as decide_module
from collins_followup.inbox import handle_message
from collins_followup.models import Event, Status, now_utc
from collins_followup.reply_agent import AgentReply
from collins_followup.reply_classifier import Classification
from collins_followup.scheduler import fast_forward

from .conftest import reply


@pytest.fixture
def ai(monkeypatch):
    """Sets what the two reply models answer. Unset means: calling them is a mistake."""

    class AI:
        label, needs_human, answer = None, False, None

    def classify(_):
        assert AI.label, "the classifier should not run"
        return Classification(label=AI.label, needs_human=AI.needs_human, reason="why")

    def write(*_):
        assert AI.answer is not None, "the reply agent should not run"
        fields = {"action": "reply", "reply": "Hi Ada", "reasoning": "offer"}
        fields |= {"enough_information": True, "promises_an_action": False}
        return AgentReply(**(fields | AI.answer))

    monkeypatch.setattr(decide_module, "classify_reply", classify)
    monkeypatch.setattr(decide_module, "write_reply", write)
    return AI


def handle(store, mailbox, mail):
    mailbox.receive(mail)
    return handle_message(store, mailbox, mail.id)


def status(store, contact):
    return store.get_contact(contact.id).status


def test_hot_reply_alerts_the_owner_and_stops_nudges(store, mailbox, ada, ai, writer):
    ai.label = "hot"
    assert handle(store, mailbox, reply(body="Call me"))["action"] == "hand_over"
    [alert] = mailbox.sent
    assert alert["to"] == "owner@example.com" and alert["subject"] == "Hot lead: Ada"
    assert "Call me" in alert["body"]
    assert mailbox.flagged == ["r1"] and mailbox.list_new() == []
    assert status(store, ada) == Status.NEEDS_OWNER.value
    assert fast_forward(store, mailbox, 30)["sent"] == 0
    assert store.headline_numbers()["revived_value"] == 2500


def test_warm_reply_is_answered_in_the_thread(store, mailbox, ada, ai):
    ai.label, ai.answer = "warm", {}
    assert handle(store, mailbox, reply())["action"] == "reply"
    [answer] = mailbox.sent
    assert answer["to"] == "ada@example.com" and answer["subject"] == "Re: Hello"
    assert answer["thread"].thread_id == "t1" and answer["thread"].references == ["<r1@x>"]
    assert [m.direction for m in store.history(ada.id)] == ["in", "out"]


@pytest.mark.parametrize(
    "answer",
    [{"action": "hand_over"}, {"enough_information": False}, {"promises_an_action": True}],
)
def test_code_overrules_a_weak_answer(store, mailbox, ada, ai, answer):
    ai.label, ai.answer = "warm", answer
    assert handle(store, mailbox, reply())["action"] == "hand_over"
    assert [m["to"] for m in mailbox.sent] == ["owner@example.com"]


def test_attachments_and_needs_human_go_to_the_owner(store, mailbox, ada, ai):
    ai.label = "warm"
    assert handle(store, mailbox, reply(has_attachments=True))["action"] == "hand_over"
    store.set_status(ada.id, Status.REPLIED)
    ai.label, ai.needs_human = "cold", True
    assert handle(store, mailbox, reply("r2"))["action"] == "hand_over"


def test_automatic_answers_are_capped(store, mailbox, ada, ai):
    ai.label, ai.answer = "warm", {}
    actions = [handle(store, mailbox, reply(f"r{i}"))["action"] for i in range(4)]
    assert actions == ["reply", "reply", "reply", "hand_over"]


def test_cold_reply_closes_quietly(store, mailbox, ada, ai, writer):
    ai.label = "cold"
    assert handle(store, mailbox, reply(body="We chose someone else"))["action"] == "close"
    assert mailbox.sent == [] and fast_forward(store, mailbox, 30)["sent"] == 0


@pytest.mark.parametrize("body", ["Unsubscribe please", "STOP.", "No thanks!", "no, thank you"])
def test_opt_out_needs_no_ai(store, mailbox, ada, ai, body):
    assert handle(store, mailbox, reply(body=body))["action"] == "opt_out"
    assert status(store, ada) == Status.OPTED_OUT.value and mailbox.sent == []


def test_quoted_text_is_not_an_opt_out(store, mailbox, ada, ai):
    ai.label = "hot"
    body = "Yes, call me\n\nFrom: Collins\nSent: Monday\n\nReply unsubscribe to stop"
    assert handle(store, mailbox, reply(body=body))["action"] == "hand_over"


@pytest.mark.parametrize(
    "mail",
    [
        reply(sent_by_us=True),
        reply(sender="demo@localhost"),
        reply(sender="stranger@example.com"),
        reply(headers={"auto-submitted": "auto-replied"}),
        reply(headers={"precedence": "bulk"}),
        reply(received_at=now_utc() - timedelta(days=5)),
    ],
    ids=["sent", "own-address", "stranger", "out-of-office", "bulk", "before-import"],
)
def test_guards_skip_without_stopping_the_cadence(store, mailbox, ada, ai, mail):
    assert "skipped" in handle(store, mailbox, mail)
    assert status(store, ada) == Status.ACTIVE.value and store.history(ada.id) == []


def test_reply_from_another_address_is_matched_by_thread(store, mailbox, ada, ai, writer):
    fast_forward(store, mailbox, 2)
    thread_id = store.history(ada.id)[0].thread_id
    ai.label = "hot"
    mail = reply(sender="ada@home.example", thread_id=thread_id)
    assert handle(store, mailbox, mail)["contact_id"] == ada.id


def test_bounce_stops_but_a_delay_does_not(store, mailbox, ada, ai, writer):
    fast_forward(store, mailbox, 2)
    thread_id = store.history(ada.id)[0].thread_id
    daemon = {"sender": "mailer-daemon@googlemail.com", "thread_id": thread_id}
    delay = reply("d1", subject="Delivery Status Notification (Delay)", **daemon)
    assert "skipped" in handle(store, mailbox, delay)
    assert status(store, ada) == Status.ACTIVE.value
    failure = reply("d2", body="Address not found", subject="Delivery failure", **daemon)
    assert handle(store, mailbox, failure)["action"] == "bounced"
    assert status(store, ada) == Status.BOUNCED.value


def test_message_is_handled_once(store, mailbox, ada, ai):
    ai.label = "hot"
    handle(store, mailbox, reply())
    assert handle(store, mailbox, reply()) is None
    assert len(mailbox.sent) == 1 and mailbox.list_new() == []


def test_owner_keeps_the_conversation(store, mailbox, ada, ai):
    store.set_status(ada.id, Status.NEEDS_OWNER, "Wants a call")
    assert handle(store, mailbox, reply())["reason"] == "Wants a call"
    assert [m["to"] for m in mailbox.sent] == ["owner@example.com"]


def test_ai_outage_stops_nudges_then_reaches_the_owner(store, mailbox, ada, monkeypatch, writer):
    def broken(_):
        raise TimeoutError("model is down")

    monkeypatch.setattr(decide_module, "classify_reply", broken)
    for attempt in range(3):
        with pytest.raises(TimeoutError):
            handle(store, mailbox, reply())
        assert store.get_contact(ada.id).next_followup_at is None
        assert len(mailbox.sent) == (1 if attempt == 2 else 0)
    assert status(store, ada) == Status.NEEDS_OWNER.value
    assert store.list_events()[0].status == "gave_up" and mailbox.list_new() == []


def test_failed_answer_is_not_sent_twice(store, mailbox, ada, ai):
    ai.label, ai.answer = "warm", {}
    mailbox.fail_send = True
    with pytest.raises(ConnectionError):
        handle(store, mailbox, reply())
    mailbox.fail_send = False
    assert handle(store, mailbox, reply())["action"] == "hand_over"
    assert [m["to"] for m in mailbox.sent] == ["owner@example.com"]


def test_message_of_a_crashed_process_is_picked_up_again(store, mailbox, ada, ai):
    ai.label = "hot"
    event = store.start_event("r1")
    mailbox.receive(reply())
    assert handle_message(store, mailbox, "r1") is None
    assert mailbox.list_new() == ["r1"], "still being worked on, so it keeps no label"
    with store.session.begin() as db:
        db.get(Event, event.id).updated_at = now_utc() - timedelta(minutes=11)
    assert handle_message(store, mailbox, "r1")["action"] == "hand_over"
