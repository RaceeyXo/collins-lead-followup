import pytest
from fastapi.testclient import TestClient

from collins_followup.crm import get_store
from collins_followup.main import app
from collins_followup.models import Stage

from .conftest import ROOT

CSV = (ROOT / "data" / "sample_contacts.csv").read_bytes()


@pytest.fixture
def client(store):
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app, headers={}, follow_redirects=False)
    app.dependency_overrides.clear()


@pytest.fixture
def admin(client):
    client.auth = ("admin", "secret")
    return client


def test_health_is_open_and_the_rest_is_not(client, settings):
    assert client.get("/health").json()["status"] == "ok"
    for route in app.routes:
        if getattr(route, "path", "").startswith("/api"):
            path = route.path.format(contact_id=1, entry_id=1)
            for method in route.methods:
                assert client.request(method, path).status_code == 401, route.path
    settings.dashboard_password = ""
    assert client.get("/api/stats", auth=("admin", "")).status_code == 401


def test_import_list_and_open(admin):
    files = {"file": ("c.csv", b"\xef\xbb\xbf" + CSV)}
    assert admin.post("/api/contacts/import", files=files).json() == {"imported": 3, "updated": 0}
    assert admin.post("/api/contacts/import", files=files).json() == {"imported": 0, "updated": 3}
    [chi] = admin.get("/api/contacts", params={"stage": Stage.ACTIVE_CUSTOMER.value}).json()
    page = admin.get(f"/api/contacts/{chi['id']}").json()
    assert page["contact"]["status"] == "not_enrolled" and page["history"] == []
    assert admin.get("/api/contacts/999").status_code == 404
    url = f"/api/contacts/{chi['id']}/followups"
    assert admin.post(url, json={"action": "restart"}).status_code == 409


def test_bad_imports_get_a_clear_error(admin):
    for content in (b"name\nAda", b"name,email,stage\nA,bad,past_customer", b"\xff\xfe\x00"):
        response = admin.post("/api/contacts/import", files={"file": ("c.csv", content)})
        assert response.status_code == 400 and response.json()["detail"]


def test_demo_flow_through_the_api(admin, ada, writer):
    sent = admin.post("/api/demo/fast-forward", json={"days": 2}).json()
    assert sent == {"days": 2, "sent": 1, "failed": 0}
    url = f"/api/demo/contacts/{ada.id}/reply"
    assert admin.post(url, json={"body": "Unsubscribe"}).json()["action"] == "opt_out"
    stats = admin.get("/api/stats").json()
    assert (stats["followups_sent"], stats["reply_rate"]) == (1, 1.0)
    assert admin.get("/api/events").json()[0]["status"] == "processed"


def test_live_mode_blocks_demo_routes_and_unready_sending(admin, ada, settings):
    settings.demo_mode = False
    assert admin.post("/api/demo/fast-forward", json={"days": 1}).status_code == 403
    assert admin.post("/api/run").status_code == 409


def test_edit_knowledge_base(admin, store):
    store.upsert_knowledge("offer", "A", "one")
    store.upsert_knowledge("offer", "B", "two")
    entry = admin.get("/api/knowledge-base").json()[0]
    url = f"/api/knowledge-base/{entry['id']}"
    assert admin.put(url, json={"title": "A", "content": "new"}).json()["content"] == "new"
    assert admin.put(url, json={"title": "B", "content": "x"}).status_code == 409
