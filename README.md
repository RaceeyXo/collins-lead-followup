# Collins lead follow-up

An AI system that follows up with qualified leads and past customers, sorts their
replies, and keeps a simple CRM of every contact. It is being built as a demo for
Collins's business (exact business name still to confirm), and later as a product
for online coaches and course creators.

**The story it tells:** a lead or past customer goes quiet. The system drafts a
personal follow-up from their history, nudges them on a set cadence until they
answer, and the moment they reply, the AI sorts them as hot, warm or cold and the
owner gets an alert. Every contact has a CRM page with who they are and
everything said so far.

## Status

Starter skeleton. The app runs, imports a CSV of contacts and lists them. The AI
writer, email sending, reply sorting and scheduler are stubs marked `TODO`.

## Setup

Needs Python 3.11 or newer.

```bash
git clone https://github.com/RaceeyXo/collins-lead-followup.git
cd collins-lead-followup
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env             # then fill in your keys
```

## Run

```bash
uvicorn collins_followup.main:app --reload
```

Then open http://localhost:8000/docs to try the endpoints. To load the sample
contacts:

```bash
curl -F "file=@data/sample_contacts.csv" http://localhost:8000/contacts/import
curl http://localhost:8000/contacts
```

## Test

```bash
pytest
ruff check .
```

## Environment variables

All are listed in `.env.example`.

| Variable | What it's for |
| --- | --- |
| `DATABASE_URL` | SQLite locally, Postgres or Supabase when deployed |
| `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` | AI writer and reply classifier |
| `EMAIL_PROVIDER`, `EMAIL_API_KEY`, `EMAIL_FROM` | Sending follow-ups (Resend or similar) |
| `OWNER_ALERT_EMAIL` | Where hot-lead alerts go |
| `BUSINESS_PROFILE_PATH` | Offer, tone and typical client fed to the AI writer |
| `FOLLOWUP_CADENCE_DAYS` | Days between nudges, e.g. `2,4,7,14` |
| `DEMO_MODE` | Seeded contacts and the fast-forward button |

## Project layout

```
src/collins_followup/
  main.py              FastAPI app and routes (entry point)
  config.py            Settings from environment / .env
  models.py            Contact, Message, Stage, ReplyLabel
  importer.py          CSV upload and add-contact form
  crm.py               Contact, deal and message storage (in memory for now)
  ai_writer.py         LLM prompt and follow-up drafts
  scheduler.py         Cadence, due follow-ups, demo fast-forward
  email_sender.py      Sending follow-ups and owner alerts
  reply_classifier.py  Hot / warm / cold / unsubscribe sorting
data/
  sample_contacts.csv            Example import file
  business_profile.example.json  Example business profile
docs/
  links.md             Links and references for the project
tests/
  test_basics.py       Health check and CSV import tests
```

## Roadmap

From the build plan:

1. **Import:** CSV upload and add-contact form, each contact with a stage (qualified lead, active customer, past customer) and notes. *(started)*
2. **Database:** contacts, deals, messages and follow-up steps (SQLAlchemy; Supabase or Postgres).
3. **AI writer:** drafts each follow-up from the contact's stage, notes, last message and the business profile.
4. **Scheduler:** cron or queue job that sends due follow-ups and skips anyone who replied.
5. **Channel:** email first (Resend or similar); WhatsApp or SMS sandbox only if time allows.
6. **Reply classifier:** labels replies hot, warm, cold or unsubscribe, and alerts the owner on hot.
7. **CRM view:** contact list by stage, a page per contact with details, deal value, history and next follow-up, plus headline numbers (follow-ups sent, reply rate, deals revived).
8. **Demo mode:** Collins's business profile, seeded contacts shaped like his pipeline, and a fast-forward button so a two-week cadence plays out in two minutes.

**Out of scope for the first demo:** syncing with an outside CRM, billing,
multi-user accounts, WhatsApp production approval.

## Links

Project links and references live in [docs/links.md](docs/links.md).
