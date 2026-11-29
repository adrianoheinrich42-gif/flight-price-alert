"""Was der Rest der Anwendung von einer Flugsuche kennt — anbieterneutral.

Hier stehen nur die Begriffe, die Prüflauf, Worker und Tests benutzen:
`Suchanfrage`, das Protokoll `Flugsuche` und die Fehlertypen. Der konkrete
Anbieter (heute Ignav, `services/ignav.py`) steckt dahinter. Ein
Anbieterwechsel berührt deshalb nur dessen Datei — so geschehen, als Amadeus
im Juli 2026 seine Self-Service-API abgeschaltet hat.
"""

from dataclasses import dataclass
from datetime import date
from typing import Protocol, runtime_checkable

from app.schemas.flight_offer import Flugangebot


class FlugsucheError(Exception):
    """Oberklasse aller Suchfehler — der Aufrufer fängt nur diese."""


class FlugsucheConfigError(FlugsucheError):
    """Zugangsdaten fehlen. Unser Fehler, nicht der des Anbieters."""


class FlugsucheAuthError(FlugsucheError):
    """Zugangsdaten wurden abgelehnt (HTTP 401/403)."""


class FlugsucheRateLimited(FlugsucheError):
    """Zu viele Anfragen (HTTP 429).

    Eigener Typ, weil der Prüflauf darauf anders reagieren muss als auf einen
    echten Fehler: nicht aufgeben, sondern später erneut versuchen.
    """


class FlugsucheUnavailable(FlugsucheError):
    """Netzwerkproblem oder Störung beim Anbieter — vorübergehend, erneut versuchbar."""


@dataclass(frozen=True)
class Suchanfrage:
    """Was gesucht werden soll — in *unseren* Begriffen, nicht in denen des Anbieters.

    `max_price_cents` ist wie überall im Projekt in Cent.
    """

    origin: str
    destination: str
    departure_date: date
    return_date: date | None = None
    adults: int = 1
    max_stops: int = 1
    waehrung: str = "EUR"
    max_price_cents: int | None = None
    max_ergebnisse: int = 20


class Flugsuche(Protocol):
    """Was der Rest der Anwendung von einer Flugsuche erwartet.

    Dank dieses Protokolls setzt der Test einen Doppelgänger ein, ohne den
    Anbieter zu kennen — und ohne dass ein Test je ins Netz geht.
    """

    async def suche(self, anfrage: Suchanfrage) -> list[Flugangebot]: ...


@dataclass(frozen=True)
class Termin:
    """Ein möglicher Reisetermin mit dem *geschätzten* Gesamtpreis in Cent.

    Geschätzt, weil Kalender-Abfragen schnelle Näherungen liefern. Gebucht
    wird nie danach — der beste Termin wird anschließend normal gesucht.
    """

    abflug: date
    rueckflug: date | None
    preis_cents: int


@runtime_checkable
class Terminsuche(Protocol):
    """Findet die günstigsten Abflugtage in einem Zeitraum (ein „Datums-Fächer").

    Eine Abfrage deckt bis zu 31 Abflugtage bei **fester** Aufenthaltsdauer
    ab. Eigenes Protokoll statt Teil von `Flugsuche`: Nicht jeder Anbieter
    kann das, und ohne fällt der Prüflauf auf den einen festen Termin zurück.
    """

    async def guenstigste_termine(
        self, anfrage: Suchanfrage, abflug_bis: date, aufenthalt_tage: int | None
    ) -> list[Termin]: ...


@dataclass(frozen=True)
class Buchungslink:
    """Wohin der Nutzer zum Buchen geht — und bei wem er dann landet."""

    url: str
    anbieter: str


class Buchungsquelle(Protocol):
    """Holt den Buchungslink zu einem gefundenen Angebot.

    Eigenes Protokoll, weil der Link **auf Klick** in der API geholt wird,
    nicht im Prüflauf: Jeder Abruf kostet eine Anfrage, und die soll nur
    entstehen, wenn jemand wirklich buchen will.
    """

    async def buchungslink(self, anbieter_id: str) -> Buchungslink | None: ...


def filtere_nach_umstiegen(angebote: list[Flugangebot], max_stops: int) -> list[Flugangebot]:
    """Angebote mit mehr Umstiegen als erlaubt aussortieren.

    Ignav filtert schon selbst (`max_stops`), wir prüfen trotzdem nach: Das
    Nutzerlimit ist eine Zusage, und die soll nicht an einem fremden Server
    hängen.
    """
    return [a for a in angebote if a.maximale_umstiege <= max_stops]
