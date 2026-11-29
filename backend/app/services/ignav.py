"""Anbindung an die Ignav Flight API (ersetzt seit Nov. 2026 Amadeus).

Zwei klar getrennte Hälften, wie zuvor bei Amadeus:

1. **Die Normalisierung** (`normalisiere_antwort` und Helfer) — nimmt die
   fertige JSON-Antwort und macht `Flugangebot`-Objekte daraus. Reine
   Funktionen ohne Netz, ohne Zustand, ohne Datenbank. Genau deshalb lassen
   sie sich gegen eine gespeicherte echte Antwort testen (`tests/fixtures/`).
2. **Der Client** (`IgnavClient`) — redet über HTTP, braucht Netz und den
   Schlüssel. Das ist der Teil, der in Tests ersetzt wird.

Eigenheiten der API, die man kennen muss:

* **Ignav liefert auch Busverbindungen.** In der ersten echten Antwort
  (München–Barcelona) war das günstigste „Angebot" eine 23-Stunden-Fahrt mit
  Flixbus. Für einen *Flug*preis-Alarm wäre das ein Fehlalarm, deshalb fliegt
  jede Verbindung mit einem Bus- oder Zugabschnitt raus.
* **`max_price` nimmt nur ganze Währungseinheiten.** Wir runden ab — lieber
  ein paar Angebote zu wenig als das Nutzerlimit überschreiten.
* **Die Währung hängt am `market`** (Land), nicht an einem Währungsfeld.
  `market=DE` liefert Euro. Angebote in einer anderen Währung als der
  angefragten werden verworfen, sonst verglichen wir Euro mit Dollar.
* **Ein Schlüssel statt OAuth.** Er geht bei jeder Anfrage im Kopf
  `X-Api-Key` mit; kein Token-Abruf, kein Zwischenspeichern.
"""

import logging
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import httpx

from app.config import Settings
from app.schemas.flight_offer import Flugangebot, Flugsegment, Teilstrecke
from app.services.flugsuche import (
    Buchungslink,
    FlugsucheAuthError,
    FlugsucheConfigError,
    FlugsucheError,
    FlugsucheRateLimited,
    FlugsucheUnavailable,
    Suchanfrage,
    Termin,
    filtere_nach_umstiegen,
)

logger = logging.getLogger(__name__)

# shortcut: erkennt Bodenverkehr am Feld `aircraft` ("Bus" in der echten
# Antwort). Liefert Ignav einmal andere Bezeichnungen, hier ergänzen.
_BODENVERKEHR = {"bus", "train", "zug"}


# ---------------------------------------------------------------------------
# Normalisierung — reine Funktionen, kein Netz
# ---------------------------------------------------------------------------


def preis_zu_cent(betrag: float | int | str) -> int:
    """`128.0` → `12800`.

    Ignav schickt den Preis als JSON-Zahl, also als `float`. Über `str` und
    `Decimal`, nicht über `betrag * 100`: `1.15 * 100` ergibt in Fließkomma-
    Arithmetik 114.99999999999999 und nach `int()` einen Cent zu wenig.
    """
    try:
        return int((Decimal(str(betrag)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (ArithmeticError, ValueError, TypeError) as exc:
        raise FlugsucheError(f"Unlesbarer Preis von Ignav: {betrag!r}") from exc


def _zeit(wert: str) -> datetime:
    """`"2027-02-12T21:05:00"` → naives `datetime` (lokale Flughafenzeit).

    Ignav liefert zusätzlich UTC und die Zeitzone. Wir reichen wie bisher die
    Ortszeit weiter, weil `Flugangebot` und alles danach darauf aufbauen.
    """
    try:
        return datetime.fromisoformat(wert)
    except (ValueError, TypeError) as exc:
        raise FlugsucheError(f"Unlesbare Zeitangabe von Ignav: {wert!r}") from exc


def ist_bodenverkehr(rohangebot: dict[str, Any]) -> bool:
    """Enthält die Verbindung irgendwo einen Bus- oder Zugabschnitt?"""
    for richtung in ("outbound", "inbound"):
        strecke = rohangebot.get(richtung) or {}
        for segment in strecke.get("segments") or []:
            if str(segment.get("aircraft") or "").strip().lower() in _BODENVERKEHR:
                return True
    return False


def _segment(roh: dict[str, Any]) -> Flugsegment:
    airline = roh["marketing_carrier_code"]
    if not airline:
        raise FlugsucheError("Segment ohne Fluggesellschaft.")
    return Flugsegment(
        von=roh["departure_airport"],
        nach=roh["arrival_airport"],
        abflug_lokal=_zeit(roh["departure_time_local"]),
        ankunft_lokal=_zeit(roh["arrival_time_local"]),
        fluggesellschaft=airline,
        flugnummer=str(roh["flight_number"] or ""),
        dauer_minuten=int(roh["duration_minutes"]),
    )


def _teilstrecke(roh: dict[str, Any]) -> Teilstrecke:
    segmente = [_segment(s) for s in roh["segments"]]
    if not segmente:
        raise FlugsucheError("Teilstrecke ohne Segmente.")
    dauer = roh.get("duration_minutes")
    return Teilstrecke(
        segmente=segmente,
        # Fehlt die Gesamtdauer, summieren wir die Segmente. Das unterschlägt
        # die Umsteigezeit, ist aber besser als gar kein Wert.
        dauer_minuten=int(dauer) if dauer else sum(s.dauer_minuten for s in segmente),
    )


def _gepaeckstuecke(rohangebot: dict[str, Any]) -> int | None:
    """Inklusive aufgegebene Gepäckstücke — `None` heißt **unbekannt**.

    In der echten Antwort fehlt `bags` bei fast allen Angeboten. Dann sagen
    wir ehrlich „unbekannt" statt „kein Gepäck".
    """
    bags = rohangebot.get("bags")
    if not isinstance(bags, dict):
        return None
    menge = bags.get("checked")
    return menge if isinstance(menge, int) else None


def normalisiere_angebot(rohangebot: dict[str, Any]) -> Flugangebot:
    """Ein einzelnes Ignav-Angebot in unsere Struktur übersetzen."""
    try:
        hinflug = _teilstrecke(rohangebot["outbound"])
        rueck = rohangebot.get("inbound")
        preis = rohangebot["price"]
        return Flugangebot(
            anbieter_id=str(rohangebot["ignav_id"]),
            preis_cents=preis_zu_cent(preis["amount"]),
            waehrung=preis["currency"],
            validierende_airline=hinflug.segmente[0].fluggesellschaft,
            hinflug=hinflug,
            rueckflug=_teilstrecke(rueck) if rueck else None,
            inkludierte_gepaeckstuecke=_gepaeckstuecke(rohangebot),
            rohdaten=rohangebot,
        )
    except FlugsucheError:
        raise
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        # Ein einzelnes unbrauchbares Angebot soll nicht den ganzen Prüflauf
        # kippen — `normalisiere_antwort` fängt das und überspringt es.
        raise FlugsucheError(f"Angebot in unerwartetem Format: {exc!r}") from exc


def normalisiere_antwort(antwort: dict[str, Any]) -> list[Flugangebot]:
    """Die komplette Antwort übersetzen.

    Busverbindungen werden still aussortiert (das ist normal, kein Fehler);
    kaputte Einzelangebote werden übersprungen und protokolliert — 19
    brauchbare Angebote sind besser als keins.
    """
    angebote: list[Flugangebot] = []
    busse = 0

    for rohangebot in antwort.get("itineraries") or []:
        if ist_bodenverkehr(rohangebot):
            busse += 1
            continue
        try:
            angebote.append(normalisiere_angebot(rohangebot))
        except FlugsucheError as exc:
            logger.warning("Angebot übersprungen: %s", exc)

    if busse:
        logger.info("%d Verbindungen mit Bus/Zug aussortiert.", busse)
    return angebote


def normalisiere_termine(antwort: dict[str, Any], waehrung: str) -> list[Termin]:
    """`/api/fares/cheapest-dates` → Termine mit geschätztem Preis.

    Tage ohne Preis (`no_price`) und Preise in fremder Währung fallen weg;
    kaputte Einträge werden übersprungen statt den Lauf zu kippen.
    """
    termine: list[Termin] = []
    for eintrag in antwort.get("dates") or []:
        preis = eintrag.get("price") or {}
        if eintrag.get("status") != "priced" or preis.get("currency") != waehrung:
            continue
        try:
            rueck = eintrag.get("return_date")
            termine.append(
                Termin(
                    abflug=date.fromisoformat(eintrag["departure_date"]),
                    rueckflug=date.fromisoformat(rueck) if rueck else None,
                    preis_cents=preis_zu_cent(preis["amount"]),
                )
            )
        except (KeyError, ValueError, TypeError, FlugsucheError) as exc:
            logger.warning("Termin übersprungen: %r", exc)
    return termine


def waehle_buchungslink(antwort: dict[str, Any]) -> Buchungslink | None:
    """Aus `/api/fares/booking-links` den einen Link auswählen, den wir zeigen.

    Ignav liefert „Buchungsoptionen" (je eine für Hin und Rück, oder eine für
    beides) mit je mehreren Links. Wir nehmen die Option, die die meisten
    Richtungen in **einem** Kauf abdeckt — zwei getrennte Buchungen wären für
    den Nutzer eine Falle. Darin bevorzugt: direkt bei der Airline, dann ein
    Link auf genau diesen Flug statt auf eine Trefferliste.
    """
    optionen = antwort.get("booking_options") or []
    beste: tuple[int, int, int] | None = None
    gewaehlt: Buchungslink | None = None

    for option in optionen:
        richtungen = len(option.get("legs") or option.get("leg_indexes") or [])
        for link in option.get("links") or []:
            url = link.get("url")
            if not isinstance(url, str) or not url.startswith("https://"):
                continue  # nur echte, verschlüsselte Webadressen an den Nutzer
            rang = (
                richtungen,
                int(link.get("provider_type") == "airline"),
                int(link.get("specificity") == "exact_flight"),
            )
            if beste is None or rang > beste:
                beste = rang
                gewaehlt = Buchungslink(
                    url=url, anbieter=str(link.get("provider_name") or "Anbieter")
                )

    return gewaehlt


# ---------------------------------------------------------------------------
# Der HTTP-Client
# ---------------------------------------------------------------------------


class IgnavClient:
    """Spricht mit Ignav. Ein Schlüssel im Kopf, sonst nichts."""

    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        # Injizierbar, damit Tests einen `MockTransport` unterschieben können
        # und nie echtes Netz brauchen.
        self._http = http or httpx.AsyncClient(timeout=settings.ignav_timeout_seconds)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "IgnavClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def _koerper(self, anfrage: Suchanfrage) -> dict[str, str | int]:
        koerper: dict[str, str | int] = {
            "origin": anfrage.origin,
            "destination": anfrage.destination,
            "departure_date": anfrage.departure_date.isoformat(),
            "adults": anfrage.adults,
            "max_stops": anfrage.max_stops,
            "market": self._settings.ignav_market,
        }
        if anfrage.return_date is not None:
            koerper["return_date"] = anfrage.return_date.isoformat()
        if anfrage.max_price_cents is not None:
            # Nur ganze Währungseinheiten. Abrunden (`//`), damit wir das
            # Limit des Nutzers nie überschreiten: Aus 249,99 € wird 249 €.
            koerper["max_price"] = anfrage.max_price_cents // 100
        return koerper

    async def _post(self, pfad: str, koerper: dict[str, Any]) -> dict[str, Any]:
        """Eine Anfrage an Ignav, mit Schlüssel und übersetzten Fehlern."""
        if not self._settings.ignav_api_key:
            raise FlugsucheConfigError(
                "IGNAV_API_KEY fehlt. Konto auf ignav.com anlegen und den Schlüssel "
                "in backend/.env eintragen."
            )

        try:
            antwort = await self._http.post(
                f"{self._settings.ignav_base_url}{pfad}",
                json=koerper,
                headers={"X-Api-Key": self._settings.ignav_api_key},
            )
        except httpx.HTTPError as exc:
            raise FlugsucheUnavailable(f"Ignav nicht erreichbar: {exc!r}") from exc

        status = antwort.status_code
        if status in (401, 403):
            raise FlugsucheAuthError("Ignav hat den Schlüssel abgelehnt.")
        if status == 402:
            # Kein „später nochmal": Ohne Zahlungsmethode bleibt es dabei.
            raise FlugsucheError(
                "Ignav-Gratiskontingent aufgebraucht — Zahlungsmethode im Dashboard hinterlegen."
            )
        if status == 429:
            raise FlugsucheRateLimited("Zu viele Anfragen an Ignav.")
        if status == 424 or status >= 500:
            # 424: Ignavs eigene Datenquelle hat versagt — vorübergehend.
            raise FlugsucheUnavailable(f"Ignav-Störung: HTTP {status} — {_fehlertext(antwort)}")
        if status != 200:
            raise FlugsucheError(
                f"Ignav-Anfrage fehlgeschlagen: HTTP {status} — {_fehlertext(antwort)}"
            )

        ergebnis: dict[str, Any] = antwort.json()
        return ergebnis

    async def suche_roh(self, anfrage: Suchanfrage) -> dict[str, Any]:
        """Die unveränderte Ignav-Antwort holen.

        Getrennt von `suche()`: Das Skript `scripts.flugsuche --roh` braucht
        genau das zum Erzeugen einer Fixture.
        """
        art = "round-trip" if anfrage.return_date is not None else "one-way"
        return await self._post(f"/api/fares/{art}", self._koerper(anfrage))

    async def guenstigste_termine(
        self, anfrage: Suchanfrage, abflug_bis: date, aufenthalt_tage: int | None
    ) -> list[Termin]:
        """Günstigster geschätzter Preis je Abflugtag von `anfrage.departure_date`
        bis `abflug_bis` (höchstens 31 Tage), bei fester Aufenthaltsdauer.

        Kostet **eine** Anfrage, egal wie viele Tage im Fenster liegen.
        """
        koerper: dict[str, Any] = {
            "origin": anfrage.origin,
            "destination": anfrage.destination,
            "departure_date_range": {
                "start": anfrage.departure_date.isoformat(),
                "end": abflug_bis.isoformat(),
            },
            "adults": anfrage.adults,
            "market": self._settings.ignav_market,
        }
        if aufenthalt_tage is not None:
            koerper["stay_days"] = aufenthalt_tage
        # Ignav kennt hier nur 0–2 Umstiege; „3" heißt bei uns „egal".
        if anfrage.max_stops <= 2:
            koerper["max_stops"] = anfrage.max_stops
        return normalisiere_termine(
            await self._post("/api/fares/cheapest-dates", koerper), anfrage.waehrung
        )

    async def buchungslink(self, anbieter_id: str) -> Buchungslink | None:
        """Den Buchungslink zu einem Angebot aus einer früheren Suche holen.

        Kostet eine Anfrage. `None`, wenn Ignav keinen brauchbaren Link kennt.
        """
        return waehle_buchungslink(
            await self._post("/api/fares/booking-links", {"ignav_id": anbieter_id})
        )

    async def suche(self, anfrage: Suchanfrage) -> list[Flugangebot]:
        """Suchen, übersetzen, filtern, die günstigsten `max_ergebnisse` zurückgeben.

        Wirft ausschließlich `FlugsucheError`-Unterklassen.
        """
        angebote = filtere_nach_umstiegen(
            normalisiere_antwort(await self.suche_roh(anfrage)), anfrage.max_stops
        )
        passend = [a for a in angebote if a.waehrung == anfrage.waehrung]
        if len(passend) < len(angebote):
            logger.warning(
                "%d Angebote in fremder Währung verworfen (erwartet %s, market=%s).",
                len(angebote) - len(passend),
                anfrage.waehrung,
                self._settings.ignav_market,
            )
        # Eine Antwort hat schnell über 100 Angebote; gespeichert und gemeldet
        # werden nur die günstigsten.
        passend.sort(key=lambda a: a.preis_cents)
        return passend[: anfrage.max_ergebnisse]


def _fehlertext(antwort: httpx.Response) -> str:
    """Ignav verpackt den Grund in `{"error": {"message": …}}`."""
    try:
        fehler = antwort.json().get("error") or {}
        return str(fehler.get("message") or antwort.text[:200])
    except (ValueError, AttributeError):
        return antwort.text[:200]
