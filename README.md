# Collins lead follow-up

An AI system that follows up with qualified leads and past customers, sorts their
replies, and keeps a simple CRM of every contact. It is being built as a demo for
Collins's business (exact business name still to confirm), and later as a product
for online coaches and course creators.

**The story it tells:** a lead or past customer goes quiet. The system drafts a
personal follow-up from their history and nudges them on a set cadence until they
answer. The moment they reply, the AI sorts them as hot, warm or cold, and the
owner gets an alert when it is their turn.

The architecture follows Datalumina's
[customer support automation](https://learn.datalumina.com/docs/customer-support-automation)
guide, adapted from answering support tickets to following up with leads.

## How it works

```
worker, every 60 s
  1. Read replies    guards -> save, stop the cadence -> classify -> Python decides
                       hot, or needs a person   alert the owner, label needs-human
                       warm                     answer from the knowledge base
                       cold                     close, send nothing
                       unsubscribe              never email again
  2. Send follow-ups due contacts -> claim -> write -> send in the same thread
```

The models propose, code decides. These rules are in Python and covered by tests:

- A reply stops the cadence before any AI runs, so an outage cannot cause a nudge to
  someone who already answered.
- Every nudge and every reply is claimed in the database first. If sending fails halfway,
  it goes to the owner instead of being sent again.
- An opt-out is final. Importing the contact again does not undo it.
- The AI never promises prices, dates or results. If the knowledge base has no answer,
  the owner gets the reply.
- After three failed attempts, a reply is handed to the owner, not dropped.

## Setup

Needs Python 3.11 or newer, [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
git clone https://github.com/RaceeyXo/collins-lead-followup.git
cd collins-lead-followup
uv sync --extra dev
cp .env.example .env
cd dashboard && npm install && npm run build && cd ..
```

In `.env`, set `OPENROUTER_API_KEY` (free at https://openrouter.ai/keys) and a
`DASHBOARD_PASSWORD`.

### Free models

By default both AI steps use `z-ai/glm-5.3:free` on OpenRouter. Free means limits:

- **20 requests a minute, 50 a day.** After buying $10 of OpenRouter credits once, 1,000 a day.
  A follow-up takes about 1 request; sorting and answering a reply takes 2 to 7.
- **Privacy.** Free providers may store prompts or train on them, and prompts here hold your
  contacts' names, notes and emails. Check the provider's policy, or your
  [privacy settings](https://openrouter.ai/settings/privacy), before using real contacts.
- When the limit is hit, follow-ups wait an hour and try again. A reply that cannot be sorted
  after three tries goes to the owner, so nothing is lost.

To switch models, change `CLASSIFIER_MODEL` and `WRITER_MODEL`. Any model with tool calling works;
for Claude, set `ANTHROPIC_API_KEY` and use the lines commented out in `.env.example`.

## Run the demo

```bash
uv run uvicorn collins_followup.main:app
```

Open http://localhost:8000 and log in. The sample contacts are already there.

1. Press **Next week**. The AI writes the follow-ups that fall due.
2. Open a contact, type an answer under **Reply as**, and send it. Try "Can we talk this
   week?", "Who is this for?" and "No thanks".
3. Watch the status change, and see the reason under **Activity**.

Demo mode sends no email. To start over, stop the app and delete `collins.db`.

## Go live with Gmail

1. **Database.** Create a Supabase project, then run `supabase link` and `supabase db push`.
   Set `DATABASE_URL` to the session pooler URL. Use a separate database from the demo.
2. **Gmail.** Follow the guide's
   [Gmail API access](https://learn.datalumina.com/docs/customer-support-automation/google-cloud)
   page, save the client as `credentials.json`, then run
   `uv run python scripts/get_refresh_token.py` and copy the values into `.env`.
   Check it with `uv run python scripts/gmail_check.py`, which sends nothing.
   While the Google app is in testing mode, the token expires every 7 days.
3. **Business facts.** Copy `data/business_profile.example.json` to a new file in `data/`, fill it
   in, and point `BUSINESS_PROFILE_PATH` at it. Extend `knowledge_base/` (see below) and load it
   with `uv run python -m collins_followup.knowledge`.
4. Set `OWNER_ALERT_EMAIL` and `DEMO_MODE=false`, then start the app and the worker:

```bash
uv run uvicorn collins_followup.main:app
uv run python -m collins_followup.worker
```

The worker refuses to start while something is missing. New contacts get their first email two
days after import, so there is time to pause anyone first.

### Knowledge base

`knowledge_base/` holds only what the business profile already said. The AI hands every other
question to the owner, so each fact added here is a question it can answer: how the program works,
how long it takes, what is included, tools it works with, common objections. Later, edit it in the
dashboard. Loading the files again overwrites those edits.

### Deploy

`docker compose up -d --build` runs the app and the worker from one image. The app listens on
`127.0.0.1:8080` only; open it through a tunnel with `ssh -L 8080:localhost:8080 <server>`. The
guide's [server setup](https://learn.datalumina.com/docs/customer-support-automation/server-setup)
page covers the rest. Run only one worker per inbox.

## Test

```bash
uv run pytest                    # no network, no API key
uv run ruff check .
uv run python -m evals.run_evals # 21 golden replies, about 80 model requests
```

Set `TEST_DATABASE_URL` to an **empty, throwaway** Postgres to run the tests against the real
migration. The tests drop everything in it.

Run the evals after every change to a prompt or the knowledge base. To try one email or reply:

```bash
uv run python playground/try_followup.py
uv run python -m playground.try_reply "Sounds good, who is it for?"
```

## Project layout

```
src/collins_followup/
  main.py              FastAPI app: API and dashboard (entry point)
  worker.py            Loop: read replies, then send due follow-ups (entry point)
  config.py            Settings from environment / .env
  models.py            Tables, stages, statuses and labels
  crm.py               All database reads and writes
  importer.py          CSV upload and add-contact form
  scheduler.py         Cadence, due follow-ups, demo fast-forward
  ai_writer.py         Writes follow-ups
  inbox.py             Handles one reply from start to finish
  guards.py            Skips bounces, auto-replies and bulk mail
  decide.py            Python's final call on each reply
  reply_classifier.py  Hot / warm / cold / unsubscribe
  reply_agent.py       Answers warm replies from the knowledge base
  knowledge.py         Loads knowledge_base/*.md into the database
  mailbox.py, gmail.py Demo mailbox and Gmail client
dashboard/             React dashboard (Vite, shadcn/ui)
knowledge_base/        What the AI may tell people
evals/                 Golden replies and the eval runner
playground/            Try one email without sending it
supabase/migrations/   Postgres tables
```

**Out of scope for the first demo:** syncing with an outside CRM, billing,
multi-user accounts, WhatsApp or SMS.

## Links

Project links and references live in [docs/links.md](docs/links.md).
