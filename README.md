# Flugalarm – Flight Price Alerts

A web app (PWA) that watches flight prices for you. You describe a trip
(route, travel window, max. stops, max. price), a background worker checks
prices on a schedule, rates them against the price history, and sends a push
notification when a fare fits.

Built as a learning and portfolio project during my studies in AI for Business.

![Alert list](docs/screenshots/alarme.jpg)

| Price history and offers | New alert from one sentence |
|---|---|
| ![Detail view](docs/screenshots/detail.jpg) | ![New alert](docs/screenshots/neuer-alarm.jpg) |

*Screenshots from the built-in demo mode (sample data).*

## Status

**The code for all features is done, and it is tested. The app is not deployed.**

| What | State |
|---|---|
| Backend, database, auth, alerts, worker, statistics, push, Claude texts | Done, covered by tests |
| Web client (login, alerts, detail view, push) | Done, browser-tested |
| Live flight prices | Working via [Ignav](https://ignav.com). The app first used the Amadeus Self-Service API, which Amadeus shut down on 17 July 2026. The flight source sits behind one interface (`Flugsuche`), so switching providers meant one new client class and a one-line change in the worker. |
| Deployment | Open. Needs Supabase, an Anthropic key and VAPID keys. |

You can still see the whole client working: the **demo mode** answers every
backend call in the browser with sample data (see Quick start).

## Features

- Create alerts by form, or type one sentence ("Munich to Lisbon in October,
  max 250 €") and Claude fills in the form for you.
- A worker process checks due alerts on a schedule and stores every result as
  price history, even when nothing matches.
- Prices are rated with plain statistics (median, deviation, best price so
  far), not by an AI.
- Push notifications via Web Push, also on iPhone (iOS 16.4+, installed PWA).
- Claude writes the short notification text. If Claude is down, a template
  takes over and the core feature keeps working.
- Account deletion removes all data (GDPR).

## Architecture

```mermaid
flowchart LR
    U[Browser / iPhone PWA] -->|HTTPS + JWT| API[FastAPI API]
    U -->|login only| SB[Supabase Auth]
    API --> DB[(PostgreSQL)]
    W[Worker<br/>APScheduler] --> DB
    W -->|Flugsuche interface| FS[Ignav<br/>flight price API]
    W -->|Texter interface| C[Claude API]
    W -->|PushVersand interface| P[Web Push / VAPID]
    P --> U
```

Three rules shaped the design:

1. **The client is dumb.** It shows data and sends forms. Every rating happens
   in the backend.
2. **No secrets in the client.** API keys live only in backend environment
   variables.
3. **Claude writes, it does not decide.** Price rating is deterministic Python.
   Claude only turns text into search criteria and writes short explanations.

Two processes share one database: the API answers fast, and the worker does
the slow external calls. Every external service sits behind a small Python
protocol, so tests swap in fakes and never touch the network.

## Tech stack

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2.0 (async), Alembic, Pydantic v2, APScheduler, uv
- **Database:** PostgreSQL 16 (Docker locally, Supabase planned)
- **Client:** plain HTML, CSS and JavaScript as a PWA. No framework, no Node.
- **Auth:** Supabase Auth, backend verifies the JWT
- **AI:** Claude API with structured output (Pydantic schemas)
- **Push:** Web Push with VAPID (`pywebpush`)
- **Quality:** pytest, ruff, mypy (strict)

## Quick start

**See the client in demo mode (no backend, no accounts):**

```bash
cd web
python -m http.server 3000
```

Open <http://localhost:3000/?demo> and log in with any email and password.

**Run the backend** (needs [uv](https://docs.astral.sh/uv/) and Docker):

```bash
docker compose up -d db
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload    # API on :8000, docs on /docs
uv run python -m app.jobs.worker         # worker, second terminal
```

One real price search (needs `IGNAV_API_KEY` in `backend/.env`):

```bash
uv run python -m scripts.flugsuche MUC BCN 2027-03-12 --rueckflug 2027-03-19
```

`make help` lists all shortcuts.

## Tests

```bash
cd backend
uv run pytest -q
uv run ruff check . && uv run mypy app
```

387 tests, all passing against PostgreSQL 16. Without a database, the 147 integration tests skip themselves.

Integration tests run against a real PostgreSQL and skip themselves when no
database is reachable. No test calls an external API.

## Roadmap

| Milestone | Content | Status |
|---|---|---|
| M0 | Project setup, `/health`, Docker | ✅ |
| M1 | Data model, 6 tables, first migration | ✅ |
| M2 | Auth chain with Supabase JWT | ✅ |
| M3 | CRUD for price alerts | ✅ |
| M4 | Web client with login and alert management | ✅ |
| M5 | Flight search client (Amadeus, replaced by Ignav) | ✅ |
| M6 | Worker connects alerts and flight search | ✅ |
| M7 | Price statistics rate offers | ✅ |
| M8 | Push notifications via Web Push | ✅ |
| M9 | Result view with detail page and deep link | ✅ |
| M10 | Claude writes notification texts | ✅ |
| M11 | Free text fills in the alert form | ✅ |
| M12 | Hardening (rate limit, logging, cleanup) ✅ · deployment open | 🟡 |
| Next | Deployment | ⬜ |

Planning documents are in German: [`docs/PROJEKTPLAN.md`](docs/PROJEKTPLAN.md)
(architecture, data model, risks) and
[`docs/PLATTFORM-WEB.md`](docs/PLATTFORM-WEB.md) (why web instead of native iOS).

## How this was built

I built this project with [Claude Code](https://claude.com/claude-code) as an
AI pair programmer. I set the requirements, made the product and architecture
decisions (for example: web instead of iOS, Supabase instead of custom auth,
statistics instead of AI for the price rating), and reviewed and tested every
milestone before moving on. Claude Code wrote most of the code under that
direction and explained each step.
