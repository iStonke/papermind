from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import require_admin
from app.db import get_db
from app.schemas.background import BackgroundHistory, BackgroundNightSkip, BackgroundOverview, BackgroundWarnings
from app.schemas.common import ErrorResponse
from app.schemas.system import (
    PowerActionRequest,
    PowerActionResponse,
    ServiceActionResponse,
    ServiceStatusResponse,
    SystemStatus,
)
from app.services import system_status as service

# Systemmetriken und v. a. Power-Aktionen (Herunterfahren/Neustart) sind reine
# Admin-Funktionen.
router = APIRouter(prefix="/api/system", tags=["System"], dependencies=[Depends(require_admin)])


@router.get(
    "/status",
    response_model=SystemStatus,
    summary="Hardware-/Systemstatus des Hosts (Raspberry Pi)",
)
async def get_system_status(db: Session = Depends(get_db, scope="function")) -> SystemStatus:
    return await service.collect_status(db)


@router.get(
    "/services",
    response_model=ServiceStatusResponse,
    summary="Status der PaperMind-Dienste",
)
async def get_service_status(db: Session = Depends(get_db, scope="function")) -> ServiceStatusResponse:
    return await service.collect_service_status(db)


@router.post(
    "/services/{service_key}/actions/{action}",
    response_model=ServiceActionResponse,
    summary="Dienstaktion ausführen",
)
async def post_service_action(service_key: str, action: str, db: Session = Depends(get_db, scope="function")) -> ServiceActionResponse:
    return await service.request_service_action(db, service_key, action)


@router.get(
    "/background",
    response_model=BackgroundOverview,
    summary="Hintergrundläufe: Zustand, letzter und nächster Lauf",
)
def get_background(db: Session = Depends(get_db, scope="function")) -> BackgroundOverview:
    from app.services.background_overview import overview

    return BackgroundOverview.model_validate(overview(db))


@router.get(
    "/background/warnings",
    response_model=BackgroundWarnings,
    summary="Hinweise für die Übersicht: wiederholt fehlgeschlagene Hintergrundläufe",
)
def get_background_warnings(db: Session = Depends(get_db, scope="function")) -> BackgroundWarnings:
    from app.services.background_overview import warnings

    return BackgroundWarnings.model_validate(warnings(db))


@router.get(
    "/background/{key}/runs",
    response_model=BackgroundHistory,
    summary="Verlauf eines Hintergrundlaufs (die letzten 20)",
    responses={404: {"model": ErrorResponse}},
)
def get_background_history(key: str, db: Session = Depends(get_db, scope="function")) -> BackgroundHistory:
    from app.services.background_overview import history

    return BackgroundHistory.model_validate(history(db, key))


@router.post(
    "/background/night-skip",
    response_model=BackgroundOverview,
    summary="Laufendes bzw. bevorstehendes Nachtfenster einmalig aussetzen",
)
def set_background_night_skip(payload: BackgroundNightSkip, db: Session = Depends(get_db, scope="function")) -> BackgroundOverview:
    """Welche Nacht gemeint ist, bestimmt die Uhr des Servers. Laufende Schritte werden
    noch fertig; danach startet bis zum nächsten Fenster nichts Nächtliches mehr."""
    from app.services.background_overview import overview
    from app.services.settings import SettingsService

    SettingsService(db).set_night_skip(payload.skip)
    return BackgroundOverview.model_validate(overview(db))


@router.post(
    "/background/{key}/run",
    response_model=BackgroundOverview,
    summary="Hintergrundlauf jetzt ausführen",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def run_background_lane(key: str, db: Session = Depends(get_db, scope="function")) -> BackgroundOverview:
    """Fordert einen geplanten Lauf an; der Worker startet ihn binnen Sekunden,
    sobald Dokumentarbeit frei ist. Liefert die aktualisierte Übersicht."""
    from app.services.background_overview import overview, request_run

    request_run(db, key)
    return BackgroundOverview.model_validate(overview(db))


@router.post(
    "/power",
    response_model=PowerActionResponse,
    summary="Host herunterfahren oder neu starten",
    responses={400: {"model": ErrorResponse}},
)
def post_power_action(payload: PowerActionRequest) -> PowerActionResponse:
    accepted, detail = service.request_power_action(payload.action)
    return PowerActionResponse(accepted=accepted, action=payload.action, detail=detail)
