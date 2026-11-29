"""Endpunkte der Ergebnisanzeige (M9).

Vier Stück:

* `GET /alerts/{id}/offers`        — die Funde eines Alarms
* `GET /alerts/{id}/verlauf`       — Preisverlauf + Einordnung aus M7
* `GET /offers/{id}`               — ein einzelnes Angebot (Ziel des Deep-Links)
* `POST /offers/{id}/buchungslink` — Link zum Buchen, auf Klick geholt

Die ersten beiden hängen unter `/alerts`, gehören aber inhaltlich hierher und
nicht ins CRUD — deshalb ein eigener Router mit demselben Präfix. FastAPI
sortiert das beim Einhängen zusammen.
"""

import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser
from app.config import Settings, get_settings
from app.core.ratelimit import begrenze, teuer
from app.db import get_db
from app.schemas.ergebnis import BuchungslinkResponse, FlightOfferResponse, PreisverlaufResponse
from app.services import ergebnisse as service
from app.services.flugsuche import Buchungsquelle, FlugsucheError
from app.services.ignav import IgnavClient

logger = logging.getLogger(__name__)

alarm_router = APIRouter(prefix="/alerts", tags=["ergebnisse"])
angebot_router = APIRouter(prefix="/offers", tags=["ergebnisse"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

NICHT_GEFUNDEN = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND,
    detail="Nicht gefunden.",
)


@alarm_router.get(
    "/{alert_id}/offers",
    response_model=list[FlightOfferResponse],
    summary="Funde eines Alarms",
)
async def list_offers(
    alert_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = service.STANDARD_LIMIT,
) -> list[FlightOfferResponse]:
    angebote = await service.liste_angebote(session, user.id, alert_id, limit)
    if angebote is None:
        raise NICHT_GEFUNDEN
    return [FlightOfferResponse.aus(a) for a in angebote]


@alarm_router.get(
    "/{alert_id}/verlauf",
    response_model=PreisverlaufResponse,
    summary="Preisverlauf und Einordnung",
)
async def read_verlauf(
    alert_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> PreisverlaufResponse:
    verlauf = await service.hole_verlauf(session, user.id, alert_id)
    if verlauf is None:
        raise NICHT_GEFUNDEN
    return verlauf


@angebot_router.get(
    "/{offer_id}",
    response_model=FlightOfferResponse,
    summary="Ein einzelnes Angebot",
)
async def read_offer(
    offer_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> FlightOfferResponse:
    angebot = await service.hole_angebot(session, user.id, offer_id)
    if angebot is None:
        raise NICHT_GEFUNDEN
    return FlightOfferResponse.aus(angebot)


async def hole_buchungsquelle(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncIterator[Buchungsquelle]:
    """Der Ignav-Client als Dependency — im Test per `dependency_overrides` ersetzt."""
    async with IgnavClient(settings) as client:
        yield client


@angebot_router.post(
    "/{offer_id}/buchungslink",
    response_model=BuchungslinkResponse,
    summary="Buchungslink zu einem Angebot holen",
    # Der erste Abruf kostet eine Ignav-Anfrage. Dieselbe Grenze wie beim
    # Freitext: genug zum Buchen, zu wenig für eine Schleife.
    dependencies=[Depends(begrenze(teuer, "buchungslink"))],
)
async def create_buchungslink(
    offer_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    quelle: Annotated[Buchungsquelle, Depends(hole_buchungsquelle)],
) -> BuchungslinkResponse:
    """POST, nicht GET: Der Aufruf kostet etwas und speichert den Link.

    Ein GET könnte ein Browser oder Vorschau-Dienst von sich aus abrufen.
    """
    angebot = await service.hole_angebot(session, user.id, offer_id)
    if angebot is None:
        raise NICHT_GEFUNDEN

    try:
        link = await service.buchungslink_fuer(session, angebot, quelle)
    except FlugsucheError as exc:
        logger.warning("Buchungslink für %s nicht abrufbar: %s", offer_id, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Der Buchungslink lässt sich gerade nicht abrufen. Bitte gleich noch einmal.",
        ) from exc

    if link is None:
        # 409 statt 404: Das Angebot gibt es, nur der Preis ist vermutlich weg.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Für dieses Angebot gibt es keinen Buchungslink mehr — "
            "der Preis ist vermutlich nicht mehr verfügbar.",
        )
    return BuchungslinkResponse(url=link.url, anbieter=link.anbieter)
