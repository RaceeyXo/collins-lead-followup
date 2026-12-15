"""App entry point. Run with: uvicorn collins_followup.main:app --reload"""

from fastapi import FastAPI, HTTPException, UploadFile

from . import __version__
from .crm import CRMStore
from .importer import dedupe, parse_contacts_csv
from .models import Stage

app = FastAPI(title="Collins lead follow-up", version=__version__)
store = CRMStore()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.post("/contacts/import")
async def import_contacts(file: UploadFile) -> dict[str, int]:
    text = (await file.read()).decode("utf-8")
    try:
        contacts = dedupe(parse_contacts_csv(text))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for c in contacts:
        store.add_contact(c)
    return {"imported": len(contacts)}


@app.get("/contacts")
def list_contacts(stage: Stage | None = None) -> list[dict]:
    return [c.__dict__ for c in store.list_contacts(stage)]


@app.get("/contacts/{contact_id}")
def contact_page(contact_id: int) -> dict:
    contact = store.get_contact(contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return {"contact": contact.__dict__, "history": [m.__dict__ for m in store.history(contact_id)]}


@app.get("/stats")
def stats() -> dict[str, int]:
    return store.headline_numbers()
