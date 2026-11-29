"""Tests der Ignav-Normalisierung — gegen eine **echte** gespeicherte Antwort.

Die Fixture ist eine mitgeschnittene Suche München ⇄ Barcelona
(12.–19.02.2027, abgefragt am 29.11.2026). Herkunft: `fixtures/README.md`.
Reine Funktionen, kein Netz, keine Datenbank.
"""

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from app.services.flugsuche import FlugsucheError, filtere_nach_umstiegen
from app.services.ignav import (
    ist_bodenverkehr,
    normalisiere_angebot,
    normalisiere_antwort,
    normalisiere_termine,
    preis_zu_cent,
    waehle_buchungslink,
)

FIXTURE = Path(__file__).parent / "fixtures" / "ignav_round_trip_muc_bcn.json"


@pytest.fixture
def antwort() -> dict[str, Any]:
    daten: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return daten


# --- Preis -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("betrag", "erwartet"),
    [(128.0, 12800), (219, 21900), ("249.90", 24990), (1.15, 115), (0.1 + 0.2, 30)],
)
def test_preis_wird_exakt_in_cent_umgerechnet(betrag: float | int | str, erwartet: int):
    assert preis_zu_cent(betrag) == erwartet


def test_unlesbarer_preis_wird_gemeldet():
    with pytest.raises(FlugsucheError, match="Preis"):
        preis_zu_cent("gratis")


# --- Busverbindungen -----------------------------------------------------------


def test_busverbindungen_werden_aussortiert(antwort):
    """Der wichtigste Fund der echten Antwort: 42 von 169 enthalten einen Bus."""
    assert len(antwort["itineraries"]) == 169
    assert ist_bodenverkehr(antwort["itineraries"][0])  # 110 € Flixbus über Genf

    angebote = normalisiere_antwort(antwort)

    assert len(angebote) == 127
    assert min(a.preis_cents for a in angebote) == 12800  # nicht 11000 (der Bus)


def test_flug_ist_kein_bodenverkehr(antwort):
    assert not ist_bodenverkehr(antwort["itineraries"][10])


# --- Übersetzung ---------------------------------------------------------------


def test_direktflug_wird_korrekt_uebersetzt(antwort):
    angebot = normalisiere_angebot(antwort["itineraries"][10])

    assert angebot.anbieter_id == "349c9e9b68507573fc2d715abea2c5cb"
    assert angebot.preis_cents == 12800
    assert angebot.waehrung == "EUR"
    assert angebot.validierende_airline == "VY"
    assert angebot.maximale_umstiege == 0

    hin = angebot.hinflug.segmente[0]
    assert (hin.von, hin.nach, hin.fluggesellschaft, hin.flugnummer) == ("MUC", "BCN", "VY", "1165")
    # Ortszeit am Flughafen, ohne erfundene Zeitzone.
    assert hin.abflug_lokal == datetime(2027, 2, 12, 21, 5)
    assert hin.abflug_lokal.tzinfo is None
    assert angebot.hinflug.dauer_minuten == 130

    assert angebot.rueckflug is not None
    assert angebot.rueckflug.segmente[0].flugnummer == "1160"


def test_umstieg_zaehlt_als_ein_stopp_und_gesamtdauer_enthaelt_umsteigezeit(antwort):
    angebot = normalisiere_angebot(antwort["itineraries"][81])

    assert [s.nach for s in angebot.hinflug.segmente] == ["ZRH", "BCN"]
    assert angebot.hinflug.umstiege == 1
    # 160 min reine Flugzeit + 50 min Umsteigen — Ignav liefert die Gesamtdauer.
    assert angebot.hinflug.dauer_minuten == 210


def test_gepaeck_ohne_angabe_ist_unbekannt(antwort):
    assert normalisiere_angebot(antwort["itineraries"][10]).inkludierte_gepaeckstuecke is None


def test_null_gepaeckstuecke_ist_nicht_unbekannt(antwort):
    assert normalisiere_angebot(antwort["itineraries"][150]).inkludierte_gepaeckstuecke == 0


def test_rohdaten_bleiben_erhalten(antwort):
    roh = antwort["itineraries"][10]
    assert normalisiere_angebot(roh).rohdaten == roh


def test_zu_viele_umstiege_werden_gefiltert(antwort):
    direkt = filtere_nach_umstiegen(normalisiere_antwort(antwort), max_stops=0)

    assert len(direkt) == 49
    assert all(a.maximale_umstiege == 0 for a in direkt)


def test_kaputtes_angebot_wird_uebersprungen_statt_alles_zu_kippen(antwort):
    kaputt = {"price": {"amount": 1, "currency": "EUR"}}  # ohne outbound
    antwort["itineraries"] = [kaputt, antwort["itineraries"][10]]

    angebote = normalisiere_antwort(antwort)

    assert [a.preis_cents for a in angebote] == [12800]


def test_leere_antwort_ergibt_leere_liste():
    assert normalisiere_antwort({"itineraries": []}) == []
    assert normalisiere_antwort({}) == []


def test_einwegflug_hat_keinen_rueckflug(antwort):
    roh = dict(antwort["itineraries"][10], inbound=None)
    assert normalisiere_angebot(roh).rueckflug is None


# --- Buchungslink ----------------------------------------------------------------

BUCHUNG = Path(__file__).parent / "fixtures" / "ignav_booking_links_muc_fco.json"


def _link(name: str, typ: str | None, genau: str | None, url: str = "https://x.test") -> dict:
    return {"provider_name": name, "provider_type": typ, "specificity": genau, "url": url}


def test_echter_buchungslink_wird_gewaehlt():
    antwort = json.loads(BUCHUNG.read_text(encoding="utf-8"))

    link = waehle_buchungslink(antwort)

    assert link is not None
    assert link.anbieter == "Lufthansa"
    assert link.url.startswith("https://www.lufthansa.com/")


def test_eine_buchung_fuer_beide_richtungen_schlaegt_zwei_einzelne():
    antwort = {
        "booking_options": [
            {"legs": ["outbound"], "links": [_link("Nur Hin", "airline", "exact_flight")]},
            {"legs": ["outbound", "inbound"], "links": [_link("Beides", "third_party", None)]},
        ]
    }
    assert waehle_buchungslink(antwort).anbieter == "Beides"  # type: ignore[union-attr]


def test_airline_schlaegt_vermittler():
    antwort = {
        "booking_options": [
            {
                "legs": ["outbound", "inbound"],
                "links": [
                    _link("Portal", "third_party", "exact_flight"),
                    _link("LH", "airline", None),
                ],
            }
        ]
    }
    assert waehle_buchungslink(antwort).anbieter == "LH"  # type: ignore[union-attr]


def test_unsichere_oder_fehlende_urls_werden_ignoriert():
    antwort = {
        "booking_options": [
            {"legs": ["outbound"], "links": [_link("Unsicher", "airline", None, "http://x.test")]},
            {
                "legs": ["outbound"],
                "links": [_link("Skript", "airline", None, "javascript:alert(1)")],
            },
        ]
    }
    assert waehle_buchungslink(antwort) is None


def test_ohne_buchungsoptionen_gibt_es_keinen_link():
    assert waehle_buchungslink({"booking_options": []}) is None
    assert waehle_buchungslink({}) is None


# --- Kalender (cheapest-dates) ----------------------------------------------------

KALENDER = Path(__file__).parent / "fixtures" / "ignav_cheapest_dates_muc_fco.json"


def test_echter_kalender_wird_uebersetzt():
    termine = normalisiere_termine(json.loads(KALENDER.read_text(encoding="utf-8")), "EUR")

    assert len(termine) == 7
    guenstigster = min(termine, key=lambda t: t.preis_cents)
    assert (guenstigster.abflug, guenstigster.rueckflug) == (date(2026, 12, 11), date(2026, 12, 16))
    assert guenstigster.preis_cents == 10800  # statt 316 € am festen 08.12.


def test_tage_ohne_preis_und_fremde_waehrung_fallen_weg():
    antwort = {
        "dates": [
            {"departure_date": "2026-12-08", "status": "no_price", "price": None},
            {
                "departure_date": "2026-12-09",
                "return_date": "2026-12-14",
                "status": "priced",
                "price": {"amount": 99, "currency": "USD"},
            },
            {
                "departure_date": "kaputt",
                "status": "priced",
                "price": {"amount": 50, "currency": "EUR"},
            },
            {
                "departure_date": "2026-12-10",
                "return_date": "2026-12-15",
                "status": "priced",
                "price": {"amount": 120.5, "currency": "EUR"},
            },
        ]
    }
    assert [t.preis_cents for t in normalisiere_termine(antwort, "EUR")] == [12050]
