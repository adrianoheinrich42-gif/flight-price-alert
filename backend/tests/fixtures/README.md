# Test-Fixtures

Gespeicherte Antworten externer Dienste. Sie machen die Tests **offline
lauffähig** und halten sie schnell: Kein Test darf ins echte Netz gehen.

## `ignav_round_trip_muc_bcn.json`

**Echter Mitschnitt** von `POST https://ignav.com/api/fares/round-trip`,
abgefragt am 29.11.2026: MUC ⇄ BCN, 12.02.2027 – 19.02.2027, 1 Erwachsener,
`max_stops = 1`, `market = DE` (Euro). Unverändert gespeichert, 169 Angebote.

Was die Tests daran festmachen:

| Index | Fall |
|-------|------|
| 0     | **Busverbindung** (Flixbus über Genf, 110 €) — muss aussortiert werden. 42 der 169 Angebote enthalten einen Bus. |
| 10    | Direktflug Vueling VY1165 / VY1160, 128 € — der günstigste echte Flug |
| 81    | Ein Umstieg (MUC–ZRH–BCN), Gesamtdauer 210 min inklusive Umsteigezeit |
| 150   | Gepäck ausdrücklich `{"checked": 0}` — „kein Gepäck", nicht „unbekannt" |

Neu erzeugen (verbraucht **eine** Ignav-Anfrage):

```
uv run python -m scripts.flugsuche MUC BCN 2027-02-12 --rueckflug 2027-02-19 --roh   > tests/fixtures/ignav_round_trip_muc_bcn.json
```

Danach stimmen die Indizes und Preise in den Tests nicht mehr — die Tests
sind dann bewusst anzupassen, nicht die Fixture.

Die frühere Amadeus-Fixture war **nachgebaut**, nie echt, und ist mit dem
Amadeus-Code entfernt worden (in der Git-Historie bis Commit `e7a402b`).

## `ignav_booking_links_muc_fco.json`

**Echter Mitschnitt** von `POST https://ignav.com/api/fares/booking-links`
(29.11.2026) für das günstigste Angebot MUC ⇄ FCO, 08.–19.12.2026, direkt,
316 €. Eine Buchungsoption für beide Richtungen mit genau einem Link:
direkt bei Lufthansa, gleicher Preis.

## `ignav_cheapest_dates_muc_fco.json`

**Echter Mitschnitt** von `POST https://ignav.com/api/fares/cheapest-dates`
(29.11.2026): MUC ⇄ FCO, Abflug 08.–14.12.2026, 5 Tage Aufenthalt, direkt,
`market = DE`. Sieben Tage, alle `priced`, Preise `unverified` (Schätzwerte).
Der feste Termin 08.12. kostet 316 €, der 11.12. nur 108 € — genau der
Grund für den Datums-Fächer.
