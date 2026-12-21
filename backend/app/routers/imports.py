import asyncio
import hashlib
import json
import logging
import time
import uuid
from collections import OrderedDict
from weakref import WeakValueDictionary

from fastapi import APIRouter, Depends, File, Header, Query, Request, status, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from cryptography.fernet import InvalidToken
from pydantic import BaseModel, Field, SecretStr

from app.services import mail_state, mail_credentials, mail_inbox as mail

from fastapi import HTTPException

from app.core.config import get_settings
from app.core.deps import _header_token, _user_from_token, get_current_user, token_secret
from app.core.auth import decode_access_token
from app.core.security import verify_shared_upload_api_key
from app.db import get_db
from app.db.session import AppSessionLocal
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.import_staging import (
    ImportArchiveTitleRequest,
    ImportArchiveTitleResponse,
    ImportCommitRequest,
    ImportCommitResponse,
    ImportInboxAssignRequest,
    ImportInboxAssignResponse,
    ImportInboxClaimRequest,
    ImportInboxClaimResponse,
    ImportInboxDiscardPagesRequest,
    ImportInboxDiscardPagesResponse,
    ImportInboxDiscardRequest,
    ImportInboxDiscardResponse,
    ImportInboxListResponse,
    ImportInboxUploadResponse,
    ImportSourceUploadResponse,
)
from app.schemas.import_staging import StageTitleSuggestRequest, StageTitleSuggestResponse
from app.services.import_archive_titles import suggest_archive_title
from app.services.import_inbox import ImportInboxService
from app.services.import_staging import ImportStagingService

router = APIRouter(prefix="/api/import", tags=["Import"])
settings = get_settings()
logger = logging.getLogger("papermind.import")

# Server-seitiges Poll-Intervall des SSE-Streams. Der Client hält EINE offene
# Verbindung und bekommt Änderungen gepusht; sein eigenes Polling ist nur noch
# Fallback. Die DB-Abfrage ist günstig (indizierte Owner-Query), das Intervall
# bestimmt also nur, wie schnell ein Scan-Statuswechsel beim Client ankommt.
SSE_POLL_INTERVAL_SECONDS = 0.5
SSE_IDLE_INTERVAL_SECONDS = 2.0
SSE_SESSION_CHECK_SECONDS = 5.0
_inbox_cache: OrderedDict = OrderedDict()
_inbox_locks = WeakValueDictionary()
# Kommentar-Heartbeat, damit Proxys (Caddy) die Leerlaufverbindung nicht kappen.
SSE_HEARTBEAT_SECONDS = 20.0


def _inbox_busy(payload: dict) -> bool:
    return bool(payload.get("scanning") or any(
        job.get("state") in {"queued", "scanning", "processing"}
        for job in payload.get("scan_jobs", [])
    ))


async def _cached_inbox_payload(owner_id: uuid.UUID) -> dict:
    lock = _inbox_locks.setdefault(owner_id, asyncio.Lock())
    async with lock:
        cached = _inbox_cache.get(owner_id)
        if cached:
            timestamp, payload = cached
            ttl = SSE_POLL_INTERVAL_SECONDS if _inbox_busy(payload) else SSE_IDLE_INTERVAL_SECONDS
            if time.monotonic() - timestamp < ttl:
                _inbox_cache.move_to_end(owner_id)
                return payload
        payload = await asyncio.to_thread(_load_inbox_payload, owner_id)
        _inbox_cache[owner_id] = (time.monotonic(), payload)
        _inbox_cache.move_to_end(owner_id)
        while len(_inbox_cache) > 64:
            _inbox_cache.popitem(last=False)
        return payload


def _stream_session_active(token: str, owner_id: uuid.UUID) -> bool:
    with AppSessionLocal() as db:
        if not settings.auth_enabled:
            user = db.get(User, owner_id)
        else:
            user = _user_from_token(db, token, allowed_scopes={"session"})
        return user is not None and user.is_active and user.id == owner_id


def _load_inbox_payload(owner_id: uuid.UUID) -> dict:
    """Inbox-Status für einen Benutzer laden (eigene RLS-Session pro Aufruf).

    Läuft in einem Thread, daher eine kurzlebige Session statt der request-
    gebundenen - sonst bliebe für die Lebensdauer des Streams eine Verbindung
    belegt. owner_id wird für die RLS-Policy gesetzt (siehe db/session.py)."""
    db = AppSessionLocal()
    try:
        db.info["owner_id"] = str(owner_id)
        result = ImportInboxService(db, owner_id).list_pending(limit=50)
        return result.model_dump(mode="json")
    finally:
        db.close()


def _verify_inbox_api_key(
    request: Request,
    authorization: str | None = Header(default=None),
) -> None:
    verify_shared_upload_api_key(
        request,
        authorization,
        service_name="Import inbox",
        rate_limit_bucket="import_inbox",
    )


@router.post("/archive-title", response_model=ImportArchiveTitleResponse, summary="Suggest a name from related archive titles")
def get_import_archive_title(
    payload: ImportArchiveTitleRequest,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> ImportArchiveTitleResponse:
    return suggest_archive_title(db, user.id, payload)


@router.get("/stages/{stage_id}/analysis", summary="Read analysis progress without starting work")
def get_import_stage_analysis(stage_id: str, documentRevision: str,
    sourceFileIds: list[uuid.UUID] = Query(..., min_length=1, max_length=100),
    db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)) -> dict:
    return ImportStagingService(db, user.id).get_stage_analysis(stage_id, documentRevision, [str(value) for value in sourceFileIds])


@router.post(
    "/source",
    response_model=ImportSourceUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload source PDFs into import staging",
    responses={400: {"model": ErrorResponse}, 413: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
def upload_import_sources(
    files: list[UploadFile] = File(..., description="PDF files"),
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> ImportSourceUploadResponse:
    service = ImportStagingService(db, user.id)
    return service.upload_sources(files)


@router.post(
    "/inbox",
    response_model=ImportInboxUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload Shortcut PDFs into the import inbox",
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def upload_import_inbox(
    files: list[UploadFile] = File(..., description="PDF files"),
    x_client_name: str | None = Header(default=None, alias="X-Client-Name"),
    db: Session = Depends(get_db, scope="function"),
    _: None = Depends(_verify_inbox_api_key),
) -> ImportInboxUploadResponse:
    # Vorübergehend deaktiviert: maschinelle Importe ohne Benutzerkontext sind
    # mit der Pro-Benutzer-Datentrennung nicht zuordenbar.
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Der Inbox-Upload ist mit der Pro-Benutzer-Trennung vorübergehend deaktiviert.",
    )


@router.get(
    "/inbox",
    response_model=ImportInboxListResponse,
    summary="List pending Shortcut uploads in the import inbox",
    responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
def list_import_inbox(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> ImportInboxListResponse:
    service = ImportInboxService(db, user.id)
    return service.list_pending(limit=limit)


@router.get(
    "/scanner/{scanner_id}/live-preview",
    response_class=FileResponse,
    summary="Serve the current authenticated scanner live preview",
    responses={404: {"model": ErrorResponse}},
)
def get_scanner_live_preview(
    scanner_id: uuid.UUID,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> FileResponse:
    preview_path = ImportInboxService(db, user.id).get_scanner_live_preview_path(scanner_id)
    if preview_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Live preview not found")
    return FileResponse(
        path=str(preview_path),
        media_type="image/png",
        filename=f"scanner-{scanner_id}.preview.png",
        content_disposition_type="inline",
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/inbox/events",
    summary="Server-Sent Events stream of import inbox / scan job changes",
    responses={401: {"model": ErrorResponse}},
)
async def stream_import_inbox_events(
    request: Request,
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Pusht den Inbox-/Scan-Job-Status als Server-Sent Events.

    Der Client abonniert diesen Stream und braucht dann nicht mehr selbst zu
    pollen (Polling bleibt nur Fallback). Es werden nur tatsächliche Änderungen
    gesendet (Hash-Vergleich) plus gelegentliche Heartbeats.
    """
    owner_id = user.id
    token = _header_token(request) or ""
    claims = decode_access_token(token, token_secret()) if settings.auth_enabled else None
    expires_at = (claims or {}).get("exp", 0) if settings.auth_enabled else time.time() + 900

    async def event_stream():
        last_digest: str | None = None
        last_emit = time.monotonic()
        last_session_check = time.monotonic()
        # Stream sofort öffnen, damit der Browser die Verbindung als etabliert
        # ansieht, bevor die erste Inbox-Abfrage durch ist.
        yield ": connected\n\n"
        while True:
            if time.time() >= expires_at or await request.is_disconnected():
                break
            try:
                if time.monotonic() - last_session_check >= SSE_SESSION_CHECK_SECONDS:
                    if not await asyncio.to_thread(_stream_session_active, token, owner_id):
                        break
                    last_session_check = time.monotonic()
                payload = await _cached_inbox_payload(owner_id)
            except Exception:  # noqa: BLE001 - transienter DB-Fehler darf den Stream nicht abreißen
                logger.exception("inbox sse payload load failed owner_id=%s", owner_id)
                await asyncio.sleep(SSE_POLL_INTERVAL_SECONDS)
                continue
            payload_json = json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str)
            digest = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
            now = time.monotonic()
            if time.time() >= expires_at:
                break
            if digest != last_digest:
                last_digest = digest
                last_emit = now
                yield f"event: inbox\ndata: {payload_json}\n\n"
            elif now - last_emit >= SSE_HEARTBEAT_SECONDS:
                last_emit = now
                yield ": keepalive\n\n"
            await asyncio.sleep(SSE_POLL_INTERVAL_SECONDS if _inbox_busy(payload) else SSE_IDLE_INTERVAL_SECONDS)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "Connection": "keep-alive",
            # nginx/Caddy davon abhalten, den Stream zu puffern.
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/inbox/assign",
    response_model=ImportInboxAssignResponse,
    summary="Assign visible scanner inbox items to the current user",
    responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
def assign_import_inbox(
    payload: ImportInboxAssignRequest,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> ImportInboxAssignResponse:
    service = ImportInboxService(db, user.id)
    return service.assign_to_current_user(payload.item_ids)


@router.post(
    "/inbox/claim",
    response_model=ImportInboxClaimResponse,
    summary="Mark import inbox items as picked up by the web app",
    responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
def claim_import_inbox(
    payload: ImportInboxClaimRequest,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> ImportInboxClaimResponse:
    service = ImportInboxService(db, user.id)
    return service.claim(payload.item_ids)


@router.post(
    "/inbox/discard",
    response_model=ImportInboxDiscardResponse,
    summary="Discard import inbox items and delete staged source PDFs",
    responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
def discard_import_inbox(
    payload: ImportInboxDiscardRequest,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> ImportInboxDiscardResponse:
    service = ImportInboxService(db, user.id)
    return service.discard(payload.item_ids)


@router.post(
    "/inbox/source/{source_file_id}/pages/discard",
    response_model=ImportInboxDiscardPagesResponse,
    summary="Discard pages from an import inbox source PDF",
    responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
def discard_import_inbox_source_pages(
    source_file_id: uuid.UUID,
    payload: ImportInboxDiscardPagesRequest,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> ImportInboxDiscardPagesResponse:
    service = ImportInboxService(db, user.id)
    return service.discard_pages(source_file_id, payload.page_indices)


@router.get(
    "/source/{source_file_id}/file",
    response_class=FileResponse,
    summary="Download staged source PDF",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def get_import_source_file(
    source_file_id: str,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> FileResponse:
    service = ImportStagingService(db, user.id)
    source_path = service.get_source_pdf_path(source_file_id)
    return FileResponse(
        path=str(source_path),
        media_type="application/pdf",
        filename=f"{source_file_id}.pdf",
    )


@router.get(
    "/source/{source_file_id}/color-preview",
    response_class=Response,
    summary="Render staged page with selected color mode",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def get_import_source_color_preview(
    source_file_id: str,
    page_index: int = Query(ge=0),
    mode: str = Query("auto"),
    rotation: int = Query(0),
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> Response:
    if rotation not in {0, 90, 180, 270} or mode not in {"auto", "color", "grayscale", "bw"}:
        raise HTTPException(status_code=400, detail="Ungültiger Vorschau-Modus.")
    preview = ImportStagingService(db, user.id).render_source_page_color_preview(source_file_id, page_index, mode, rotation)
    if preview is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preview not found")
    return Response(content=preview, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get(
    "/source/{source_file_id}/preview",
    response_class=FileResponse,
    summary="Serve staged source quick preview",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def get_import_source_preview(
    source_file_id: str,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> FileResponse:
    service = ImportStagingService(db, user.id)
    preview_path = service.get_source_preview_path(source_file_id)
    if preview_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preview not found")
    return FileResponse(
        path=str(preview_path),
        media_type="image/png",
        filename=f"{source_file_id}.preview.png",
    )


@router.post(
    "/commit",
    response_model=ImportCommitResponse,
    summary="Commit staged import documents",
    responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
def commit_import_batch(
    payload: ImportCommitRequest,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> ImportCommitResponse:
    service = ImportStagingService(db, user.id)
    return service.commit(payload)


@router.delete("/source/{source_file_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Discard an owned draft source")
def discard_import_source(
    source_file_id: uuid.UUID,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> Response:
    service = ImportStagingService(db, user.id)
    # Check ownership first. Scanner inbox entries have their own discard flow,
    # which also updates the shared inbox and must not be bypassed here.
    service.get_source_pdf_path(str(source_file_id))
    from app.models.import_inbox import ImportInboxItem
    from sqlalchemy import select
    if db.scalar(select(ImportInboxItem.id).where(ImportInboxItem.source_file_id == source_file_id)) is not None:
        raise HTTPException(status_code=409, detail="Bitte Scannerquellen über den Importeingang verwerfen.")
    service.delete_source_file(str(source_file_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/source/{source_file_id}/analysis", summary="Read an existing source analysis without starting work")
def get_import_source_analysis(source_file_id: uuid.UUID,
    db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)) -> dict:
    service = ImportStagingService(db, user.id)
    service.get_source_pdf_path(str(source_file_id))
    return service.get_source_analysis_response(str(source_file_id)) or {"status": "pending_ocr", "suggestion": "", "meta": {}}


@router.post(
    "/stages/{stage_id}/suggest-title",
    response_model=StageTitleSuggestResponse,
    summary="Suggest a stage title for scan uploads",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def suggest_import_stage_title(
    stage_id: str,
    payload: StageTitleSuggestRequest,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> StageTitleSuggestResponse:
    service = ImportStagingService(db, user.id)
    result = service.suggest_stage_title(
        payload.sourceFileIds,
        page_scope=payload.pageScope,
        stage_id=stage_id,
        pages=payload.pages,
        document_revision=payload.documentRevision,
        force=payload.force,
        repeat_ocr=payload.repeatOcr,
    )
    return StageTitleSuggestResponse(
        suggestion=str(result.get("suggestion") or "").strip(),
        status=str(result.get("status") or "ready").strip() or "ready",
        pageScope=payload.pageScope,
        usedFallback=bool(result.get("used_fallback", result.get("usedFallback", False))),
        meta=dict(result.get("meta") or {}),
    )


class MailSettingsInput(BaseModel):
    login: str = Field(min_length=1, max_length=254, pattern=r"^[a-zA-Z0-9._+-]+(@[a-zA-Z0-9.-]+)?$")
    password: SecretStr = Field(min_length=1, max_length=128)


def _mail_account(db, owner):
    try:
        return mail_credentials.read_account(db, owner, settings.auth_secret_key.strip())
    except mail_credentials.MailSchemaMissing:
        raise HTTPException(503, "Mail-Inbox benötigt die Datenbankmigration 121.") from None
    except InvalidToken:
        raise HTTPException(409, "Bitte die Mail-Zugangsdaten erneut speichern.") from None


@router.get("/mail/settings")
def get_mail_settings(response: Response, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db, scope="function")):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        account = _mail_account(db, user.id)
    except HTTPException as error:
        if error.status_code != 409:
            raise
        return {"login": "", "managed": False, "reset": True}
    return {"login": account[0] if account else "", "managed": mail.configured(user.id)}


@router.put("/mail/settings")
def save_mail_settings(body: MailSettingsInput, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db, scope="function")):
    if mail.configured(user.id):
        raise HTTPException(409, "Die Mail-Inbox wird auf dem Server verwaltet.")
    secret = settings.auth_secret_key.strip()
    if not secret:
        raise HTTPException(503, "Zum Speichern muss auf dem Server AUTH_SECRET_KEY eingerichtet sein.")
    password = body.password.get_secret_value().strip()
    if not password or not password.isascii() or not password.isprintable():
        raise HTTPException(422, "Bitte das app-spezifische Passwort prüfen.")
    try:
        with mail.mailbox(body.login, password):
            pass
    except mail.LoginRejected:
        raise HTTPException(422, "iCloud hat die Anmeldung abgelehnt. Prüfe den Benutzernamen und das app-spezifische Passwort.") from None
    except Exception:
        raise HTTPException(502, "Der iCloud-Posteingang konnte nicht geöffnet werden. Prüfe die Serververbindung.") from None
    mail_credentials.save_account(db, user.id, secret, body.login, password)
    return Response(status_code=204)


@router.delete("/mail/settings")
def delete_mail_settings(user: User = Depends(get_current_user),
                         db: Session = Depends(get_db, scope="function")):
    if mail.configured(user.id):
        raise HTTPException(409, "Die Mail-Inbox wird auf dem Server verwaltet.")
    mail_credentials.remove_account(db, user.id)
    return Response(status_code=204)


class MailStateInput(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=500)
    ignored: bool | None = None
    last_uid: int | None = Field(default=None, ge=0, le=4294967295)


@router.post("/mail/state", status_code=204)
def update_mail_state(body: MailStateInput, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db, scope="function")):
    if (any(len(key) != 64 or key.strip("0123456789abcdef") for key in body.keys)
            or (body.last_uid is None) == (body.ignored is None)
            or (body.last_uid is not None and len(body.keys) != 1)):
        raise HTTPException(422, "Ungültiger Mailstatus.")
    if not mail_state.available(db):
        raise HTTPException(503, "Für den Mailstatus fehlt Datenbankmigration 122.")
    mail_state.update(db, user.id, body.keys, body.ignored, body.last_uid)
    return Response(status_code=204)


@router.get("/mail/news")
def mail_news(response: Response, user: User = Depends(get_current_user),
              db: Session = Depends(get_db, scope="function")):
    """Count open PDF attachments in messages that arrived after the last inbox visit."""
    response.headers["Cache-Control"] = "private, no-store"
    account = _mail_account(db, user.id)
    if not account:
        return {"configured": False, "attachments": 0, "mails": 0}
    if not mail_state.available(db):
        return {"configured": True, "attachments": 0, "mails": 0}
    found = []
    try:
        with mail.mailbox(*account) as (client, validity):
            for folder in ["INBOX", *(entry["folder"] for entry in mail.folders(client))]:
                current = validity if folder == "INBOX" else mail.select_folder(client, folder)
                cursor = mail_state.identity(account[0], folder, current)
                last = mail_state.cursors(db, user.id, [cursor]).get(cursor)
                if last is None:
                    continue
                items = mail.since(client, last)
                found += [(folder, item["uid"]) for item in
                          mail_state.fresh(db, user.id, account[0], folder, current, items)]
    except mail.LoginRejected:
        raise HTTPException(403, "iCloud hat die Anmeldung abgelehnt. Bitte aktualisiere das App-Passwort.") from None
    except SQLAlchemyError as exc:
        db.rollback()
        logger.warning("Mail news state unavailable: %s", type(exc).__name__)
        raise HTTPException(503, "Der lokale Mailstatus ist vorübergehend nicht verfügbar.") from None
    except Exception as exc:
        logger.warning("Mail news failed: %s", type(exc).__name__)
        raise HTTPException(502, "iCloud Mail konnte nicht gelesen werden.") from None
    return {"configured": True, "attachments": len(found), "mails": len(set(found))}


@router.get("/mail")
def mail_inbox(response: Response, folder: str = Query("INBOX", min_length=1, max_length=1024),
               key: str = Query("", max_length=64), before: int = Query(0, ge=0),
               validity: int = Query(0, ge=0), uid: int = Query(0, ge=0),
               part: str = Query("", max_length=128), user: User = Depends(get_current_user),
               db: Session = Depends(get_db, scope="function")):

    response.headers["Cache-Control"] = "private, no-store"
    account = _mail_account(db, user.id)
    if not account:
        return {"configured": False, "items": [], "before": None}
    try:
        with mail.mailbox(*account, folder=folder) as (client, current):
            if (before or uid) and validity != current:
                raise HTTPException(409, "Postfach geändert. Bitte neu laden.")
            if uid:
                if key != mail_state.identity(account[0], folder, current, uid, part):
                    raise HTTPException(409, "Postfach geändert. Bitte neu laden.")
                pdf = mail.download(client, uid, part)
            else:
                page = mail.browse(client, before)
                if folder == "INBOX" and not before:
                    page["folders"] = mail.folders(client)
    except HTTPException:
        raise
    except mail.LoginRejected:
        raise HTTPException(403, "iCloud hat die Anmeldung abgelehnt. Bitte aktualisiere das App-Passwort.") from None
    except (ValueError, LookupError) as exc:
        if uid:
            raise HTTPException(422, "Anhang nicht verfügbar, ungültig oder größer als 25 MiB.") from exc
        logger.warning("Mail listing invalid: %s", type(exc).__name__)
        raise HTTPException(502, "Die Nachrichten dieses Ordners konnten nicht ausgewertet werden.") from None
    except Exception as exc:
        logger.warning("Mail retrieval failed: %s", type(exc).__name__)
        raise HTTPException(502, "iCloud Mail konnte nicht gelesen werden. Bitte Verbindung und Anmeldung prüfen.") from None

    # A failed local status lookup must not discard a successful IMAP result.
    if uid:
        headers = {"Cache-Control": "private, no-store", "Content-Disposition": "attachment",
                   "Access-Control-Expose-Headers": "X-Archive-Document"}
        try:
            headers["X-Archive-Document"] = mail_state.remember(db, user.id, key, pdf) or ""
        except SQLAlchemyError as exc:
            db.rollback()
            logger.warning("Mail archive check unavailable: %s", type(exc).__name__)
        return Response(pdf, media_type="application/pdf", headers=headers)

    try:
        mail_state.annotate(db, user.id, account[0], folder, current, page)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.warning("Mail state unavailable: %s", type(exc).__name__)
        page["state_warning"] = "Der lokale Mailstatus ist vorübergehend nicht verfügbar."
        page["state_issue"] = "temporary"
    return {"validity": current, **page}
