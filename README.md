# Flugalarm – Flight Price Alerts

A web app (PWA) that watches flight prices for you. You describe a trip
(route, travel window, max. stops, max. price). A background worker searches
the whole travel window for the cheapest dates, rates the price against its
history, and sends a push notification to your phone or laptop when a fare
fits. One tap on "Zum Angebot" takes you to the airline's booking page.

Built as a learning and portfolio project during my studies in AI for Business.

**Try the demo:** <https://flugalarm-adriano.netlify.app/?demo>
(sample data, no account needed, log in with any email and password)

![Start screen](docs/screenshots/start-laptop.jpg)

| Phone | Your alerts | Price history and offers |
|---|---|---|
| ![Start on iPhone](docs/screenshots/start-handy.jpg) | ![Alert list](docs/screenshots/alarme-handy.jpg) | ![Detail view](docs/screenshots/detail-handy.jpg) |

## Status

**Live and working end to end.** Tested on a Windows laptop (Chrome, installed
as an app) and on an iPhone 15 (Safari, added to the home screen):
create an alert → the worker finds a real price → push notification arrives →
tap opens the offer → booking link to the airline.

| Part | Where it runs |
|---|---|
| Web app (PWA) | Netlify |
| API and worker | Railway (one Docker image, two services) |
| Database and login | Supabase (PostgreSQL, EU region) |
| Flight prices | [Ignav](https://ignav.com) |
| Notification texts, free-text form | Claude API |

The backend runs on a free trial. When it ends, the demo link above keeps
working because the demo mode needs no server.

## Features

- **Cheapest dates, not fixed dates.** You give a window ("8 to 19 December"),
  the worker checks every departure day and trip length in it. On the first
  real test, Munich to Rome cost 316 € on the first day of the window and
  108 € three days later.
- **Real prices only.** The flight API also returns bus connections. They are
  filtered out, so a 23-hour Flixbus ride never shows up as a "flight deal".
- **Price rating with statistics, not AI.** Median, deviation and best price
  so far decide whether a fare is good.
- **Push notifications** via Web Push, on the laptop and on the iPhone
  (iOS 16.4+, app on the home screen).
- **Claude writes, it does not decide.** Claude turns one sentence ("a week in
  London in January, max 300 euros") into a filled form and writes the short
  notification text. If Claude is down, a built-in template takes over.
- **Booking link on demand.** The link is fetched only when you tap, so the
  app does not spend API calls on offers nobody books.
- **GDPR basics.** Account deletion removes all data; the database is hosted in the EU.

## Architecture

```mermaid
flowchart LR
    U[Browser / iPhone PWA<br/>Netlify] -->|HTTPS + JWT| API[FastAPI API<br/>Railway]
    U -->|login only| SB[Supabase Auth]
    API --> DB[(PostgreSQL<br/>Supabase)]
    W[Worker<br/>APScheduler, Railway] --> DB
    W -->|Flugsuche / Terminsuche| FS[Ignav<br/>flight prices]
    API -->|Buchungsquelle| FS
    W -->|Texter| C[Claude API]
    API -->|Auswerter| C
    W -->|PushVersand| P[Web Push / VAPID]
    P --> U
```

Three rules shaped the design:

1. **The client is dumb.** It shows data and sends forms. Every rating happens
   in the backend.
2. **No secrets in the client.** API keys live only in backend environment
   variables.
3. **Claude writes, it does not decide.** Price rating is deterministic Python.

Two processes share one database: the API answers fast, and the worker does
the slow external calls. Every external service sits behind a small Python
protocol, so tests swap in fakes and never touch the network. That paid off:
when Amadeus shut down its self-service API in July 2026, switching to Ignav
meant one new client class and no change to the rest of the app.

## Tech stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0 (async), Alembic, Pydantic v2, APScheduler, uv
- **Database and auth:** PostgreSQL on Supabase; the backend verifies Supabase's ES256 tokens against the public key (JWKS)
- **Client:** plain HTML, CSS and JavaScript as a PWA. No framework, no Node. GSAP and Lenis for one intro animation and smooth scrolling.
- **AI:** Claude API with structured output (Pydantic schemas)
- **Push:** Web Push with VAPID (`pywebpush`)
- **Hosting:** Netlify (web), Railway (API and worker, Docker)
- **Quality:** pytest, ruff, mypy (strict)

## Quick start

**See the client in demo mode (no backend, no accounts):**

```bash
cd web
python -m http.server 3000
```

Open <http://localhost:3000/?demo> and log in with any email and password.

**Run the backend** (needs [uv](https://docs.astral.sh/uv/) and a PostgreSQL database):

```bash
cd backend
cp .env.example .env            # fill in the values, see the comments
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload    # API on :8000, docs on /docs
uv run python -m app.jobs.worker         # worker, second terminal
```

One real price search (needs `IGNAV_API_KEY` in `backend/.env`):

```bash
uv run python -m scripts.flugsuche MUC BCN 2027-03-12 --rueckflug 2027-03-19
```

## Tests

```bash
cd backend
uv run pytest -q
uv run ruff check . && uv run mypy app
```

418 tests, all passing against PostgreSQL 16. Integration tests skip
themselves when no database is reachable. No test calls an external API: the
flight API, Claude and Web Push are replaced by fakes, and the flight API
tests run against real recorded responses.

## Milestones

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
| M12 | Hardening and deployment | ✅ |
| Extra | Cheapest dates in the window, booking links, new design | ✅ |

Planning documents are in German: [`docs/PROJEKTPLAN.md`](docs/PROJEKTPLAN.md)
(architecture, data model, risks) and
[`docs/PLATTFORM-WEB.md`](docs/PLATTFORM-WEB.md) (why web instead of native iOS).

## How this was built

I built this project with [Claude Code](https://claude.com/claude-code) as an
AI pair programmer. I set the requirements and made the product decisions:
web instead of iOS, Supabase instead of custom auth, statistics instead of AI
for the price rating, Ignav after Amadeus shut down, no subscription for
hosting, and the visual design. The cabin window photo on the start screen is
my own image, generated with Higgsfield. I tested every milestone myself,
on the laptop and on my iPhone, before moving on. Claude Code wrote most of
the code under that direction and explained each step.
