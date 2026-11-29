"""Tests des Ignav-Clients — **ohne echtes Netz**.

`httpx.MockTransport` fängt jede Anfrage ab und antwortet aus dem Test heraus.
So lässt sich prüfen, was der Client *tatsächlich* verschickt (Pfad, Kopf,
Körper) und wie er auf Fehler reagiert — ohne Schlüssel und ohne das
Kontingent zu verbrauchen.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.services.flugsuche import (
    FlugsucheAuthError,
    FlugsucheConfigError,
    FlugsucheError,
    FlugsucheRateLimited,
    FlugsucheUnavailable,
    Suchanfrage,
)
from app.services.ignav import IgnavClient

FIXTURE: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "ignav_round_trip_muc_bcn.json").read_text(
        encoding="utf-8"
    )
)

ANFRAGE = Suchanfrage(
    origin="MUC",
    destination="BCN",
    departure_date=date(2027, 2, 12),
    return_date=date(2027, 2, 19),
)


class Aufzeichnung:
    """Merkt sich alle Anfragen und beantwortet sie nach Vorgabe."""

    def __init__(self, status: int = 200, body: dict[str, Any] | None = None) -> None:
        self.anfragen: list[httpx.Request] = []
        self._status = status
        self._body = body if body is not None else FIXTURE

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.anfragen.append(request)
        return httpx.Response(self._status, json=self._body)

    @property
    def koerper(self) -> dict[str, Any]:
        daten: dict[str, Any] = json.loads(self.anfragen[-1].content)
        return daten


def make_client(aufzeichnung: Aufzeichnung, **overrides: object) -> IgnavClient:
    werte: dict[str, object] = {"ignav_api_key": "test-key", "ignav_base_url": "https://x.test"}
    werte.update(overrides)
    http = httpx.AsyncClient(transport=httpx.MockTransport(aufzeichnung))
    return IgnavClient(Settings(_env_file=None, **werte), http=http)  # type: ignore[arg-type,call-arg]


async def test_fehlender_schluessel_meldet_konfigurationsfehler():
    aufzeichnung = Aufzeichnung()
    async with make_client(aufzeichnung, ignav_api_key="") as client:
        with pytest.raises(FlugsucheConfigError, match="IGNAV_API_KEY"):
            await client.suche(ANFRAGE)
    assert aufzeichnung.anfragen == []  # gar nicht erst gefragt


async def test_schluessel_geht_im_kopf_mit():
    aufzeichnung = Aufzeichnung()
    async with make_client(aufzeichnung) as client:
        await client.suche(ANFRAGE)
    assert aufzeichnung.anfragen[0].headers["X-Api-Key"] == "test-key"


async def test_hin_und_rueckflug_fragt_round_trip():
    aufzeichnung = Aufzeichnung()
    async with make_client(aufzeichnung) as client:
        await client.suche(ANFRAGE)

    assert str(aufzeichnung.anfragen[0].url) == "https://x.test/api/fares/round-trip"
    assert aufzeichnung.koerper == {
        "origin": "MUC",
        "destination": "BCN",
        "departure_date": "2027-02-12",
        "return_date": "2027-02-19",
        "adults": 1,
        "max_stops": 1,
        "market": "DE",
    }


async def test_einwegflug_fragt_one_way_ohne_rueckflugdatum():
    aufzeichnung = Aufzeichnung(body={"itineraries": []})
    anfrage = Suchanfrage(origin="MUC", destination="BCN", departure_date=date(2027, 2, 12))
    async with make_client(aufzeichnung) as client:
        await client.suche(anfrage)

    assert aufzeichnung.anfragen[0].url.path == "/api/fares/one-way"
    assert "return_date" not in aufzeichnung.koerper


async def test_hoechstpreis_wird_auf_ganze_euro_abgerundet():
    aufzeichnung = Aufzeichnung(body={"itineraries": []})
    anfrage = Suchanfrage(
        origin="MUC", destination="BCN", departure_date=date(2027, 2, 12), max_price_cents=24999
    )
    async with make_client(aufzeichnung) as client:
        await client.suche(anfrage)

    assert aufzeichnung.koerper["max_price"] == 249


async def test_ergebnis_ohne_bus_nach_preis_und_gekuerzt():
    async with make_client(Aufzeichnung()) as client:
        angebote = await client.suche(ANFRAGE)

    preise = [a.preis_cents for a in angebote]
    assert len(angebote) == ANFRAGE.max_ergebnisse
    assert preise == sorted(preise)
    assert preise[0] == 12800  # der günstigste *Flug*, nicht der Bus für 110 €


async def test_fremde_waehrung_wird_verworfen():
    async with make_client(Aufzeichnung()) as client:
        angebote = await client.suche(
            Suchanfrage(
                origin="MUC",
                destination="BCN",
                departure_date=date(2027, 2, 12),
                return_date=date(2027, 2, 19),
                waehrung="USD",
            )
        )
    assert angebote == []


@pytest.mark.parametrize(
    ("status", "fehler"),
    [
        (401, FlugsucheAuthError),
        (403, FlugsucheAuthError),
        (402, FlugsucheError),
        (429, FlugsucheRateLimited),
        (424, FlugsucheUnavailable),
        (503, FlugsucheUnavailable),
        (400, FlugsucheError),
    ],
)
async def test_fehlerantworten_werden_in_eigene_typen_uebersetzt(
    status: int, fehler: type[FlugsucheError]
):
    body = {"error": {"type": "x", "code": "y", "message": "Grund vom Server"}}
    async with make_client(Aufzeichnung(status=status, body=body)) as client:
        with pytest.raises(fehler):
            await client.suche(ANFRAGE)


async def test_fehlergrund_landet_in_der_meldung():
    body = {"error": {"type": "x", "code": "y", "message": "origin unbekannt"}}
    async with make_client(Aufzeichnung(status=400, body=body)) as client:
        with pytest.raises(FlugsucheError, match="origin unbekannt"):
            await client.suche(ANFRAGE)


async def test_kontingent_aufgebraucht_ist_kein_spaeter_nochmal():
    """402 heißt „bezahlen", nicht „warten" — der Prüflauf soll nicht hoffen."""
    async with make_client(Aufzeichnung(status=402, body={})) as client:
        with pytest.raises(FlugsucheError) as info:
            await client.suche(ANFRAGE)
    assert not isinstance(info.value, (FlugsucheRateLimited, FlugsucheUnavailable))


async def test_netzwerkfehler_gilt_als_voruebergehend():
    def kaputt(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("keine Verbindung", request=request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(kaputt))
    client = IgnavClient(Settings(_env_file=None, ignav_api_key="k"), http=http)  # type: ignore[call-arg]
    with pytest.raises(FlugsucheUnavailable):
        await client.suche(ANFRAGE)
    await client.aclose()


async def test_buchungslink_schickt_die_ignav_id():
    body = json.loads(
        (Path(__file__).parent / "fixtures" / "ignav_booking_links_muc_fco.json").read_text(
            encoding="utf-8"
        )
    )
    aufzeichnung = Aufzeichnung(body=body)
    async with make_client(aufzeichnung) as client:
        link = await client.buchungslink("abc123")

    assert aufzeichnung.anfragen[0].url.path == "/api/fares/booking-links"
    assert aufzeichnung.koerper == {"ignav_id": "abc123"}
    assert link is not None and link.anbieter == "Lufthansa"


async def test_buchungslink_fehler_werden_uebersetzt():
    async with make_client(Aufzeichnung(status=503, body={})) as client:
        with pytest.raises(FlugsucheUnavailable):
            await client.buchungslink("abc123")


async def test_kalender_schickt_fenster_und_aufenthalt():
    body = json.loads(
        (Path(__file__).parent / "fixtures" / "ignav_cheapest_dates_muc_fco.json").read_text(
            encoding="utf-8"
        )
    )
    aufzeichnung = Aufzeichnung(body=body)
    anfrage = Suchanfrage(
        origin="MUC", destination="FCO", departure_date=date(2026, 12, 8), max_stops=0
    )
    async with make_client(aufzeichnung) as client:
        termine = await client.guenstigste_termine(anfrage, date(2026, 12, 14), 5)

    assert aufzeichnung.anfragen[0].url.path == "/api/fares/cheapest-dates"
    assert aufzeichnung.koerper == {
        "origin": "MUC",
        "destination": "FCO",
        "departure_date_range": {"start": "2026-12-08", "end": "2026-12-14"},
        "stay_days": 5,
        "adults": 1,
        "max_stops": 0,
        "market": "DE",
    }
    assert len(termine) == 7


async def test_kalender_laesst_max_stops_bei_egal_weg():
    aufzeichnung = Aufzeichnung(body={"dates": []})
    anfrage = Suchanfrage(
        origin="MUC", destination="FCO", departure_date=date(2026, 12, 8), max_stops=3
    )
    async with make_client(aufzeichnung) as client:
        await client.guenstigste_termine(anfrage, date(2026, 12, 14), 5)
    assert "max_stops" not in aufzeichnung.koerper
