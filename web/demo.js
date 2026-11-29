// Demo-Modus: beantwortet die Backend-Aufrufe im Browser mit Beispieldaten.
//
// Wozu: Die echte App braucht Backend, Datenbank, Supabase und eine
// Flugpreis-API. Für Screenshots und zum Herzeigen reicht der Client allein.
// Eingeschaltet mit `?demo` in der Adresse (siehe config.js). Alles lebt nur
// im Speicher — nach dem Neuladen ist der Ausgangszustand wieder da.
//
// Die Datenformen entsprechen exakt den Pydantic-Antworten des Backends
// (`schemas/price_alert.py`, `schemas/ergebnis.py`, `schemas/nlp.py`).

const jetzt = new Date();
const vorStunden = (h) => new Date(jetzt - h * 3600_000).toISOString();

function alarm(id, felder) {
  return {
    id,
    min_trip_duration_days: null,
    max_trip_duration_days: null,
    currency: "EUR",
    adults: 1,
    include_checked_bag: false,
    avoid_night_flights: false,
    is_active: true,
    check_interval_minutes: 360,
    last_checked_at: vorStunden(2),
    created_at: vorStunden(24 * 12),
    updated_at: vorStunden(24 * 12),
    ...felder,
  };
}

let alarme = [
  alarm("00000000-0000-4000-8000-000000000001", {
    origin: "MUC", destination: "BCN",
    earliest_departure_date: "2027-03-12", latest_return_date: "2027-03-22",
    max_stops: 1, max_price_cents: 18000,
  }),
  alarm("00000000-0000-4000-8000-000000000002", {
    origin: "FRA", destination: "LIS",
    earliest_departure_date: "2027-05-01", latest_return_date: "2027-05-15",
    max_stops: 0, max_price_cents: 22000, adults: 2,
  }),
  alarm("00000000-0000-4000-8000-000000000003", {
    origin: "BER", destination: "JFK",
    earliest_departure_date: "2027-07-03", latest_return_date: "2027-07-24",
    max_stops: 1, max_price_cents: 45000, is_active: false, last_checked_at: null,
  }),
];

function segment(von, nach, ab, an, airline, nummer) {
  const dauer = Math.round((new Date(an) - new Date(ab)) / 60000);
  return {
    von, nach, abflug_lokal: ab, ankunft_lokal: an,
    fluggesellschaft: airline, flugnummer: nummer, dauer_minuten: dauer,
  };
}

function angebot(id, preis, airline, hin, rueck, gepaeck, extra = {}) {
  const summe = (s) => s.reduce((n, x) => n + x.dauer_minuten, 0);
  return {
    id, total_price_cents: preis, currency: "EUR", validating_airline: airline,
    outbound_departure_at: hin[0].abflug_lokal,
    outbound_arrival_at: hin.at(-1).ankunft_lokal,
    outbound_stops: hin.length - 1, outbound_duration_minutes: summe(hin),
    outbound_segments: hin,
    inbound_departure_at: rueck[0].abflug_lokal,
    inbound_arrival_at: rueck.at(-1).ankunft_lokal,
    inbound_stops: rueck.length - 1, inbound_duration_minutes: summe(rueck),
    inbound_segments: rueck,
    included_checked_bags: gepaeck, booking_url: null,
    found_at: vorStunden(26), last_seen_at: vorStunden(2),
    ...extra,
  };
}

const ANGEBOTE = {
  "00000000-0000-4000-8000-000000000001": [
    angebot("o1", 14990, "VY",
      [segment("MUC", "BCN", "2027-03-12T07:05:00", "2027-03-12T09:10:00", "VY", "1817")],
      [segment("BCN", "MUC", "2027-03-22T19:40:00", "2027-03-22T21:50:00", "VY", "1818")],
      0),
    angebot("o2", 17350, "LH",
      [segment("MUC", "BCN", "2027-03-13T10:20:00", "2027-03-13T12:25:00", "LH", "1814")],
      [segment("BCN", "MUC", "2027-03-21T13:15:00", "2027-03-21T15:20:00", "LH", "1815")],
      1),
    angebot("o3", 16480, "LX",
      [
        segment("MUC", "ZRH", "2027-03-12T06:30:00", "2027-03-12T07:25:00", "LX", "1105"),
        segment("ZRH", "BCN", "2027-03-12T08:40:00", "2027-03-12T10:30:00", "LX", "1952"),
      ],
      [segment("BCN", "MUC", "2027-03-22T18:00:00", "2027-03-22T20:05:00", "LX", "1953")],
      null),
  ],
  "00000000-0000-4000-8000-000000000002": [
    angebot("o4", 19800, "TP",
      [segment("FRA", "LIS", "2027-05-01T09:55:00", "2027-05-01T11:55:00", "TP", "579")],
      [segment("LIS", "FRA", "2027-05-15T06:10:00", "2027-05-15T10:05:00", "TP", "576")],
      1),
  ],
  "00000000-0000-4000-8000-000000000003": [],
};

// Preisverlauf der letzten zwei Wochen: täglich der günstigste Fund.
function punkte(basis, schwankung) {
  return Array.from({ length: 14 }, (_, i) => {
    const tag = new Date(jetzt - (13 - i) * 86400_000).toISOString().slice(0, 10);
    const welle = Math.round(Math.sin(i / 2) * schwankung) - i * 150;
    return { tag, min_price_cents: basis + welle };
  });
}

const VERLAUF = {
  "00000000-0000-4000-8000-000000000001": {
    bewertung: {
      einordnung: "guenstig", datenpunkte: 14, median_cents: 17900,
      minimum_cents: 14990, abweichung_prozent: -16.3, ist_bestpreis: true,
    },
    aktueller_preis_cents: 14990,
    punkte: [...punkte(18500, 1200).slice(0, 13), { tag: jetzt.toISOString().slice(0, 10), min_price_cents: 14990 }],
    erklaerung:
      "149,90 € ist der niedrigste Preis seit Beginn der Beobachtung und liegt " +
      "16 % unter dem üblichen Preis für März. Direktflug mit Vueling, " +
      "allerdings ohne aufgegebenes Gepäck.",
    erklaerung_quelle: "claude",
  },
  "00000000-0000-4000-8000-000000000002": {
    bewertung: {
      einordnung: "normal", datenpunkte: 9, median_cents: 20100,
      minimum_cents: 19300, abweichung_prozent: -1.5, ist_bestpreis: false,
    },
    aktueller_preis_cents: 19800,
    punkte: punkte(20500, 600).slice(5),
    erklaerung: "198,00 € liegt im üblichen Rahmen für diese Strecke im Mai.",
    erklaerung_quelle: "baukasten",
  },
  "00000000-0000-4000-8000-000000000003": { bewertung: null, aktueller_preis_cents: null, punkte: [], erklaerung: null },
};

// Stark vereinfachte Version von `services/nlp.py` — dort macht das Claude.
function entwurf(text) {
  const codes = text.match(/\b[A-Z]{3}\b/g) ?? []; // nur Großgeschriebenes, sonst wird „Von" zu VON
  const preis = text.match(/(\d+)\s*(€|euro)/i);
  const felder = {};
  if (codes[0]) felder.origin = codes[0];
  if (codes[1]) felder.destination = codes[1];
  if (preis) felder.max_price_cents = Number(preis[1]) * 100;
  if (/direkt/i.test(text)) felder.max_stops = 0;
  return {
    felder,
    hinweise: [
      "Demo-Modus: Hier erkennt nur ein einfaches Muster Flughafen-Codes und " +
        "Preise. In der echten App versteht Claude den ganzen Satz.",
    ],
    vollstaendig: false,
  };
}

/** Beantwortet einen Backend-Aufruf wie das echte FastAPI-Backend. */
export async function demoAntwort(methode, pfad, daten) {
  await new Promise((fertig) => setTimeout(fertig, 250)); // Ladezustand sichtbar machen
  const id = pfad.split("/")[2];

  if (pfad === "/health") return { status: "ok", database: "ok" };
  if (pfad === "/me") return methode === "DELETE" ? null : { email: "demo@example.com" };
  if (pfad === "/push/config") return { aktiviert: false, public_key: null };
  if (pfad === "/alerts/entwurf") return entwurf(daten.text);

  if (pfad === "/alerts" && methode === "GET") return alarme;
  if (pfad === "/alerts" && methode === "POST") {
    const neu = alarm(crypto.randomUUID(), { ...daten, last_checked_at: null });
    alarme = [neu, ...alarme];
    ANGEBOTE[neu.id] = [];
    VERLAUF[neu.id] = VERLAUF["00000000-0000-4000-8000-000000000003"];
    return neu;
  }
  if (pfad.endsWith("/buchungslink")) {
    return { url: "https://www.google.com/travel/flights", anbieter: "Google Flights (Demo)" };
  }
  if (pfad.endsWith("/offers")) return ANGEBOTE[id] ?? [];
  if (pfad.endsWith("/verlauf")) return VERLAUF[id] ?? VERLAUF["00000000-0000-4000-8000-000000000003"];
  if (methode === "PATCH") {
    alarme = alarme.map((a) => (a.id === id ? { ...a, ...daten } : a));
    return alarme.find((a) => a.id === id);
  }
  if (methode === "DELETE") {
    alarme = alarme.filter((a) => a.id !== id);
    return null;
  }
  return null;
}

/** Was Supabase beim Anmelden zurückgäbe — jedes Passwort passt. */
export function demoSitzung(email) {
  return {
    access_token: "demo",
    refresh_token: "demo",
    expires_in: 86400,
    user: { email: email || "demo@example.com" },
  };
}

// Hinweisband, damit niemand die Beispieldaten für echte Preise hält.
const band = document.createElement("div");
band.className = "demo-band";
band.textContent =
  "Demo-Modus: Beispieldaten, kein Server. Anmelden mit beliebiger E-Mail und beliebigem Passwort.";
document.body.prepend(band);
