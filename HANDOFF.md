# HANDOFF.md — Arbeitsstand

**Stand:** 2026-11-29 · Branch **`main`**, gepusht nach GitHub
(`adrianoheinrich42-gif/Adriano`, öffentlich) · **App live und fertig.**

Projektordner (Windows): `C:\Users\adria\OneDrive\Dokumente\Flugalarm-Github-Project`.

## Wo die App läuft (Ende-zu-Ende vom Nutzer getestet: Laptop + iPhone 15)

| Teil | Wo | Hinweis |
|---|---|---|
| Web-App | Netlify, Seite `flugalarm-adriano` → https://flugalarm-adriano.netlify.app (Demo: `?demo`) | Upload per `netlify deploy --prod --dir web` aus dem Projektordner, **ohne GitHub** |
| API | Railway, Projekt `striking-charm`, Dienst `api` → https://api-production-84234ae4.up.railway.app | Upload per `railway up -s api -d` aus `backend/` |
| Worker | Railway, Dienst `worker` (Variable `ROLLE=worker`) | `railway up -s worker -d`; **nie zusätzlich lokal starten** (doppelte Prüfläufe) |
| DB + Login | Supabase, Projekt „Flight alarm“, eu-west-1, Data API aus | Site URL = Netlify-Adresse |
| Flugpreise | Ignav | Datums-Fächer: ≤ 7 Anfragen je Prüfung |
| Texte | Claude (Haiku 4.5), Guthaben des Nutzers | Haiku 5.5 wäre ~10× günstiger, nicht umgestellt |

**Railway ist ein Gratis-Trial (30 Tage / 5 $), kein Abo** — der Nutzer will
keins. Danach stoppen API und Worker; die Demo auf Netlify läuft weiter.
Schlüssel stehen in `backend/.env` (lokal) und als Railway-Variablen, nie im Repo.

**Design (29.11.):** „Kabine bei Nacht“ — Higgsfield-Foto eines Kabinenfensters
(`web/bilder/`, eigenes Bild), Unbounded + Manrope (noch über Google Fonts →
vor breiter Nutzung selbst hosten, DSGVO), GSAP + Lenis per CDN, Regeln aus
taste-skill / Impeccable / Emil Kowalski. Neue Designs zuerst im privaten
Artefakt https://claude.ai/artifact/TwtQCMP25yZ2gyMZmJSEAC zeigen.

**Offen (optional):** Supabase-Registrierung schließen, falls Fremde sich nicht
anmelden sollen (sonst verbrauchen sie Ignav-Anfragen) · Railway nach dem
Trial · Schriften selbst hosten · `docs/LERNNOTIZEN.md` (Interview-Vorbereitung)
noch nicht geschrieben.

Reihenfolge beim Einsteigen: `CLAUDE.md` → diese Datei → `git log` /
`git status`. `CLAUDE.md` enthält das Dauerwissen (Architektur, Regeln,
Entscheidungen), diese Datei nur den **aktuellen Stand**.

---

## Wo wir stehen

**Der Code ist fertig.** M0–M11 sind abgeschlossen, von M12 ist die Härtung
erledigt. **Offen ist nur noch das Deployment** — und das hängt an Konten, die
nur der Nutzer anlegen kann.

Was die App kann: anmelden · Alarm anlegen (per Formular **oder** in einem
Satz beschrieben) · Worker prüft im Takt bei **Ignav** · Preise werden
statistisch eingeordnet · bei einem Treffer geht eine Push raus, von Claude
formuliert · Tippen darauf öffnet die Detailansicht mit Einordnung,
Preisverlauf und Flügen · Konto samt aller Daten löschbar.

**Endpunkte:** `GET /health` · `GET /health/ready` · `GET/DELETE /me` ·
`POST/GET/PATCH/DELETE /alerts` · `POST /alerts/entwurf` ·
`GET /alerts/{id}/offers` · `GET /alerts/{id}/verlauf` · `GET /offers/{id}` ·
`GET /push/config` · `POST/DELETE /push/subscriptions`

**Zwei Prozesse:** API (`app.main:app`) und Worker (`app.jobs.worker`).

---

## ⚠️ Vier Dinge, die nur der Nutzer tun kann

Keins blockiert die Entwicklung, alle vier den echten Betrieb. **Für jedes
gibt es eine eigene Schritt-für-Schritt-Anleitung im Ordner `anleitungen/`**
(Word-Dateien, ohne Vorwissen lesbar).

| # | Was | Ohne das … | Anleitung |
|---|---|---|---|
| 1 | **Supabase-Projekt** | ✅ **erledigt** (29.11.2026): Projekt „Flight alarm“, Region eu-west-1, Data API **aus**, RLS automatisch an. DB + Auth laufen | `01-Supabase-einrichten.docx` |
| 2 | ~~Amadeus-Zugang~~ → **Ignav-Schlüssel** | ✅ **erledigt** (29.11.2026), steht in `backend/.env` | `02-Amadeus-Zugang.docx` ist veraltet |
| 3 | **Anthropic-Schlüssel** | schreibt der Baukasten statt Claude; Freitextfeld meldet „nicht verfügbar" | `03-Anthropic-Schluessel.docx` |
| 4 | **VAPID-Schlüsselpaar** | ✅ **erledigt** (29.11.2026), in `backend/.env` — **nie neu erzeugen** | `04-VAPID-Schluesselpaar.docx` |

Danach: `05-Deployment.docx` und `06-iPhone-Push-testen.docx`.

---

## Was umgesetzt ist

| M | Inhalt | Kernstücke |
|---|---|---|
| M0 | Projektgerüst | FastAPI, `/health`, `config.py`, `db.py`, Docker, Makefile |
| M1 | Datenbank | 6 Tabellen, erste Migration, 16 Tests auf DB-Zusicherungen |
| M2 | Auth-Kette | `core/security.py` (JWT HS256), `api/deps.py`, `GET /me` |
| M3 | Alarm-CRUD | `services/price_alerts.py`, Alarm-Limit mit `FOR UPDATE` |
| M4 | Web-Client | `auth.js`, `api.js`, `format.js`, `app.js` |
| M5 | Flugsuche (seit 29.11. Ignav statt Amadeus) | `services/flugsuche.py`, `services/ignav.py`, `schemas/flight_offer.py`, echte Fixture |
| M6 | Prüflauf | `services/pruflauf.py`, `jobs/worker.py` (APScheduler) |
| M7 | Statistik | `services/price_stats.py` — Median, Abweichung, „zu wenig Daten" |
| M8 | Push | `services/push.py`, PWA (`manifest.json`, `sw.js`, `push.js`) |
| M9 | Ergebnisanzeige | `services/ergebnisse.py`, `web/detail.js`, Deep-Link `#alarm=<id>` |
| M10 | Claude formuliert | `services/claude.py`, `notification_logs.title/body/text_quelle` |
| M11 | Claude versteht | `services/nlp.py`, `POST /alerts/entwurf`, Freitextfeld |
| M12a | Härtung | `core/ratelimit.py`, `core/logging.py`, `services/aufraeumen.py`, `DELETE /me`, `/health/ready` |

**Migrationen (3):** `ef9189a`-Schema · `22e16687014f` (M8: Web-Push) ·
`4b42be3a6b6e` (M10: Erklärtext im Protokoll).

Alle inhaltlichen Entscheidungen stehen in **`CLAUDE.md`** unter „Wichtige
Entscheidungen" — hier nicht wiederholt.

---

## Zuletzt geändert (Session 29.11.2026): Ignav statt Amadeus, Demo-Modus

**Anlass:** Amadeus hat seine Self-Service-APIs am **17.07.2026 abgeschaltet**
(neue Konten unmöglich, alle Keys deaktiviert). M5 lief gegen eine tote API,
die Fixture war nie echt. Anbieter verglichen (Ignav, SerpApi, Duffel) →
**Ignav**; Begründung in `CLAUDE.md` („Ignav statt Amadeus").

- **Neu `services/flugsuche.py`** — anbieterneutral: `Suchanfrage`,
  Protokoll `Flugsuche`, Fehler `FlugsucheError` & Co. (vorher `Amadeus*`).
- **Neu `services/ignav.py`** — reine Normalisierung + `IgnavClient`
  (`POST /api/fares/round-trip|one-way`, Kopf `X-Api-Key`, `market=DE` → EUR).
- **Busfilter:** Ignav liefert Flixbus-Verbindungen mit (42 von 169 in der
  ersten echten Antwort, die günstigste war ein Bus). `ist_bodenverkehr()`.
- **Entfernt:** `services/amadeus.py`, beide Amadeus-Testdateien, die
  nachgebaute Fixture. Skript `scripts/amadeus_suche.py` → `scripts/flugsuche.py`.
- **Echte Fixture** `tests/fixtures/ignav_round_trip_muc_bcn.json` (MUC⇄BCN,
  12.–19.02.2027, 169 Angebote). Neue Tests: `test_ignav_normalisierung.py`,
  `test_ignav_client.py`. M6-Abnahmetest auf echte Zahlen umgestellt.
- **Zeitbombe behoben:** `test_verlauf_fasst_je_tag_zusammen` benutzte das
  feste Datum 05.08.2026 und fiel seit November aus dem Verlaufsfenster.
- **Frontend-Demo-Modus** (`web/demo.js`, `index.html?demo`): alle
  Backend-Aufrufe mit Beispieldaten, kein Server nötig. Als privates
  claude.ai-Artefakt veröffentlicht. Dabei behoben: Gepäck `null` wurde als
  „ohne Gepäck" angezeigt; `?demo` ging beim Zurücksetzen des Ankers verloren.
- **README auf Englisch** mit Screenshots (`docs/screenshots/`).

**Ignav-Verbrauch bisher: 4 von 1.000 Gratis-Anfragen.**

### Erster echter Ende-zu-Ende-Lauf (29.11.2026, auf dem Laptop des Nutzers)

Anmeldung im Browser → Alarm MUC→FCO (8.–19.12.2026, direkt, ≤ 400 €) →
Worker fragt Ignav (HTTP 200) → bester Preis 316 € → 7 Angebote in Supabase →
**Web-Push über FCM an Chrome zugestellt, Nutzer hat die Nachricht gesehen.**

Dafür nötig und erledigt:
- **Supabase-DB** per Session-Pooler (`aws-0-eu-west-1.pooler.supabase.com:5432`,
  Treiber `postgresql+asyncpg://`). Das DB-Passwort enthält ein `@` und
  steht deshalb URL-kodiert (`%40`) in der `.env`. `alembic upgrade head` lief
  gegen Supabase, alle 6 Tabellen + RLS an.
- **ES256-Token:** Neue Supabase-Projekte signieren mit ECC (P-256). Das
  Backend holt den öffentlichen Schlüssel aus `…/auth/v1/.well-known/jwks.json`
  (`core/security.py`); `SUPABASE_JWT_SECRET` bleibt leer.
- **`web/config.js`** enthält Supabase-URL und *Publishable Key* (öffentlich).
- **Worker-Absturz unter Windows behoben:** `add_signal_handler` gibt es dort
  nicht (`NotImplementedError`).

So startet man lokal (aus `backend/`, uv liegt unter
`%APPDATA%\Python\Python315\Scripts\uv.exe`):
`uv run uvicorn app.main:app --port 8000` · `uv run python -m app.jobs.worker` ·
aus dem Projektordner `py -m http.server 3000 -d web` → http://localhost:3000.
Push nur im normalen Chrome/Edge testen, nicht im eingebauten Browser-Fenster.

## Session 08.08.2026: M10, M11, M12a

**M10 — Claude formuliert die Benachrichtigungen** (`836091f`)
Neu `services/claude.py` (Protokoll `Texter`, Structured Output,
`pruefe_text()`), Migration `4b42be3a6b6e`. Der Baukasten aus M8 bleibt der
Rückfall. `web/detail.js` baut den Bewertungssatz nicht mehr selbst.

**M11 — Freitext füllt das Formular vor** (`29a5254`)
Neu `services/nlp.py`, `schemas/nlp.py`, `api/routes/nlp.py`,
Freitextfeld im Dialog. `POST /alerts/entwurf` **legt nichts an**.

**M12a — Härtung** (`e836bcd`)
Neu `core/ratelimit.py`, `core/logging.py`, `services/aufraeumen.py`,
`DELETE /me`, `GET /health/ready`, Löschen-Knopf im Frontend.

**Nachträglich korrigiert:** `backend/Dockerfile` nannte den Worker-Befehl
falsch (`app.jobs.scheduler` statt `app.jobs.worker`) und kopierte `alembic/`
nicht ins Bild — beides hätte beim ersten Deployment sofort geknallt.

---

## Verifizierter Zustand (real nachgeprüft, nicht behauptet)

- **Tests (29.11.2026, Windows, Python 3.12):** mit DB **`387 passed`**;
  ohne DB überspringen sich die 147 Integrationstests. `ruff`, `mypy app`
  (strict, 45 Dateien), `alembic upgrade head` + `alembic check` ohne Drift.
  **Das sind die Soll-Zahlen.**
- **Echte Suche:** `python -m scripts.flugsuche MUC BCN 2027-03-12
  --rueckflug 2027-03-19` → 148 € direkt mit Vueling, kein Bus in der Liste.
- **Browsertests im echten Chromium** gegen das echte Backend, jeweils mit
  echter Datenbank und echt signiertem JWT; ersetzt war nur Supabase:
  M4 (11 Schritte) · M8 (12) · M9 (12) · M10 (9) · M11 (11) · M12a (12).
  Keine JavaScript-Fehler.
- **Kein Test geht ins Netz.** Alles Externe steckt hinter einem Protokoll
  (`Flugsuche`, `PushVersand`, `Texter`, `Auswerter`); der Fall „falscher
  API-Schlüssel" wird mit `httpx.MockTransport` und echter 401 nachgestellt.

### Diese Session gefunden und behoben

| Fund | Wirkung |
|---|---|
| CORS ließ nur `localhost:3000` zu, nicht `127.0.0.1:3000` | App meldete „Keine Verbindung", während im Log ein 200 stand |
| `Retry-After` fehlte in `expose_headers` | Browser darf den Kopf bei fremder Herkunft nicht lesen — „in 42 s erneut" wäre unsichtbar |
| Detailansicht recycelte auch den *Baukasten*-Push-Text | „189,50 € — … Direktflug · LH" doppelt neben Preis und Flugdaten |
| `Dockerfile`: falscher Worker-Befehl, kein `alembic/` | Deployment wäre am ersten Tag gescheitert |

---

## Offene Punkte

**Keine bekannten Bugs.** Was fehlt, fehlt bewusst:

- **Push ist nie auf echter iPhone-Hardware gelaufen.** Braucht HTTPS →
  kommt mit dem Deployment. Siehe `06-iPhone-Push-testen.docx`.
- **Claude hat nie wirklich geantwortet.** Alle Tests laufen gegen Attrappen;
  ein `ANTHROPIC_API_KEY` liegt nicht vor. Geprüft ist die Verdrahtung und
  jeder Fehlerpfad, **offen ist die Qualität** — siehe unten.
- **`booking_url` ist immer leer.** Ignav hat dafür einen eigenen Endpunkt
  (`/api/fares/booking-links` mit `ignav_id`), der eine zusätzliche Anfrage
  kostet. Ignavs FAQ verlangt, angezeigte Preise mit einem Buchungslink zu
  versehen — **vor dem Deployment nachrüsten**, dann nur für gemeldete Treffer.
- **Ignav-Nutzungsbedingungen nicht gelesen** (Seite lädt nur per JS). Vor
  dem Deployment prüfen, ob Speichern/Überwachen erlaubt ist (FAQ nennt
  „price trackers and fare alerts" als Anwendungsfall).
- **`include_checked_bag` am Alarm wird nicht an Ignav weitergegeben**
  (Parameter `checked_bags` existiert). Preise sind also ohne Gepäck.
- **Alarme lassen sich nicht bearbeiten** (nur anlegen, pausieren, löschen).
  Das Backend kann PATCH auf allen Feldern; es fehlt nur die Oberfläche.
- **Nur ein Suchdatum pro Alarm** — der Datums-Fächer fehlt. Vorbereitet:
  `alarm_zu_suchanfragen()` gibt schon eine Liste zurück.
- **Rate Limiting zählt je Prozess** (siehe `core/ratelimit.py`), **Sentry ist
  nicht angebunden** (ohne DSN toter Code), **keine Offline-Fähigkeit**,
  **`GET /alerts` ohne Paginierung**, **die 90 Tage der Statistik sind fest**.

### Stolperfallen auf dem Windows-Laptop des Nutzers

- **Python 3.15 ist Systemstandard, aber `uv sync` scheitert damit**
  (httptools/watchfiles ohne fertige Wheels). Immer Python 3.12:
  `uv venv --python 3.12` vor `uv sync`. `uv` liegt unter
  `%APPDATA%\Python\Python315\Scripts\uv.exe` (nicht im PATH).
- **Kein Docker, kein Postgres installiert.** Für die DB-Tests reicht ein
  Wegwerf-Postgres aus dem PyPI-Paket `pgserver` in einer eigenen venv:
  `initdb -U flugalarm --auth=trust`, `pg_ctl … -o "-p 54329 -h 127.0.0.1"`,
  `createdb flugalarm`, dann
  `DATABASE_URL=postgresql+asyncpg://flugalarm@127.0.0.1:54329/flugalarm`.
  (`pg_ctl -w start` kehrt unter Git-Bash nicht zurück — im Hintergrund starten.)
- **Ohne erreichbare DB dauert `pytest` ~11 Minuten**, weil jeder
  Integrationstest auf eine Zeitüberschreitung wartet. Mit DB ~1 Minute.

### Stolperfallen der Cloud-Sandbox (frühere Sessions)

- **Kein Docker-Daemon**, aber Postgres per apt vorhanden:
  `/usr/lib/postgresql/16/bin`, mit `initdb`/`pg_ctl` als User `postgres`
  starten. Datenverzeichnis muss für `postgres` erreichbar sein
  (`/var/lib/postgresql/<name>` geht, `/tmp/claude-*` nicht).
  **Überlebt keinen Container-Neustart** — lauter `s` bei `pytest` heißt: nur
  die DB ist weg, nichts ist kaputt.
- **Committete Daten in der Test-Datenbank.** `finde_faellige_alarme()` sucht
  über **alle** Nutzer. Bleibt aus einem Browsertest ein aktiver Alarm liegen,
  schlagen ~7 Tests in `test_pruflauf.py` fehl, **ohne dass am Code etwas
  kaputt ist**. Aufräumen: `TRUNCATE users CASCADE;`.
- **Rate-Limit-Zähler leben im Prozess.** `tests/conftest.py` leert sie
  `autouse` vor jedem Test — sonst erwischt es irgendwann jemanden.
- **SQLAlchemy async:** Nach `session.rollback()` sind alle Objekte
  „abgelaufen"; der nächste Attributzugriff ergibt `MissingGreenlet`. Deshalb
  merkt sich `pruefe_faellige_alarme()` nur IDs.
- **Identity Map:** Ein `RETURNING` gibt bei bereits geladenen Zeilen das
  **alte** Objekt zurück → `execution_options={"populate_existing": True}`.
- **Browsertests liegen nicht im Repo** (Playwright ist keine
  Projekt-Abhängigkeit). Chromium unter `/opt/pw-browsers`, `playwright` per
  `uv pip install` in eine eigene Umgebung. Zwei Fallen: Chromium behandelt
  `new_context()` wie Inkognito (dort fehlt die Push-API,
  crbug.com/401439) → `launch_persistent_context`; und ein Testalarm braucht
  `check_interval_minutes >= 15` (DB-CHECK).

---

## Exakter Arbeitspunkt

**Alles committet (lokal auf `main`), nichts halbfertig, nichts gepusht.**

**Die App läuft lokal komplett echt** (Anmeldung, Supabase-DB, Ignav,
Web-Push). Ziel des Nutzers: erst wenn sie auch im Netz läuft, kommt sie aufs
GitHub-Portfolio. Offen: Buchungslink, optional Claude-Schlüssel, Deployment.

---

## Nächste Schritte

### Sobald die Zugänge da sind (in dieser Reihenfolge)

1. **Buchungslink** über `/api/fares/booking-links` für gemeldete Treffer
   (Ignav verlangt einen Link neben angezeigten Preisen).
2. *(optional)* **Anthropic-Schlüssel** für Claude-Texte und Freitextfeld.
   **Jeder Prüflauf kostet eine Ignav-Anfrage** — beim Testen bedenken.
3. **Claude-Qualität messen** — zwei Dinge, beide bisher ungeprüft:
   - *Texte (M10):* `SELECT title, body, text_quelle FROM notification_logs
     ORDER BY sent_at DESC LIMIT 5;` Steht dort dauerhaft `baukasten`, greift
     der Fallback still — der Grund steht im Worker-Log.
   - *Verstehen (M11):* Das Golden-Set aus Projektplan 9.4 fehlt noch — rund
     20 deutsche Beispielsätze gegen den **echten** Aufruf, als Skript, das
     man vor Prompt-Änderungen von Hand laufen lässt (kostet Geld, gehört
     nicht in die normale Testreihe). Wichtigste Frage: Trifft „im Oktober"
     das richtige Jahr?
4. **Deployment** → `anleitungen/05-Deployment.docx`. Kurzfassung: zwei
   Dienste aus demselben Bild (`uvicorn app.main:app` und
   `python -m app.jobs.worker`), **genau eine Worker-Instanz**,
   Readiness-Probe auf **`/health/ready`**, `LOG_FORMAT=json`, beim
   Supabase-Pooler auf Port 6543 zusätzlich
   `DATABASE_DISABLE_STATEMENT_CACHE=true`.
5. **Push auf dem iPhone** → `anleitungen/06-iPhone-Push-testen.docx`. Der
   eine Test, der seit M8 aussteht.

### Danach, falls Lust auf mehr

Alarme bearbeiten (Oberfläche fehlt, Backend kann es) · Datums-Fächer über
den Reisezeitraum · Sentry anbinden · Paginierung.
