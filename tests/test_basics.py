from pathlib import Path

from fastapi.testclient import TestClient

from collins_followup.importer import parse_contacts_csv
from collins_followup.main import app
from collins_followup.models import Stage

SAMPLE = Path(__file__).parent.parent / "data" / "sample_contacts.csv"


def test_health():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_parse_sample_csv():
    contacts = parse_contacts_csv(SAMPLE.read_text())
    assert len(contacts) == 3
    assert contacts[0].stage is Stage.QUALIFIED_LEAD
