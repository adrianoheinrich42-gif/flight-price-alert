"""Prüfung der Supabase-Zugangstoken (JWT).

Warum das hier so klein ist: **Wir stellen keine Token aus.** Login, Passwort-
Hashing, Reset-Mails und die Token-Ausgabe macht Supabase. Unsere einzige
Aufgabe ist zu prüfen, ob ein mitgeschicktes Token echt und gültig ist — und
wenn ja, wer dahintersteckt.

Ein JWT besteht aus drei mit Punkt getrennten Teilen: Kopf, Inhalt
("Claims") und Signatur. Der Inhalt ist **nicht verschlüsselt**, nur
signiert — jeder kann ihn lesen, aber niemand ohne das Geheimnis ändern.
Deshalb ist die Signaturprüfung der ganze Sicherheitsgewinn; auf ungeprüfte
Claims darf man sich nie verlassen.

Geprüft wird:
  * Signatur — je nach Verfahren im Token-Kopf:
      - **ES256/RS256** (neue Supabase-Projekte, seit Nov. 2026 der Normalfall):
        mit dem *öffentlichen* Schlüssel, den Supabase unter
        `<SUPABASE_URL>/auth/v1/.well-known/jwks.json` veröffentlicht. Kein
        Geheimnis nötig.
      - **HS256** (ältere Projekte): mit `SUPABASE_JWT_SECRET`.
  * Ablaufzeit `exp` (macht PyJWT selbst)
  * Empfänger `aud` — muss "authenticated" sein
  * Aussteller `iss` — nur wenn `SUPABASE_URL` gesetzt ist
  * `sub` ist vorhanden und eine UUID (das ist die Nutzer-ID)
"""

import functools
import uuid
from typing import Any

import jwt
from pydantic import BaseModel

from app.config import Settings


class TokenError(Exception):
    """Token fehlt, ist kaputt, abgelaufen oder gefälscht.

    Eigene Klasse statt der PyJWT-Fehler: So kennt die API-Schicht nur einen
    Fehlertyp und die Bibliothek bleibt austauschbar.
    """


class AuthConfigError(Exception):
    """Das Backend kann Token nicht prüfen (Secret/URL fehlt, JWKS unerreichbar).

    Bewusst getrennt von `TokenError`: Das ist **unser** Fehler, nicht der des
    Aufrufers — er führt zu HTTP 500, nicht zu 401.
    """


class TokenClaims(BaseModel):
    """Die Felder aus dem Token, die uns interessieren."""

    user_id: uuid.UUID
    email: str | None = None


_ASYMMETRISCH = ["ES256", "RS256"]


@functools.cache
def _jwk_client(jwks_url: str) -> jwt.PyJWKClient:
    """Ein Client pro URL; er merkt sich die Schlüssel eine Stunde lang.

    shortcut: `PyJWKClient` lädt synchron und blockiert die Event-Loop kurz —
    nur beim ersten Token und nach einem Schlüsselwechsel. Bei einer
    API-Instanz egal; bei viel Last die Schlüssel beim Start vorladen.
    """
    return jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)


def _pruefschluessel(token: str, settings: Settings) -> tuple[Any, list[str]]:
    """Welcher Schlüssel und welche Verfahren gelten für dieses Token?

    Der Kopf des Tokens ist ungeprüft und kommt vom Aufrufer. Er wählt nur den
    *Weg* — jeder Weg erlaubt ausschließlich seine eigenen Verfahren. Ein
    Angreifer kann so nicht etwa „HS256 mit dem öffentlichen Schlüssel als
    Geheimnis" erzwingen (der klassische „Algorithm Confusion"-Angriff), und
    `alg: none` fällt durch.
    """
    try:
        alg = jwt.get_unverified_header(token).get("alg")
    except jwt.InvalidTokenError as exc:
        raise TokenError(f"Token ungültig: {type(exc).__name__}") from exc

    if alg == "HS256":
        if not settings.supabase_jwt_secret:
            raise AuthConfigError(
                "SUPABASE_JWT_SECRET ist nicht gesetzt — ohne Geheimnis lässt sich "
                "kein HS256-Token prüfen. Wert aus dem Supabase-Dashboard in die .env."
            )
        return settings.supabase_jwt_secret, ["HS256"]

    if alg in _ASYMMETRISCH:
        if not settings.supabase_url:
            raise AuthConfigError(
                "SUPABASE_URL ist nicht gesetzt — ohne sie lässt sich der öffentliche "
                "Schlüssel nicht abrufen."
            )
        jwks_url = f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        try:
            return _jwk_client(jwks_url).get_signing_key_from_jwt(token).key, _ASYMMETRISCH
        except jwt.PyJWKClientConnectionError as exc:
            # Unser Problem (Netz, Supabase down), nicht das des Nutzers → 500.
            raise AuthConfigError(f"Schlüsselliste nicht erreichbar: {exc}") from exc
        except jwt.PyJWKClientError as exc:
            # z. B. unbekannte Schlüssel-ID: das Token passt zu keinem Schlüssel.
            raise TokenError(f"Kein passender Schlüssel: {type(exc).__name__}") from exc

    raise TokenError(f"Verfahren {alg!r} nicht erlaubt.")


def decode_supabase_token(token: str, settings: Settings) -> TokenClaims:
    """Token prüfen und die Nutzerangaben herausziehen.

    Wirft `TokenError`, wenn das Token nicht vertrauenswürdig ist, und
    `AuthConfigError`, wenn das Backend es nicht prüfen kann.
    """
    schluessel, verfahren = _pruefschluessel(token, settings)

    # `iss` nur prüfen, wenn wir ihn kennen. Sonst würde ein leerer Wert
    # jede Prüfung scheitern lassen, obwohl das Token in Ordnung ist.
    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None

    try:
        payload: dict[str, object] = jwt.decode(
            token,
            schluessel,
            algorithms=verfahren,  # fest je Weg, siehe `_pruefschluessel`
            audience=settings.supabase_jwt_audience,
            issuer=issuer,
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError as exc:
        # Nach außen absichtlich vage — der Grund gehört ins Log, nicht in die
        # Antwort. Sonst verrät man Angreifern, wie weit sie gekommen sind.
        raise TokenError(f"Token ungültig: {type(exc).__name__}") from exc

    raw_sub = payload.get("sub")
    if not isinstance(raw_sub, str):
        raise TokenError("Token enthält kein brauchbares Feld 'sub'.")

    try:
        user_id = uuid.UUID(raw_sub)
    except ValueError as exc:
        # Supabase nutzt UUIDs. Etwas anderes passt nicht zu `users.id`.
        raise TokenError("Feld 'sub' ist keine UUID.") from exc

    raw_email = payload.get("email")
    email = raw_email if isinstance(raw_email, str) and raw_email else None

    return TokenClaims(user_id=user_id, email=email)
