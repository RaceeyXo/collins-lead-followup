import re

import pytest

from collins_followup.config import Settings
from collins_followup.importer import dedupe, parse_contacts_csv
from collins_followup.models import Base, Stage

from .conftest import MIGRATIONS, ROOT

SAMPLE = ROOT / "data" / "sample_contacts.csv"


def test_parse_sample_csv():
    contacts = parse_contacts_csv(SAMPLE.read_text())
    assert len(contacts) == 3
    assert contacts[0].stage is Stage.QUALIFIED_LEAD


@pytest.mark.parametrize(
    "row",
    ["Ada,not-an-email,qualified_lead", ",a@b.co,qualified_lead", "Ada,a@b.co,unknown_stage"],
)
def test_bad_row_names_the_line(row):
    with pytest.raises(ValueError, match="Line 2"):
        parse_contacts_csv(f"name,email,stage\n{row}\n")


def test_dedupe_ignores_case():
    text = "name,email,stage\nA,x@y.co,past_customer\nB,X@Y.co,past_customer\n"
    assert [c.name for c in dedupe(parse_contacts_csv(text))] == ["A"]


def test_live_mode_needs_real_values():
    problems = " ".join(Settings(demo_mode=False, google_refresh_token="").live_mode_problems())
    assert "GOOGLE_REFRESH_TOKEN" in problems and "BUSINESS_PROFILE_PATH" in problems


def test_migration_matches_the_models():
    sql = "".join(path.read_text(encoding="utf-8") for path in MIGRATIONS)
    for table in Base.metadata.sorted_tables:
        block = re.search(rf"create table {table.name} \((.*?)\n\);", sql, re.DOTALL).group(1)
        columns = set(re.findall(r"^  ([a-z_]+) (?!\()", block, re.MULTILINE)) - {"check"}
        assert columns == {column.name for column in table.columns}
        assert f"alter table {table.name} enable row level security" in sql


def test_openrouter_models_route_only_to_endpoints_with_tool_calls():
    from collins_followup.config import model_settings

    assert model_settings("openrouter:z-ai/glm-5.3:free") == {
        "openrouter_provider": {"require_parameters": True}
    }
    assert model_settings("anthropic:claude-sonnet-5-5") == {}
