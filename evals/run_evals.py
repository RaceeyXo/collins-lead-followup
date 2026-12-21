"""Run every golden reply through decide() and report label and action.

Run with: python -m evals.run_evals

Real model calls: about 80 requests, more than the 50 a day of a free OpenRouter account.
"""

from dataclasses import dataclass
from functools import lru_cache

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from collins_followup.ai_writer import format_history, load_profile
from collins_followup.crm import CRMStore, make_engine
from collins_followup.decide import Decision, decide
from collins_followup.knowledge import seed
from collins_followup.models import Message, now_utc
from evals.golden_replies import GOLDEN_REPLIES

FIRST_EMAIL = """Hi Ada,

In November you asked about a sales system. If more repeatable sales is still on your list, a short
call is enough to map out what yours could look like. Would that help?

Collins"""


@lru_cache
def eval_store() -> CRMStore:
    """The knowledge base files in a throwaway database, so evals never touch real contacts."""
    store = CRMStore(make_engine("sqlite:///file:evals?mode=memory&cache=shared&uri=true"))
    seed(store)
    return store


def run_pipeline(reply: str) -> Decision:
    history = [
        Message(direction="out", subject="Your sales system", body=FIRST_EMAIL, sent_at=now_utc()),
        Message(direction="in", subject="Re: Your sales system", body=reply, sent_at=now_utc()),
    ]
    return decide(eval_store(), "Ada Example", reply, format_history(history), load_profile())


@dataclass
class LabelMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.expected_output["label"] in (None, ctx.output.label.value)


@dataclass
class ActionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.action == ctx.expected_output["action"]


dataset = Dataset(
    name="golden-replies",
    cases=[
        Case(name=name, inputs=reply, expected_output={"label": label, "action": action})
        for name, reply, label, action in GOLDEN_REPLIES
    ],
    evaluators=[LabelMatches(), ActionMatches()],
)

if __name__ == "__main__":
    eval_store()
    report = dataset.evaluate_sync(run_pipeline, max_concurrency=2)
    report.print(include_input=False, include_output=True, include_durations=False)
