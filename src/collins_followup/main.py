"""App entry point. Run with: uvicorn collins_followup.main:app --reload"""

import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, HTTPException, UploadFile
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from . import __version__
from .config import get_settings
from .crm import CRMStore, get_store
from .importer import dedupe, parse_contacts_csv, row_to_contact
from .inbox import handle_message
from .knowledge import seed
from .mailbox import DemoMailbox, InboundMail, open_mailbox
from .models import Contact, Stage, Status
from .scheduler import fast_forward
from .worker import run_once

SAMPLE_CONTACTS = Path("data/sample_contacts.csv")
DASHBOARD = Path("dashboard/dist")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    if settings.demo_mode:
        store = get_store()
        if not store.list_contacts():
            for data in parse_contacts_csv(SAMPLE_CONTACTS.read_text(encoding="utf-8")):
                store.save_contact(data, settings.cadence)
        if not store.knowledge_sections():
            seed(store)
    yield


app = FastAPI(title="Collins lead follow-up", version=__version__, lifespan=lifespan)
security = HTTPBasic(auto_error=False)


def require_login(
    credentials: Annotated[HTTPBasicCredentials | None, Depends(security)],
) -> None:
    settings = get_settings()
    valid = (
        credentials is not None
        and settings.dashboard_password != ""
        and secrets.compare_digest(
            credentials.username.encode(), settings.dashboard_username.encode()
        )
        and secrets.compare_digest(
            credentials.password.encode(), settings.dashboard_password.encode()
        )
    )
    if not valid:
        raise HTTPException(status_code=401, detail="Wrong username or password")


def require_demo() -> None:
    if not get_settings().demo_mode:
        raise HTTPException(status_code=403, detail="Only available in demo mode")


Store = Annotated[CRMStore, Depends(get_store)]
api = APIRouter(prefix="/api", dependencies=[Depends(require_login)])


def find_contact(contact_id: int, store: Store) -> Contact:
    contact = store.get_contact(contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return contact


FoundContact = Annotated[Contact, Depends(find_contact)]


class NewContact(BaseModel):
    name: str
    email: str
    stage: Stage
    deal_value: float = Field(default=0, ge=0)
    notes: str = ""


class FollowupAction(BaseModel):
    action: Literal["pause", "restart", "opt_out"]


class EntryUpdate(BaseModel):
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)


class DemoReply(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class FastForward(BaseModel):
    days: int = Field(ge=1, le=30)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@api.get("/session")
def session() -> dict[str, bool]:
    """Checks the login and tells the dashboard which mode it is in."""
    return {"demo_mode": get_settings().demo_mode}


@api.get("/stats")
def stats(store: Store) -> dict[str, float]:
    return store.headline_numbers()


@api.get("/contacts")
def list_contacts(store: Store, stage: Stage | None = None) -> list[dict]:
    return [c.as_dict() for c in store.list_contacts(stage)]


@api.post("/contacts", status_code=201)
def add_contact(new: NewContact, store: Store) -> dict:
    try:
        data = row_to_contact({**new.model_dump(), "stage": new.stage.value})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return store.save_contact(data, get_settings().cadence)[0].as_dict()


@api.post("/contacts/import")
def import_contacts(file: UploadFile, store: Store) -> dict[str, int]:
    try:
        # utf-8-sig also reads the files Excel saves.
        contacts = dedupe(parse_contacts_csv(file.file.read().decode("utf-8-sig")))
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="Save the file as CSV UTF-8") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    added = sum(store.save_contact(c, get_settings().cadence)[1] for c in contacts)
    return {"imported": added, "updated": len(contacts) - added}


@api.get("/contacts/{contact_id}")
def contact_page(contact: FoundContact, store: Store) -> dict:
    return {
        "contact": contact.as_dict(),
        "history": [m.as_dict() for m in store.history(contact.id)],
    }


@api.post("/contacts/{contact_id}/followups")
def change_followups(change: FollowupAction, contact: FoundContact, store: Store) -> dict:
    if change.action == "pause":
        store.set_status(contact.id, Status.PAUSED, "Paused by you")
    elif change.action == "opt_out":
        store.set_status(contact.id, Status.OPTED_OUT, "Opted out by you")
    elif not store.restart_followups(contact.id, get_settings().cadence):
        raise HTTPException(
            status_code=409, detail="Contacts who opted out and active customers get no follow-ups"
        )
    return store.get_contact(contact.id).as_dict()


@api.get("/events")
def events(store: Store) -> list[dict]:
    return [e.as_dict() for e in store.list_events()]


@api.post("/run")
def run_now(store: Store) -> dict[str, int]:
    """Do one worker pass right away. Claims in the database keep it apart from the worker."""
    try:
        mailbox = open_mailbox(get_settings())
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return run_once(store, mailbox)


@api.get("/knowledge-base")
def knowledge_base(store: Store) -> list[dict]:
    return [e.as_dict() for e in store.knowledge()]


@api.put("/knowledge-base/{entry_id}")
def update_entry(entry_id: int, change: EntryUpdate, store: Store) -> dict:
    try:
        entry = store.update_knowledge(entry_id, change.title, change.content)
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="That title is already used") from exc
    if entry is None:
        raise HTTPException(status_code=404, detail="Entry not found")
    return entry.as_dict()


@api.post("/demo/fast-forward", dependencies=[Depends(require_demo)])
def demo_fast_forward(jump: FastForward, store: Store) -> dict[str, int]:
    return fast_forward(store, DemoMailbox(), jump.days)


@api.post("/demo/contacts/{contact_id}/reply", dependencies=[Depends(require_demo)])
def demo_reply(reply: DemoReply, contact: FoundContact, store: Store) -> dict:
    """Pretend the contact answered. It takes the same path as a reply from Gmail."""
    history = store.history(contact.id)
    mail_id = f"demo-{uuid4()}"
    mailbox = DemoMailbox()
    mailbox.receive(
        InboundMail(
            id=mail_id,
            thread_id=history[-1].thread_id if history else mail_id,
            rfc_id=f"<{mail_id}@localhost>",
            from_address=contact.email,
            subject=history[-1].subject if history else "Hello",
            body=reply.body,
        )
    )
    try:
        return handle_message(store, mailbox, mail_id) or {}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not sort the reply: {exc}") from exc


app.include_router(api)

# The built dashboard. Mounted last, so the routes above take precedence.
if DASHBOARD.exists():
    app.mount("/", StaticFiles(directory=DASHBOARD, html=True), name="dashboard")
