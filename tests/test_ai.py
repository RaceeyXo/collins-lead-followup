"""The agents with a scripted model: checks tools, validators and prompts, not quality."""

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from collins_followup.ai_writer import OPT_OUT_LINE, followup_writer, write_followup
from collins_followup.mailbox import strip_quoted
from collins_followup.models import Contact
from collins_followup.reply_agent import reply_agent, write_reply
from collins_followup.reply_classifier import quick_rules


def scripted(*steps):
    """A model that makes these (tool, args) calls in order; None is the final output."""
    remaining, seen = list(steps), []

    def respond(messages, info):
        seen.append(messages[-1])
        tool, args = remaining.pop(0)
        return ModelResponse(parts=[ToolCallPart(tool or info.output_tools[0].name, args)])

    return FunctionModel(respond), seen


def test_writer_fixes_a_placeholder_and_adds_the_opt_out():
    model, seen = scripted(
        (None, {"subject": "Hello", "body": "Hi [Name], a call?"}),
        (None, {"subject": "Hello", "body": "Hi Ada, a call?\n\nCollins"}),
    )
    contact = Contact(name="Ada", stage="qualified_lead", notes="Asked in May")
    with followup_writer.override(model=model):
        draft = write_followup(contact, [], {"offer": "Sales systems"}, 3, 4)
    assert draft.body == f"Hi Ada, a call?\n\nCollins\n\n{OPT_OUT_LINE}"
    first_prompt = str(seen[0])
    assert "Asked in May" in first_prompt and "last nudge" in first_prompt
    assert "placeholder" in str(seen[1])


def test_reply_agent_reads_the_knowledge_base(store):
    store.upsert_knowledge("offer", "What we do", "Sales systems")
    final = {"action": "reply", "reply": "Hi Ada", "reasoning": "offer"}
    final |= {"enough_information": True, "promises_an_action": False}
    model, seen = scripted(
        ("list_sections", {}),
        ("get_section", {"section": "prices"}),
        ("get_section", {"section": "offer"}),
        (None, final),
    )
    with reply_agent.override(model=model):
        assert write_reply(store, "Ada", "...", {}).reply == "Hi Ada"
    assert "no section 'prices'" in str(seen[2])
    assert "Sales systems" in str(seen[3])


def test_our_own_opt_out_line_is_not_an_opt_out():
    assert quick_rules(OPT_OUT_LINE) is None


@pytest.mark.parametrize(
    "quoted",
    [
        "On Mon, 21 Dec 2026 at 10:00, Collins <c@example.com> wrote:\n> Hi",
        "On Mon, 21 Dec 2026 at 10:00, Collins Long Name\n<c@example.com> wrote:\n\n> Hi",
        "-----Original Message-----\nHi",
        "From: Collins <c@example.com>\r\nSent: Monday\r\nTo: Ada\r\n\r\nHi",
        "________________________________\nFrom: Collins",
    ],
)
def test_strip_quoted(quoted):
    assert strip_quoted(f"Yes please.\n\n{quoted}") == "Yes please."


def test_strip_quoted_keeps_normal_sentences():
    text = "On Monday I am free.\nFrom: my side all good."
    assert strip_quoted(text) == text
