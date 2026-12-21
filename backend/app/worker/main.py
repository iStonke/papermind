from app.services.background_activity import ActivityCancelled, tracked, checkpoint, claim_queued, execute as execute_activity
import json
import logging
import os
import re
import socket
import shutil
import tempfile
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.text import sanitize_text_for_db
from app.db.session import WorkerSessionLocal as SessionLocal
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_file import DocumentFile
from app.models.auth_session import AuthSession
from app.models.job import Job
from app.models.scanner import ScannerDevice, ScannerDeviceRecipient, ScannerScanJob
from app.models.tag import Tag
from app.models.user import User
from app.services.deduplication import DocumentDeduplicationService
from app.services.document_dates import apply_ocr_document_date_result, extract_document_date_candidates
from app.services.document_wiki import DocumentWikiService
from app.services.embeddings import EmbeddingService
from app.services.documents import DocumentService
from app.services.import_inbox import ImportInboxService
from app.services.import_staging import ImportStagingService
from app.services.import_timing import elapsed_ms, log_import_timing, now_perf
from app.services.job_queue import enqueue_document_job, has_active_document_job
from app.services.scanners import SCAN_ERROR_CANCELLED, SCAN_ERROR_FAILED, SCAN_ERROR_FILE_MISSING, ScannerService
from app.services.ai_classification import apply_ollama_classification
from app.services.document_types import (
    document_type_hint_map,
    document_type_names,
    load_active_document_type_vocab,
)
from app.services.ocr_pipeline import run_ocr_pipeline
from app.services.settings import SettingsService
from app.services.maintenance import write_activity
from app.services.note_audio_jobs import note_audio_jobs
from app.services.note_service import NoteService
from app.services.tts import merge_speech_audio, segment_speech_text
from app.services.speech_engines import speech_service as tts_service
from app.schemas.speech_options import SpeechOptions
from app.worker.document_dispatch import DocumentJobDispatcher
from app.worker.ocr_isolation import OCRAborted, OCRDeadlineExceeded, run_isolated
from app.services.tag_suggestions import (
    fallback_tag_candidates,
    is_blocked_tag_candidate,
    normalize_tag_key,
    normalize_tag_name,
    suggest_tags_with_ai,
)

settings = get_settings()

logger = logging.getLogger("papermind.worker")
logging.basicConfig(level=logging.INFO)

WORKER_ID = (
    os.environ.get("WORKER_ID", "").strip()
    or f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
)

AUTO_TAG_MAX_TAGS = 5
AUTO_TAG_MAX_TEXT_CHARS = 6000
BACKUP_CHECK_INTERVAL_SECONDS = 60
JOB_RECLAIM_INTERVAL_SECONDS = 30
SCANNER_CONFIG_SYNC_INTERVAL_SECONDS = 0.5
# Hängengebliebene Scan-Jobs auf Timeout setzen: häufig genug, dass die UI nicht
# ewig "Scanne..." zeigt, selten genug, um nicht jede Sekunde zu prüfen.
SCANNER_JOB_MAINTENANCE_INTERVAL_SECONDS = 30
# Aufräumen alter, abgeschlossener Scan-Jobs deutlich seltener (täglicher Takt).
SCANNER_JOB_CLEANUP_INTERVAL_SECONDS = 6 * 3600
# Speicherverbrauch des Worker-Prozesses periodisch loggen, damit ein langsames
# Leck im Dauerbetrieb sichtbar wird (unabhängig davon, ob `docker stats` RAM
# anzeigt - das hängt am Memory-Cgroup des Hosts).
WORKER_MEMORY_LOG_INTERVAL_SECONDS = 900
CGROUP_ROOT = Path("/sys/fs/cgroup")
# Ab diesem Anteil nicht zurückgebbaren Speichers am Container-Limit warnen.
MEMORY_PRESSURE_WARN_RATIO = 0.85
# „Stand der Dinge“ der Dossiers: Prüfung auf fällige Aktualisierungen; nach einem Fehler
# (z. B. Ollama nicht erreichbar) wird dasselbe Dossier erst später erneut versucht.
CASE_SUMMARY_CHECK_INTERVAL_SECONDS = 300
CASE_SUMMARY_RETRY_SECONDS = 6 * 3600
# Angeforderte Briefings („Jetzt auswerten“) starten ohne das lange Prüfintervall.
BRIEFING_REQUEST_CHECK_SECONDS = 5
# „Fakten entnehmen“: ohne offene Dokumente nur alle 5 Min. nachsehen.
WIKI_QUOTES_CHECK_INTERVAL_SECONDS = 300
WIKI_QUOTES_REQUEST_CHECK_SECONDS = 5
WIKI_QUOTES_RETRY_SECONDS = 6 * 3600
# Zustand der ereignisgetriebenen Läufe für den Reiter „Hintergrund“ abgleichen.
LANE_SNAPSHOT_INTERVAL_SECONDS = 60
# Geplante Läufe und „Jetzt ausführen“ prüfen (eine kleine Abfrage): ein Klick greift
# nach wenigen Sekunden, sobald Dokumentarbeit frei ist.
LANE_DUE_CHECK_SECONDS = 5
# Nach einem fehlgeschlagenen Haupt-Loop-Durchlauf (z. B. DB kurz weg) höchstens
# so lange warten, bevor der nächste Versuch startet.
MAIN_LOOP_ERROR_BACKOFF_MAX_SECONDS = 30.0
# Exit-Code, wenn der Wächter einen festhängenden Haupt-Loop beendet (EX_SOFTWARE).
MAIN_LOOP_STALL_EXIT_CODE = 70
SCANNER_CONFIG_FILENAME = ".papermind-scanner-config"
# Pro-Gerät-Config: "Seiten sofort senden" ist pro Scanner. Der Host liest die
# zu seinem device_key passende Datei; die legacy-Globaldatei bleibt Fallback.
SCANNER_CONFIG_FILE_PREFIX = ".papermind-scanner-config-"
SCANNER_STATUS_FILENAME = ".papermind-scanner-status"
SCANNER_LIVE_PREVIEW_FILENAME = ".papermind-scanner-live-preview.png"
SCANNER_LIVE_PREVIEW_STATUS_FILENAME = ".papermind-scanner-live-preview.status"
SCANNER_LIVE_PREVIEW_STORAGE_DIR = ".scanner-live-previews"
SCANNER_INVENTORY_FILENAME = ".papermind-scanner-devices"
SCANNER_COMMAND_FILE_PREFIX = ".papermind-scan-command-"
IMPORT_INBOX_FAST_STABLE_CHECK_SECONDS = 0.05
IMPORT_INBOX_PREVIEW_SUFFIX = ".preview.png"
IMPORT_INBOX_PROCESSED_DIR = ".papermind-processed"
IMPORT_INBOX_PROCESSING_DIR = ".papermind-processing"
IMPORT_INBOX_FAILED_DIR = ".papermind-failed"
IMPORT_INBOX_OWNER_USERNAME = os.environ.get("IMPORT_INBOX_OWNER_USERNAME", "").strip()
IMPORT_INBOX_SCANNER_DEVICE_KEY = os.environ.get("IMPORT_INBOX_SCANNER_DEVICE_KEY", "flatbed-pi").strip()
IMPORT_INBOX_SCANNER_DEVICE_NAME = os.environ.get(
    "IMPORT_INBOX_SCANNER_DEVICE_NAME",
    "Canon LiDE 400 am Pi",
).strip()
def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _storage_root() -> Path:
    return Path(settings.storage_path).resolve()


def _resolve_storage_path(file_key: str) -> Path:
    root = _storage_root()
    target = (root / file_key).resolve()
    if root != target and root not in target.parents:
        raise ValueError("Invalid storage key")
    return target


def _truncate_error(message: str, max_length: int = 3500) -> str:
    if len(message) <= max_length:
        return message
    return f"{message[:max_length]}..."


def _find_document_file(document: Document, role: str) -> DocumentFile | None:
    for file_record in document.files:
        if file_record.role == role:
            return file_record
    return None


def _load_runtime_settings(db) -> dict:
    settings_payload = SettingsService(db).get_settings().model_dump(mode="json")
    return settings_payload


def _cleanup_expired_trash(begin=lambda: None) -> dict | None:
    """Abgelaufene Papierkorb-Einträge entfernen; None = abgeschaltet („nie leeren“)."""
    with SessionLocal() as db:
        runtime_settings = SettingsService(db).get_settings()
        retention_days = int(runtime_settings.documents.trash_retention_days)
        if retention_days <= 0:
            return None
        begin()
        deleted_count = DocumentService(db).purge_expired_trash(retention_days)
        deleted_note_count = NoteService(db).purge_expired_trash(retention_days)
        if deleted_count or deleted_note_count:
            logger.info(
                "trash retention cleanup completed documents=%s notes=%s",
                deleted_count, deleted_note_count,
            )
    return {"documents": int(deleted_count or 0), "notes": int(deleted_note_count or 0)}


def _import_inbox_drop_root() -> Path | None:
    raw_path = str(settings.import_inbox_drop_path or "").strip()
    if not raw_path:
        return None
    return Path(raw_path).resolve()


def _import_inbox_subdir(name: str) -> Path | None:
    root = _import_inbox_drop_root()
    if root is None:
        return None
    return (root / name).resolve()


def _scanner_live_preview_targets(scanner_id: uuid.UUID) -> tuple[Path, Path]:
    directory = _storage_root() / SCANNER_LIVE_PREVIEW_STORAGE_DIR
    return directory / f"{scanner_id}.png", directory / f"{scanner_id}.json"


def _sync_scanner_live_preview(root: Path, scanner_id: uuid.UUID, *, active: bool) -> None:
    """Spiegelt die atomare Host-Vorschau in den gemeinsamen Dokumentenspeicher.

    Nur der Worker sieht ``scan-inbox``; Backend und Worker teilen dagegen den
    Storage-Volume. Das Backend kann das Bild dort authentifiziert ausliefern,
    ohne den kompletten Host-Drop-Ordner in den Web-Container einzuhängen.
    """
    target_preview, target_meta = _scanner_live_preview_targets(scanner_id)
    if not active:
        target_preview.unlink(missing_ok=True)
        target_meta.unlink(missing_ok=True)
        return

    source_preview = root / SCANNER_LIVE_PREVIEW_FILENAME
    source_status = root / SCANNER_LIVE_PREVIEW_STATUS_FILENAME
    if not source_preview.is_file() or not source_status.is_file():
        return
    try:
        values = {}
        for line in source_status.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator:
                values[key.strip()] = value.strip()
        revision = max(1, int(values.get("REVISION", "1")))
        progress = max(0, min(100, int(values.get("PROGRESS", "0"))))
        current_revision = None
        if target_meta.is_file():
            current_revision = int(json.loads(target_meta.read_text(encoding="utf-8")).get("revision", 0))
        if current_revision == revision and target_preview.is_file():
            return

        target_preview.parent.mkdir(parents=True, exist_ok=True)
        preview_temp = target_preview.with_suffix(".png.incoming")
        meta_temp = target_meta.with_suffix(".json.incoming")
        shutil.copyfile(source_preview, preview_temp)
        preview_temp.replace(target_preview)
        meta_temp.write_text(
            json.dumps({"progress": progress, "revision": revision}, separators=(",", ":")),
            encoding="utf-8",
        )
        meta_temp.replace(target_meta)
    except (OSError, ValueError, json.JSONDecodeError):
        logger.warning("scanner live preview sync failed scanner_id=%s", scanner_id)


# Der Host bettet die Backend-Job-ID als ``__pmjob-<uuid>`` in den PDF-Dateinamen
# ein (papermind-scan.sh). Hier wird sie wieder herausgelöst, damit der Scan exakt
# diesem Job zugeordnet werden kann - und für die Anzeige aus dem Namen entfernt.
SCANNER_JOB_FILENAME_MARKER = re.compile(r"__pmjob-([0-9a-fA-F-]{36})")
SCANNER_DEVICE_FILENAME_MARKER = re.compile(r"__pmdev-([0-9a-fA-F]{24})")


def _extract_scan_job_id(filename: str) -> tuple[str, uuid.UUID | None]:
    """Trennt eine eingebettete Job-ID vom Anzeigenamen.

    Gibt (bereinigter_name, job_id|None) zurück. Ein nicht parsebarer Marker
    wird einfach entfernt und ignoriert (keine Zuordnung)."""
    raw = str(filename or "")
    match = SCANNER_JOB_FILENAME_MARKER.search(raw)
    if not match:
        # Kein Marker: Dateiname unverändert lassen (SMB-Drops o. Ä. dürfen ihre
        # Originalnamen behalten, inkl. " - "-Trenner).
        return (raw or "Scan.pdf"), None
    job_id: uuid.UUID | None = None
    try:
        job_id = uuid.UUID(match.group(1))
    except (ValueError, TypeError):
        job_id = None
    # Nur den Marker-Bereich aufräumen: Marker entfernen und die dadurch
    # entstehende doppelte Trennzeichenlücke glätten.
    stem = SCANNER_JOB_FILENAME_MARKER.sub("", raw)
    cleaned = re.sub(r"[ _-]{2,}", "-", stem).strip(" _-")
    return (cleaned or "Scan.pdf"), job_id


def _extract_scanner_device_key(filename: str) -> tuple[str, str | None]:
    """Entfernt den vom Host eingebetteten Geräte-Hash aus einem Scannamen."""
    raw = str(filename or "")
    match = SCANNER_DEVICE_FILENAME_MARKER.search(raw)
    if not match:
        return (raw or "Scan.pdf"), None
    device_key = f"sane-{match.group(1).lower()}"
    stem = SCANNER_DEVICE_FILENAME_MARKER.sub("", raw)
    cleaned = re.sub(r"[ _-]{2,}", "-", stem).strip(" _-")
    return (cleaned or "Scan.pdf"), device_key


def _safe_drop_filename(filename: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._ -]+", "_", str(filename or "").strip()).strip(" .")
    return normalized or "Scan.pdf"


def _move_drop_file(source_path: Path, destination_dir: Path, *, prefix: str = "") -> Path:
    destination_dir.mkdir(parents=True, exist_ok=True)
    safe_name = _safe_drop_filename(source_path.name)
    destination = (destination_dir / f"{prefix}{safe_name}").resolve()
    if destination.exists():
        stem = destination.stem
        suffix = destination.suffix
        destination = destination.with_name(f"{stem}-{uuid.uuid4().hex[:8]}{suffix}")
    os.replace(source_path, destination)
    return destination


def _claim_next_import_inbox_pdf() -> tuple[Path, str, Path | None] | None:
    root = _import_inbox_drop_root()
    processing_dir = _import_inbox_subdir(IMPORT_INBOX_PROCESSING_DIR)
    if root is None or processing_dir is None:
        return None
    root.mkdir(parents=True, exist_ok=True)
    processing_dir.mkdir(parents=True, exist_ok=True)

    now = time.time()
    stable_seconds = max(1, int(settings.import_inbox_file_stable_seconds))
    candidates = sorted(
        path
        for path in root.iterdir()
        if path.is_file() and not path.name.startswith(".") and path.suffix.lower() == ".pdf"
    )

    pending: list[tuple[Path, int]] = []
    for source_path in candidates:
        try:
            stat = source_path.stat()
        except OSError:
            continue
        if stat.st_size <= 0:
            continue
        if now - stat.st_mtime >= stable_seconds:
            claimed = _claim_drop_file(source_path, processing_dir)
            if claimed is not None:
                return claimed
            continue
        pending.append((source_path, stat.st_size))

    if not pending:
        return None

    # Schnellpfad für Dateien, die jünger als stable_seconds sind (typisch
    # der Scanner-Drop per atomarem mv, schon beim Erscheinen vollständig):
    # Größe zweimal kurz hintereinander prüfen statt blind stable_seconds
    # abzuwarten. Ändert sie sich nicht, ist die Datei fertig. Ein noch
    # laufender SMB-Kopiervorgang wächst dagegen weiter, fällt einfach durch
    # und wird beim nächsten Aufruf wie bisher über die mtime-Wartezeit oben
    # geclaimt - kein Risiko für den Netzwerk-Copy-Fall.
    time.sleep(IMPORT_INBOX_FAST_STABLE_CHECK_SECONDS)
    for source_path, initial_size in pending:
        try:
            stat = source_path.stat()
        except OSError:
            continue
        if stat.st_size <= 0 or stat.st_size != initial_size:
            continue
        claimed = _claim_drop_file(source_path, processing_dir)
        if claimed is not None:
            return claimed
    return None


def _claim_drop_file(source_path: Path, processing_dir: Path) -> tuple[Path, str, Path | None] | None:
    original_name = source_path.name
    preview_source_path = source_path.with_name(f"{source_path.name}{IMPORT_INBOX_PREVIEW_SUFFIX}")
    try:
        claimed_path = _move_drop_file(source_path, processing_dir, prefix=f"{uuid.uuid4().hex}-")
    except OSError:
        return None
    claimed_preview_path = None
    if preview_source_path.exists():
        preview_target_path = claimed_path.with_name(f"{claimed_path.name}{IMPORT_INBOX_PREVIEW_SUFFIX}")
        try:
            os.replace(preview_source_path, preview_target_path)
            claimed_preview_path = preview_target_path
        except OSError:
            claimed_preview_path = None
    return claimed_path, original_name, claimed_preview_path


def _default_owner_id(db) -> uuid.UUID | None:
    """Eigentümer für eingeworfene Inbox-Dateien.

    Scanner/SMB-Drops haben keinen Request-Kontext. Wenn konfiguriert, gewinnt
    IMPORT_INBOX_OWNER_USERNAME. Sonst nimm den zuletzt aktiv genutzten
    Admin-Account und falle für frische Installationen auf den ältesten aktiven
    Admin zurück.
    """
    if IMPORT_INBOX_OWNER_USERNAME:
        configured_owner = db.execute(
            select(User.id)
            .where(User.is_active.is_(True))
            .where(
                or_(
                    func.lower(User.username) == IMPORT_INBOX_OWNER_USERNAME.lower(),
                    func.lower(User.email) == IMPORT_INBOX_OWNER_USERNAME.lower(),
                )
            )
            .order_by(User.is_admin.desc(), User.created_at.asc())
            .limit(1)
        ).scalar()
        if configured_owner is not None:
            return configured_owner
        logger.warning("configured import inbox owner not found username=%s", IMPORT_INBOX_OWNER_USERNAME)

    active_admin = db.execute(
        select(User.id)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(User.is_admin.is_(True), User.is_active.is_(True))
        .where(AuthSession.revoked_at.is_(None))
        .where(AuthSession.expires_at > _now_utc())
        .order_by(AuthSession.last_used_at.desc(), AuthSession.created_at.desc())
        .limit(1)
    ).scalar()
    if active_admin is not None:
        return active_admin

    return db.execute(
        select(User.id)
        .where(User.is_admin.is_(True), User.is_active.is_(True))
        .order_by(User.created_at.asc())
        .limit(1)
    ).scalar()


def _initial_scanner_recipient_id(db) -> uuid.UUID | None:
    if IMPORT_INBOX_OWNER_USERNAME:
        configured_owner = db.execute(
            select(User.id)
            .where(User.is_active.is_(True))
            .where(
                or_(
                    func.lower(User.username) == IMPORT_INBOX_OWNER_USERNAME.lower(),
                    func.lower(User.email) == IMPORT_INBOX_OWNER_USERNAME.lower(),
                )
            )
            .order_by(User.is_admin.desc(), User.created_at.asc())
            .limit(1)
        ).scalar()
        if configured_owner is not None:
            return configured_owner
        logger.warning("configured scanner recipient not found username=%s", IMPORT_INBOX_OWNER_USERNAME)

    return db.execute(
        select(User.id)
        .where(User.is_admin.is_(True), User.is_active.is_(True))
        .order_by(User.created_at.asc())
        .limit(1)
    ).scalar()


def _scanner_analysis_owner_id(db, scanner_device_id: uuid.UUID | None) -> uuid.UUID | None:
    if scanner_device_id is None:
        return None
    return db.execute(
        select(ScannerDeviceRecipient.user_id)
        .where(ScannerDeviceRecipient.scanner_device_id == scanner_device_id)
        .order_by(ScannerDeviceRecipient.created_at.asc())
        .limit(1)
    ).scalar()


@tracked("preanalysis", "Importanalyse")
@write_activity()
def _preanalyze_import_sources(source_file_ids: list[str], owner_id: uuid.UUID | None) -> None:
    if not source_file_ids:
        return
    started = now_perf()
    try:
        with SessionLocal() as db:
            service = ImportStagingService(db, owner_id)
            for source_file_id in source_file_ids:
                checkpoint()
                try:
                    service.preanalyze_source(source_file_id, page_scope="first_page")
                except Exception as exc:  # pragma: no cover - one bad scan must not block the batch
                    logger.warning("import source preanalysis failed source_file_id=%s err=%s", source_file_id, exc)
                finally:
                    service.clear_source_preanalysis_pending(source_file_id)
        log_import_timing(
            "preanalysis_batch_done",
            source_file_ids=source_file_ids,
            owner_id=owner_id,
            count=len(source_file_ids),
            duration_ms=elapsed_ms(started),
        )
    except ActivityCancelled:
        service = ImportStagingService(None, owner_id)
        for source_file_id in source_file_ids:
            service.clear_source_preanalysis_pending(source_file_id)
        raise
    except Exception as exc:  # pragma: no cover - best effort background speed-up
        logger.exception("import inbox preanalysis failed owner_id=%s err=%s", owner_id, exc)
        log_import_timing(
            "preanalysis_batch_failed",
            source_file_ids=source_file_ids,
            owner_id=owner_id,
            count=len(source_file_ids),
            duration_ms=elapsed_ms(started),
        )


@tracked("cleanup", "Scanaufbereitung")
@write_activity()
def _enhance_scanner_import_sources(source_file_ids: list[str], owner_id: uuid.UUID | None) -> None:
    if not source_file_ids:
        return
    started = now_perf()
    try:
        with SessionLocal() as db:
            service = ImportStagingService(db, owner_id)
            # Erst die ganze Charge als wartend markieren, damit im Importfenster
            # sofort auf allen Karten der Spinner steht - nicht erst, wenn die
            # jeweilige Seite an der Reihe ist.
            if not service.mark_scan_cleanup_pending(source_file_ids):
                return
            for source_file_id in source_file_ids:
                checkpoint()
                service.enhance_source_scan(source_file_id)
        log_import_timing(
            "scan_cleanup_batch_done",
            source_file_ids=source_file_ids,
            owner_id=owner_id,
            count=len(source_file_ids),
            duration_ms=elapsed_ms(started),
        )
    except ActivityCancelled:
        service = ImportStagingService(None, owner_id)
        for source_file_id in source_file_ids:
            pending = service._read_source_scan_cleanup(source_file_id) or {}
            if pending.get("status") in {"pending", "running"}:
                service._write_source_scan_cleanup(source_file_id, status="failed", mode=pending.get("mode", ""), message="Vom Nutzer beendet")
        raise
    except Exception as exc:  # pragma: no cover - Rohscan bleibt weiter importierbar
        logger.exception("scanner import source cleanup failed owner_id=%s err=%s", owner_id, exc)
        log_import_timing(
            "scan_cleanup_batch_failed",
            source_file_ids=source_file_ids,
            owner_id=owner_id,
            count=len(source_file_ids),
            duration_ms=elapsed_ms(started),
        )


# Schwere Nachbearbeitung eines Import-Drops läuft außerhalb des seriellen
# Haupt-Loops, damit ein frischer Scan sofort ingestet wird. Bewusst ZWEI
# getrennte Spuren:
#   - Bereinigungs-Spur: schnell (~13 s, lokale cv2-Arbeit), für den Nutzer
#     sichtbar (Thumbnail wird weiß). Muss zuverlässig mithalten.
#   - Voranalyse-Spur: langsam (OCR-lite + LLM, überwiegend Netz-Wartezeit auf
#     den Ollama-Host), unkritisch für die Anzeige.
# In einer gemeinsamen Warteschlange würde die langsame Analyse einer Seite die
# Bereinigung aller folgenden Seiten blockieren – nach wenigen Scans liefe die
# Bereinigung faktisch nicht mehr. Getrennte Spuren halten die Bereinigung
# aktuell, während die Analyse in ihrem eigenen Tempo nachzieht.
_cleanup_executor: ThreadPoolExecutor | None = None
_preanalysis_executor: ThreadPoolExecutor | None = None
_backup_executor: ThreadPoolExecutor | None = None
_backup_future: Future | None = None
_worker_health_last_at = 0.0
_main_loop_tick = time.monotonic()
_last_oom_kills: int | None = None


def _touch_worker_health(*, state: str, job_id: uuid.UUID | None = None, force: bool = False) -> None:
    """Schreibt einen atomaren, containerlokalen Prozess-Heartbeat."""
    global _worker_health_last_at
    now = time.time()
    if not force and now - _worker_health_last_at < settings.worker_health_interval_seconds:
        return

    target = Path(settings.worker_health_path)
    payload = {
        "updated_at": now,
        "worker_id": WORKER_ID,
        "state": state,
        "job_id": str(job_id) if job_id is not None else None,
    }
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        temporary.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        os.replace(temporary, target)
        _worker_health_last_at = now
    except OSError as exc:
        logger.warning("worker health heartbeat write failed path=%s error=%s", target, exc)


def _submit_scheduled_backup(admission) -> bool:
    """Startet höchstens ein geplantes Backup außerhalb des OCR-Worker-Loops."""
    global _backup_executor, _backup_future
    if _backup_future is not None and not _backup_future.done():
        return False
    if _backup_executor is None:
        _backup_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scheduled-backup")

    from app.services.backup import run_backup_in_background

    future = _backup_executor.submit(run_backup_in_background, admission, kind="scheduled")
    _backup_future = future

    def _log_completion(completed: Future) -> None:
        try:
            completed.result()
        except Exception:  # pragma: no cover - defensive worker boundary
            logger.exception("scheduled backup worker crashed")

    future.add_done_callback(_log_completion)
    return True


def _submit_restarted_backup(loop) -> None:
    from app.services.backup import BackupBusy, BackupService, run_backup_in_background

    previous = loop.controlled_futures.get("backup")
    if _backup_executor is None or (previous is not None and not previous.done()):
        return

    admission = None

    def reserve_backup():
        nonlocal admission
        admission = BackupService.acquire_operation()

    item = None
    try:
        item = claim_queued(["backup"], before_claim=reserve_backup)
        if item is not None:
            loop.controlled_futures["backup"] = _backup_executor.submit(
                run_backup_in_background, admission, item=item,
            )
            admission = None
    except BackupBusy:
        return
    except BaseException:
        if item is not None:
            from app.services.background_activity import recover_interrupted
            recover_interrupted(["backup"])
        raise
    finally:
        if admission is not None:
            admission.close()


def _queue_preanalysis(source_file_ids: list[str], owner_id: uuid.UUID | None) -> None:
    executor = _preanalysis_executor
    if executor is None:
        _preanalyze_import_sources(source_file_ids, owner_id)
        return
    executor.submit(_preanalyze_import_sources, source_file_ids, owner_id)


@write_activity()
def _run_cleanup_stage(
    source_file_ids: list[str],
    owner_id: uuid.UUID | None,
    scanner_device_id: uuid.UUID | None,
) -> None:
    # Erst die schnelle, sichtbare Bereinigung …
    if scanner_device_id is not None:
        _enhance_scanner_import_sources(source_file_ids, owner_id)
    # … dann die langsame Voranalyse in die eigene Spur geben, damit sie die
    # Bereinigung der nächsten Seite nicht aufhält.
    _queue_preanalysis(source_file_ids, owner_id)


@write_activity()
def _run_post_ingest_work(
    source_file_ids: list[str],
    owner_id: uuid.UUID | None,
    scanner_device_id: uuid.UUID | None,
) -> None:
    # Inline-Variante ohne Executoren (Direktaufruf/Test): dieselbe Reihenfolge,
    # nur ohne Spur-Trennung.
    if scanner_device_id is not None:
        _enhance_scanner_import_sources(source_file_ids, owner_id)
    _preanalyze_import_sources(source_file_ids, owner_id)


def _submit_post_ingest_work(
    source_file_ids: list[str],
    owner_id: uuid.UUID | None,
    scanner_device_id: uuid.UUID | None,
) -> None:
    if not source_file_ids:
        return
    # Mark immediately, before the cleanup executor gets CPU time. The dialog
    # can therefore poll the worker result instead of launching duplicate OCR.
    try:
        ImportStagingService(None, owner_id).mark_source_preanalysis_pending(source_file_ids)
    except Exception as exc:  # pragma: no cover - optimization marker only
        logger.warning("could not mark import preanalysis pending owner_id=%s err=%s", owner_id, exc)
    if _cleanup_executor is None:
        # Kein Hintergrund-Executor aktiv (z. B. Direktaufruf im Test): inline
        # ausführen, damit sich das Verhalten außerhalb des Workers nicht ändert.
        _run_post_ingest_work(source_file_ids, owner_id, scanner_device_id)
        return
    _cleanup_executor.submit(_run_cleanup_stage, source_file_ids, owner_id, scanner_device_id)


_scanner_inventory_mtime_ns: int | None = None


def _parse_scanner_inventory(content: str) -> list[tuple[str, str]]:
    """Parst das tab-getrennte, vom Host erzeugte SANE-Geräteinventar."""
    devices: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_line in str(content or "").splitlines():
        uri, separator, raw_name = raw_line.partition("\t")
        uri = uri.strip()
        name = " ".join(raw_name.split()).strip() if separator else ""
        if (
            not separator
            or not uri
            or len(uri) > 500
            or any(char.isspace() for char in uri)
            or uri in seen
        ):
            continue
        seen.add(uri)
        devices.append((uri, (name or uri)[:200]))
    return devices


def _sync_scanner_discovery() -> None:
    """Übernimmt eine neue Geräteübersicht aus dem Host-Austauschordner."""
    global _scanner_inventory_mtime_ns
    root = _import_inbox_drop_root()
    if root is None:
        return
    inventory_path = root / SCANNER_INVENTORY_FILENAME
    try:
        stat = inventory_path.stat()
        if _scanner_inventory_mtime_ns == stat.st_mtime_ns:
            return
        content = inventory_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return
    except OSError:
        logger.warning("scanner inventory read failed path=%s", inventory_path)
        return

    devices = _parse_scanner_inventory(content)
    with SessionLocal() as db:
        ScannerService(db).sync_discovered_devices(
            devices,
            legacy_device_key=IMPORT_INBOX_SCANNER_DEVICE_KEY,
        )
    _scanner_inventory_mtime_ns = stat.st_mtime_ns


def _write_scanner_config_file(path: Path, live_mode: bool) -> None:
    content = f"LIVE_PAGE_MODE={'true' if live_mode else 'false'}\n"
    try:
        if not path.exists() or path.read_text() != content:
            path.write_text(content)
    except OSError:
        logger.warning("scanner config sync failed path=%s", path)


def _sync_scanner_live_mode_config() -> None:
    """Spiegelt die pro-Scanner-Einstellung ``live_page_mode`` in lokale Dateien.

    „Seiten sofort senden" ist pro Scanner konfiguriert. Die Host-Skripte
    (papermind-scan.sh) laufen außerhalb der Container und haben keine
    Backend-Session - sie lesen stattdessen die zu ihrem device_key passende
    Datei ``.papermind-scanner-config-<device_key>`` aus dem gemounteten
    scan-inbox-Verzeichnis. Die legacy-Globaldatei ``.papermind-scanner-config``
    wird weiter geschrieben (Wert des legacy-Einzelscanners) als Fallback für
    Hosts ohne bekannten device_key.
    """
    root = _import_inbox_drop_root()
    if root is None:
        return
    with SessionLocal() as db:
        scanners = list(
            db.scalars(
                select(ScannerDevice)
                .where(ScannerDevice.configured.is_(True))
                .where(ScannerDevice.enabled.is_(True))
            ).all()
        )
        modes = {scanner.device_key: bool(scanner.live_page_mode) for scanner in scanners}

    expected: set[str] = set()
    legacy_mode = False
    for device_key, live_mode in modes.items():
        if not device_key:
            continue
        filename = f"{SCANNER_CONFIG_FILE_PREFIX}{device_key}"
        expected.add(filename)
        _write_scanner_config_file(root / filename, live_mode)
        if device_key == IMPORT_INBOX_SCANNER_DEVICE_KEY:
            legacy_mode = live_mode

    # Globaldatei als Fallback (legacy-Einzelscanner-Modus, sonst aus).
    _write_scanner_config_file(root / SCANNER_CONFIG_FILENAME, legacy_mode)

    # Verwaiste Pro-Gerät-Dateien entfernen (Scanner entfernt/deaktiviert).
    try:
        for path in root.glob(f"{SCANNER_CONFIG_FILE_PREFIX}*"):
            if path.name not in expected:
                path.unlink(missing_ok=True)
    except OSError:
        logger.warning("scanner config cleanup failed root=%s", root)


def _sync_scanner_scan_status() -> None:
    """Liest den vom Host geschriebenen Scan-Status (umgekehrte Richtung zu
    _sync_scanner_live_mode_config) und spiegelt ihn in scanner_devices, damit
    das Importfenster anzeigen kann, dass aktuell gescannt wird.
    """
    root = _import_inbox_drop_root()
    if root is None:
        return
    status_path = root / SCANNER_STATUS_FILENAME
    started_at = None
    device_key = ""
    device_uri = ""
    try:
        if status_path.exists():
            content = status_path.read_text()
            key_match = re.search(r"^DEVICE_KEY=([^\r\n]+)$", content, re.MULTILINE)
            uri_match = re.search(r"^DEVICE_URI=([^\r\n]+)$", content, re.MULTILINE)
            device_key = key_match.group(1).strip() if key_match else ""
            device_uri = uri_match.group(1).strip() if uri_match else ""
            if "SCANNING=true" in content:
                match = re.search(r"STARTED_AT=(\d+)", content)
                if match:
                    started_at = datetime.fromtimestamp(int(match.group(1)), tz=timezone.utc)
    except OSError:
        logger.warning("scanner status read failed path=%s", status_path)
        return
    with SessionLocal() as db:
        service = ScannerService(db)
        scanner = service.get_by_key(device_key) if device_key else None
        if scanner is None and device_uri:
            scanner = service.get_by_connection_uri(device_uri)
        if scanner is None and IMPORT_INBOX_SCANNER_DEVICE_KEY:
            scanner = service.get_by_key(IMPORT_INBOX_SCANNER_DEVICE_KEY)
            if scanner is None:
                scanner = service.get_or_create_for_worker(
                    IMPORT_INBOX_SCANNER_DEVICE_KEY,
                    name=IMPORT_INBOX_SCANNER_DEVICE_NAME,
                )
        if scanner is not None:
            service.set_scanning_state(scanner.device_key, started_at)
            _sync_scanner_live_preview(root, scanner.id, active=started_at is not None)


def _drain_scanner_scan_commands() -> None:
    """Schreibt UI-eingereihte Scan-Befehle als Dateien in scan-inbox.

    Gegenstück zum Host-Poller (papermind-scan-watch.sh), der diese Dateien im
    Poll-Loop konsumiert und ``papermind-scan.sh page|finish`` ausführt - also
    bitgleich zum Hardware-Tastendruck. Eindeutige, fortlaufende Dateinamen,
    damit eine "page, page, finish"-Folge nicht überschrieben wird.
    """
    root = _import_inbox_drop_root()
    if root is None:
        return
    dispatches: list[tuple[str, uuid.UUID | None, str, str]] = []
    with SessionLocal() as db:
        service = ScannerService(db)
        scanners = list(
            db.scalars(
                select(ScannerDevice)
                .where(ScannerDevice.configured.is_(True))
                .where(ScannerDevice.enabled.is_(True))
                .order_by(ScannerDevice.created_at.asc())
            ).all()
        )
        for scanner in scanners:
            for command, scan_job_id in service.claim_pending_scan_commands(scanner.id):
                dispatches.append(
                    (command, scan_job_id, scanner.connection_uri or "", scanner.device_key)
                )
    for command, scan_job_id, connection_uri, device_key in dispatches:
        if command == "cancel":
            target = root / ".papermind-scan-cancel"
            temp = root / ".papermind-scan-cancel.part"
            try:
                # Die Job-ID bindet das Signal an genau diesen Scan (siehe papermind-scan.sh).
                temp.write_text(f"cancel\t{scan_job_id or ''}\n")
                temp.rename(target)
                logger.info("scanner cancel signal dispatched")
            except OSError:
                logger.warning("scanner cancel signal write failed")
            continue
        # Monotone, kollisionsfreie Sequenz aus ns-Zeitstempel; der Host sortiert
        # die Dateien lexikografisch und führt sie damit in FIFO-Reihenfolge aus.
        seq = time.time_ns()
        target = root / f"{SCANNER_COMMAND_FILE_PREFIX}{seq}"
        tmp = root / f".{SCANNER_COMMAND_FILE_PREFIX}{seq}.part"
        # Tab-getrennt: command, job_id, SANE-Adresse und stabile Gerätekennung.
        # Adresse und Kennung stammen ausschließlich aus der Host-Discovery.
        job_field = str(scan_job_id) if scan_job_id else ""
        try:
            tmp.write_text(f"{command}\t{job_field}\t{connection_uri}\t{device_key}\n")
            tmp.rename(target)  # atomar: Host sieht nie eine halbfertige Datei
            logger.info(
                "scanner scan command dispatched command=%s job_id=%s device_key=%s file=%s",
                command,
                job_field or "-",
                device_key,
                target.name,
            )
        except OSError:
            logger.warning("scanner scan command write failed command=%s", command)


SCANNER_RESULT_FILE_PREFIX = ".papermind-scan-result-"
SCANNER_RESULT_MESSAGES = {
    "cancelled": (SCAN_ERROR_CANCELLED, "Scan wurde abgebrochen."),
    "failed": (SCAN_ERROR_FAILED, "Der Scanner hat den Scan nicht abgeschlossen."),
}


def _collect_scanner_scan_results() -> None:
    """Abbruch und Fehler eines UI-Scans vom Host übernehmen.

    Der Host meldet nur erfolglose Läufe (``.papermind-scan-result-<job_id>``);
    ohne diese Meldung bliebe der Job bis zum Timeout "wird verarbeitet" und
    die Oberfläche zeigte weiter einen wartenden Scan."""
    root = _import_inbox_drop_root()
    if root is None:
        return
    results: list[tuple[Path, uuid.UUID | None, str]] = []
    for path in sorted(root.glob(f"{SCANNER_RESULT_FILE_PREFIX}*"))[:50]:
        if path.name.endswith(".part") or path.is_symlink() or not path.is_file():
            continue
        try:
            job_id = uuid.UUID(path.name[len(SCANNER_RESULT_FILE_PREFIX):])
        except ValueError:
            job_id = None
        try:
            outcome = path.read_text(encoding="utf-8", errors="replace")[:32].strip()
        except OSError:
            continue
        results.append((path, job_id, outcome))
    if not results:
        return
    with SessionLocal() as db:
        service = ScannerService(db)
        for _path, job_id, outcome in results:
            if job_id is None or outcome not in SCANNER_RESULT_MESSAGES:
                continue
            error_kind, message = SCANNER_RESULT_MESSAGES[outcome]
            # Nur ein noch aktiver Job wird beendet (ein abgebrochener ist es schon).
            if service.fail_scan_job(job_id=job_id, error_kind=error_kind, message=message) is not None:
                logger.info("scanner scan job finished by host outcome=%s job_id=%s", outcome, job_id)
        db.commit()
    for path, _job_id, _outcome in results:
        try:
            path.unlink()
        except OSError:
            logger.warning("scanner result file could not be removed file=%s", path.name)


def _expire_stale_scanner_jobs() -> None:
    """Hängengebliebene aktive Scan-Jobs auf error/timeout setzen."""
    try:
        with SessionLocal() as db:
            expired = ScannerService(db).expire_stale_scan_jobs()
        if expired:
            logger.info("scanner scan jobs expired as timeout count=%s", expired)
    except Exception as exc:  # pragma: no cover - defensive runtime maintenance
        logger.exception("scanner job timeout sweep failed err=%s", exc)


def _cleanup_old_scanner_jobs() -> None:
    """Abgeschlossene Scan-Jobs (ready/error) nach Ablauf der Frist löschen."""
    try:
        with SessionLocal() as db:
            removed = ScannerService(db).cleanup_old_scan_jobs()
        if removed:
            logger.info("scanner scan jobs cleaned up count=%s", removed)
    except Exception as exc:  # pragma: no cover - defensive runtime maintenance
        logger.exception("scanner job cleanup failed err=%s", exc)


def _scanner_device_id_for_drop(
    db,
    *,
    scan_job_id: uuid.UUID | None = None,
    scanner_device_key: str | None = None,
) -> uuid.UUID | None:
    if scan_job_id is not None:
        job = db.get(ScannerScanJob, scan_job_id)
        if job is not None:
            return job.scanner_device_id

    if scanner_device_key:
        discovered = ScannerService(db).get_by_key(scanner_device_key)
        if discovered is not None and discovered.configured:
            discovered.last_seen_at = datetime.now(timezone.utc)
            db.flush()
            return discovered.id

    if not IMPORT_INBOX_SCANNER_DEVICE_KEY:
        return None

    scanner = ScannerService(db).get_or_create_for_worker(
        IMPORT_INBOX_SCANNER_DEVICE_KEY,
        name=IMPORT_INBOX_SCANNER_DEVICE_NAME,
    )
    has_recipients = db.scalar(
        select(func.count(ScannerDeviceRecipient.user_id)).where(
            ScannerDeviceRecipient.scanner_device_id == scanner.id
        )
    )
    if int(has_recipients or 0) == 0:
        recipient_id = _initial_scanner_recipient_id(db)
        if recipient_id is not None:
            db.add(ScannerDeviceRecipient(scanner_device_id=scanner.id, user_id=recipient_id))
            db.flush()
            logger.info(
                "scanner device initial recipient configured device_key=%s recipient_id=%s",
                scanner.device_key,
                recipient_id,
            )
    return scanner.id


def _process_import_inbox_drop_file(claimed_path: Path, original_name: str, preview_path: Path | None = None) -> None:
    processed_dir = _import_inbox_subdir(IMPORT_INBOX_PROCESSED_DIR)
    failed_dir = _import_inbox_subdir(IMPORT_INBOX_FAILED_DIR)
    if processed_dir is None or failed_dir is None:
        return
    # Vom Host eingebettete Job- und Gerätekennung herauslösen (exakte
    # Zuordnung) und den Anzeigenamen davon bereinigen.
    display_name, scan_job_id = _extract_scan_job_id(original_name)
    display_name, scanner_device_key = _extract_scanner_device_key(display_name)
    scanner_device_id: uuid.UUID | None = None
    drop_started = now_perf()
    file_age_ms: float | None = None
    try:
        file_age_ms = round(max(0.0, time.time() - claimed_path.stat().st_mtime) * 1000, 1)
    except OSError:
        file_age_ms = None
    try:
        with SessionLocal() as db:
            scanner_device_id = _scanner_device_id_for_drop(
                db,
                scan_job_id=scan_job_id,
                scanner_device_key=scanner_device_key,
            )
            if scanner_device_id is None:
                owner_id = _default_owner_id(db)
                owner_name = (
                    db.execute(select(User.username).where(User.id == owner_id)).scalar()
                    if owner_id is not None
                    else None
                )
                source_type = "shortcut"
            else:
                owner_id = None
                owner_name = None
                source_type = "scanner"
            result = ImportInboxService(db, owner_id).ingest_pdf_path(
                claimed_path,
                original_name=display_name,
                client_name="SMB",
                source_type=source_type,
                scanner_device_id=scanner_device_id,
                preview_path=preview_path,
            )
            if scanner_device_id is not None and result.items:
                first_item = result.items[0]
                ScannerService(db).mark_scan_ready(
                    scanner_device_id,
                    import_inbox_item_id=uuid.UUID(first_item.id),
                    source_file_id=uuid.UUID(first_item.source_file_id),
                    page_count=first_item.page_count,
                    job_id=scan_job_id,
                )
                db.commit()
            analysis_owner_id = owner_id
            if scanner_device_id is not None:
                analysis_owner_id = _scanner_analysis_owner_id(db, scanner_device_id)
            preanalysis_source_ids = [str(item.source_file_id) for item in result.items]
            log_import_timing(
                "drop_ingested",
                source_file_ids=preanalysis_source_ids,
                source_type=source_type,
                scanner_device_id=scanner_device_id,
                job_id=scan_job_id,
                file_age_ms=file_age_ms,
                duration_ms=elapsed_ms(drop_started),
            )
        created_count = len(result.items)
        _move_drop_file(claimed_path, processed_dir)
        if preview_path is not None and preview_path.exists():
            _move_drop_file(preview_path, processed_dir)
        # Ingest ist fertig, das Item ist jetzt im Importfenster sichtbar. Die
        # schwere Nachbearbeitung (Bereinigung + Voranalyse inkl. minutenlanger
        # LLM-Calls) läuft im Hintergrund, damit der Haupt-Loop sofort die
        # nächste gescannte Seite abholen kann - sonst hängt "Wird übernommen…".
        log_import_timing(
            "drop_processed",
            source_file_ids=preanalysis_source_ids,
            source_type=source_type,
            scanner_device_id=scanner_device_id,
            job_id=scan_job_id,
            count=created_count,
            total_ms=elapsed_ms(drop_started),
        )
        _submit_post_ingest_work(preanalysis_source_ids, analysis_owner_id, scanner_device_id)
        logger.info(
            "import inbox drop processed file=%s items=%s source_type=%s scanner_device_id=%s job_id=%s owner=%s owner_id=%s",
            display_name,
            created_count,
            source_type,
            scanner_device_id,
            scan_job_id or "-",
            owner_name,
            owner_id,
        )
    except Exception as exc:
        logger.exception("import inbox drop failed file=%s err=%s", display_name, exc)
        log_import_timing(
            "drop_failed",
            source_type="scanner" if scanner_device_id is not None else "shortcut",
            scanner_device_id=scanner_device_id,
            job_id=scan_job_id,
            file_age_ms=file_age_ms,
            total_ms=elapsed_ms(drop_started),
        )
        # Den zugehörigen Scan-Job (sofern UI-ausgelöst bzw. ein aktiver
        # Hardwarelauf existiert) als Fehler melden, statt ihn ewig "scannend"
        # hängen zu lassen.
        if scanner_device_id is not None or scan_job_id is not None:
            try:
                with SessionLocal() as db:
                    ScannerService(db).fail_scan_job(
                        scanner_id=scanner_device_id,
                        job_id=scan_job_id,
                        error_kind=SCAN_ERROR_FILE_MISSING,
                        message="Der gescannte Beleg konnte nicht verarbeitet werden.",
                        commit=True,
                    )
            except Exception:  # pragma: no cover - defensive
                logger.exception("scan job failure marking failed file=%s", display_name)
        try:
            _move_drop_file(claimed_path, failed_dir)
            if preview_path is not None and preview_path.exists():
                _move_drop_file(preview_path, failed_dir)
        except OSError:
            claimed_path.unlink(missing_ok=True)
            if preview_path is not None:
                preview_path.unlink(missing_ok=True)


def _has_active_job(db, document_id: uuid.UUID, job_type: str) -> bool:
    return has_active_document_job(db, document_id, job_type)


def _queue_index_job(db, document: Document, *, reason: str) -> bool:
    options = (getattr(document, "flags", None) or {}).get("import_processing") or {}
    if not options.get("auto_index", True) or not options.get("auto_embed", True):
        return False
    if enqueue_document_job(db, document.id, "INDEX") is None:
        return False
    document.embedding_status = "queued"
    logger.info("index job queued document_id=%s reason=%s", document.id, reason)
    return True


def _queue_tag_job(db, document: Document, *, reason: str) -> bool:
    if "tags" in ((getattr(document, "flags", None) or {}).get("import_manual_fields") or []):
        return False
    if enqueue_document_job(db, document.id, "TAG") is None:
        return False
    logger.info("tag job queued document_id=%s reason=%s", document.id, reason)
    return True


def _normalize_tag_name(raw_value: str) -> str:
    return normalize_tag_name(raw_value)


def _normalize_tag_key(raw_value: str) -> str:
    return normalize_tag_key(raw_value)


def _is_blocked_tag_candidate(candidate: str) -> bool:
    return is_blocked_tag_candidate(candidate)


def _fallback_tag_candidates(text_value: str, max_tags: int = AUTO_TAG_MAX_TAGS) -> list[str]:
    return fallback_tag_candidates(text_value, max_tags=max_tags)


def _suggest_tags_with_ai(text_value: str, max_tags: int = AUTO_TAG_MAX_TAGS) -> list[str]:
    return suggest_tags_with_ai(
        text_value,
        max_tags=max_tags,
        max_text_chars=AUTO_TAG_MAX_TEXT_CHARS,
        ai_base_url=settings.ai_base_url,
        timeout_seconds=settings.ai_chat_timeout_seconds,
    )


def _get_or_create_tag(db, tag_name: str, owner_id) -> Tag | None:
    normalized_name = _normalize_tag_name(tag_name)
    if not normalized_name:
        return None
    if _is_blocked_tag_candidate(normalized_name):
        return None

    def _lookup():
        return db.execute(
            select(Tag).where(Tag.owner_id == owner_id, func.lower(Tag.name) == normalized_name.lower())
        ).scalar_one_or_none()

    existing = _lookup()
    if existing is not None:
        return existing

    try:
        with db.begin_nested():
            db.add(Tag(owner_id=owner_id, name=normalized_name))
            db.flush()
    except IntegrityError:
        pass

    return _lookup()


def _apply_tags_to_document(db, document: Document, tag_names: list[str]) -> tuple[int, list[str]]:
    if not tag_names:
        return 0, []

    existing_tag_ids = {tag.id for tag in document.tags}
    added = 0
    applied: list[str] = []
    for tag_name in tag_names:
        tag = _get_or_create_tag(db, tag_name, document.owner_id)
        if tag is None:
            continue
        if tag.id in existing_tag_ids:
            applied.append(tag.name)
            continue
        document.tags.append(tag)
        existing_tag_ids.add(tag.id)
        added += 1
        applied.append(tag.name)
    return added, applied


def _clear_job_lease(job: Job) -> None:
    job.worker_id = None
    job.lease_token = None
    job.heartbeat_at = None
    job.lease_expires_at = None


def _still_owns_job(db, job: Job, lease_token: uuid.UUID) -> bool:
    # Hold the row lock through publication/commit, fencing a concurrent reclaimer.
    return db.scalar(
        select(Job.id).where(
            Job.id == job.id, Job.status == "running", Job.lease_token == lease_token,
            Job.lease_expires_at > func.clock_timestamp(),
        ).with_for_update()
    ) is not None


def _require_job_lease(db, job_id: uuid.UUID, lease_token: uuid.UUID) -> None:
    if db.scalar(select(Job.id).where(
        Job.id == job_id, Job.status == "running", Job.lease_token == lease_token,
        Job.lease_expires_at > func.clock_timestamp(),
    ).with_for_update()) is None:
        raise RuntimeError("Job lease lost; result was not published")


def _heartbeat_job(job_id: uuid.UUID, lease_token: uuid.UUID) -> bool:
    now = _now_utc()
    lease_expires_at = now + timedelta(seconds=settings.worker_job_lease_seconds)
    with SessionLocal() as db:
        result = db.execute(
            update(Job)
            .where(
                Job.id == job_id,
                Job.status == "running",
                Job.lease_token == lease_token,
            )
            .values(
                heartbeat_at=now,
                lease_expires_at=lease_expires_at,
            )
        )
        db.commit()
        return bool(result.rowcount)


AUTO_FAILURE_KINDS = frozenset({"timeout", "retry_limit"})


def _format_duration(seconds: float) -> str:
    minutes = max(1, int(round(seconds / 60)))
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if rest else f"{hours} h"


class JobGuard:
    """Gesamtfrist eines Jobs plus Abbruchsignal für die ausführende Arbeit.

    Der Heartbeat allein beweist nur, dass der Worker lebt – nicht, dass der Job
    vorankommt. Läuft die Frist ab, beendet der Heartbeat den Job selbst und
    setzt ``aborted``; die isolierte OCR wird daraufhin hart beendet.
    """

    def __init__(self, job_type: str, deadline_seconds: float | None = None):
        self.job_type = job_type
        self.started = time.monotonic()
        self.aborted = threading.Event()
        self.deadline_seconds = float(deadline_seconds or _default_job_deadline(job_type))
        self.page_count: int | None = None

    def set_ocr_pages(self, page_count: int | None) -> None:
        self.page_count = page_count if page_count and page_count > 0 else None
        self.deadline_seconds = float(_ocr_deadline_seconds(self.page_count))

    def remaining(self) -> float:
        return self.started + self.deadline_seconds - time.monotonic()

    def timeout_message(self) -> str:
        limit = _format_duration(self.deadline_seconds)
        if self.job_type == "OCR":
            scope = f" (Grenze für {self.page_count} Seite{'n' if self.page_count != 1 else ''})" if self.page_count else ""
            what = f"Die Texterkennung lief länger als {limit}{scope}."
        else:
            what = f"Der Vorgang lief länger als {limit}."
        return f"Automatisch beendet: {what} Bitte das Dokument prüfen und bei Bedarf neu starten."


def _ocr_deadline_seconds(page_count: int | None) -> int:
    pages = page_count if page_count and page_count > 0 else 10
    return min(
        settings.worker_ocr_deadline_max_seconds,
        settings.worker_ocr_deadline_base_seconds + pages * settings.worker_ocr_deadline_per_page_seconds,
    )


def _default_job_deadline(job_type: str) -> int:
    # OCR startet mit der Obergrenze und wird nach dem Seitenzählen verfeinert.
    if job_type == "OCR":
        return settings.worker_ocr_deadline_max_seconds
    return settings.worker_job_deadline_seconds


@contextmanager
def _job_lease_heartbeat(job_id: uuid.UUID, lease_token: uuid.UUID, guard: JobGuard | None = None):
    stop = threading.Event()
    guard = guard or JobGuard("")

    def run_heartbeat() -> None:
        interval = min(
            settings.worker_job_heartbeat_seconds,
            max(5, settings.worker_job_lease_seconds // 3),
        )
        while not stop.wait(interval):
            try:
                if guard.remaining() <= 0:
                    logger.warning(
                        "job deadline exceeded job_id=%s deadline=%ss worker_id=%s",
                        job_id, int(guard.deadline_seconds), WORKER_ID,
                    )
                    _mark_job_failed(job_id, guard.timeout_message(), lease_token, failure_kind="timeout")
                    guard.aborted.set()
                    return
                if not _heartbeat_job(job_id, lease_token):
                    logger.warning("job lease lost job_id=%s worker_id=%s", job_id, WORKER_ID)
                    guard.aborted.set()
                    return
                _touch_worker_health(state="processing", job_id=job_id)
            except Exception:
                logger.exception("job heartbeat failed job_id=%s worker_id=%s", job_id, WORKER_ID)

    thread = threading.Thread(
        target=run_heartbeat,
        name=f"job-heartbeat-{job_id}",
        daemon=True,
    )
    thread.start()
    try:
        yield guard
    finally:
        stop.set()
        thread.join(timeout=2)


def _block_automatic_ocr_retry(document: Document) -> None:
    # Ein automatisch beendetes Dokument würde beim Backfill sofort wieder hängen;
    # „Neu starten" in der Aktivitätsanzeige hebt die Sperre auf.
    flags = dict(document.flags or {})
    flags["ocr_retry_blocked"] = True
    document.flags = flags


def _mark_job_failed(
    job_id: uuid.UUID,
    reason: str,
    lease_token: uuid.UUID | None = None,
    *,
    failure_kind: str | None = None,
) -> None:
    with SessionLocal() as db:
        stmt = select(Job).where(Job.id == job_id)
        if lease_token is not None:
            stmt = stmt.where(Job.status == "running", Job.lease_token == lease_token)
        job = db.execute(stmt.with_for_update()).scalar_one_or_none()
        if job is None:
            return

        document = db.get(Document, job.document_id)
        job.status = "failed"
        job.error_message = _truncate_error(reason)
        job.failure_kind = failure_kind
        job.finished_at = _now_utc()
        if job.progress is None:
            job.progress = 0
        _clear_job_lease(job)

        if document is not None and job.type == "OCR":
            if failure_kind in AUTO_FAILURE_KINDS:
                _block_automatic_ocr_retry(document)
            document.status = "failed"
            document.ocr_status = "failed"
            document.ocr_quality_status = "error"
            document.ocr_quality_message = _truncate_error(reason)
            document.ocr_confidence_score = None
            document.ocr_processing_seconds = None
        if document is not None and job.type == "INDEX":
            document.embedding_status = "failed"
            document.embedding_error = _truncate_error(reason)
            document.embedding_updated_at = _now_utc()

        db.commit()
        logger.error(
            "job failed job_id=%s document_id=%s type=%s error=%s",
            job_id,
            job.document_id,
            job.type,
            _truncate_error(reason, 500),
        )




def _claim_next_job(job_types=("OCR", "INDEX", "TAG")) -> tuple[uuid.UUID, str, uuid.UUID] | None:
    with SessionLocal() as db:
        stmt = (
            select(Job)
            .where(Job.type.in_(job_types), Job.status == "queued")
            .order_by(Job.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        job = db.execute(stmt).scalars().first()
        if job is None:
            return None

        document = db.get(Document, job.document_id)
        if document is None:
            job.status = "failed"
            job.error_message = "Document not found"
            job.finished_at = _now_utc()
            db.commit()
            return None

        job.status = "running"
        lease_token = uuid.uuid4()
        now = _now_utc()
        job.progress = 10 if job.type == "OCR" else 5
        job.started_at = now
        job.error_message = None
        job.failure_kind = None
        job.attempts = (job.attempts or 0) + 1
        job.worker_id = WORKER_ID
        job.lease_token = lease_token
        job.heartbeat_at = now
        job.lease_expires_at = now + timedelta(seconds=settings.worker_job_lease_seconds)
        if job.type == "OCR":
            document.status = "processing"
            document.ocr_status = "running"
        if job.type == "INDEX":
            document.embedding_status = "running"
            document.embedding_error = None

        db.commit()
        logger.info("job claimed job_id=%s document_id=%s type=%s", job.id, job.document_id, job.type)
        return job.id, job.type, lease_token


def _count_pdf_pages(path: Path) -> int | None:
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(path))
        try:
            return len(pdf)
        finally:
            pdf.close()
    except Exception:  # noqa: BLE001 - ohne Seitenzahl gilt die Standardfrist
        return None


def _run_ocr_pipeline_isolated(original_path: Path, ocr_path: Path, runtime_settings: dict, *, timeout_seconds: int, guard: JobGuard) -> dict:
    return run_isolated(
        run_ocr_pipeline,
        original_path,
        ocr_path,
        runtime_settings,
        timeout_seconds=timeout_seconds,
        deadline_seconds=guard.remaining(),
        abort=guard.aborted,
    )


def _process_ocr_job(job_id: uuid.UUID, lease_token: uuid.UUID, guard: JobGuard | None = None) -> None:
    guard = guard or JobGuard("OCR")
    attempt_dir = None
    try:
        with SessionLocal() as db:
            job = db.execute(
                select(Job)
                .where(Job.id == job_id, Job.lease_token == lease_token)
                .options(selectinload(Job.document))
            ).scalar_one_or_none()
            if job is None:
                return

            document = db.execute(
                select(Document)
                .where(Document.id == job.document_id)
                .options(selectinload(Document.files))
            ).scalar_one()

            original_file = _find_document_file(document, "original")
            if original_file is None and document.storage_key:
                original_file = DocumentFile(
                    document_id=document.id,
                    role="original",
                    file_key=document.storage_key,
                    filename="original.pdf",
                    mime_type="application/pdf",
                )
            if original_file is None:
                raise RuntimeError("Original PDF file record is missing")

            original_path = _resolve_storage_path(original_file.file_key)
            if not original_path.exists() or not original_path.is_file():
                raise RuntimeError("Original PDF file is missing in storage")

            document_id = document.id
            source_key = original_file.file_key
            source_stat = original_path.stat()
            source_version = (source_stat.st_ino, source_stat.st_mtime_ns, source_stat.st_size)
            # A committed DB reference selects this immutable attempt. A failed
            # commit can leave an orphan, but cannot overwrite the previous PDF.
            ocr_key = f"{document.id}/ocr-{lease_token.hex}.pdf"
            published_path = _resolve_storage_path(ocr_key)
            attempt_dir = tempfile.mkdtemp(prefix=".ocr-attempt-", dir=published_path.parent)
            ocr_path = Path(attempt_dir) / "ocr.pdf"
            classification = SimpleNamespace(id=document.id, flags=dict(document.flags or {}))
            doc_type_vocab = load_active_document_type_vocab(db, document.owner_id)
            runtime_settings = _load_runtime_settings(db)
            scan_cleanup_flags = dict((document.flags or {}).get("scan_cleanup") or {})
            if scan_cleanup_flags.get("applied"):
                runtime_settings = dict(runtime_settings)
                ocr_settings = dict(runtime_settings.get("ocr") or {})
                ocr_settings["scan_cleanup"] = "off"
                runtime_settings["ocr"] = ocr_settings
                logger.info(
                    "ocr scan cleanup skipped document_id=%s source=%s mode=%s",
                    document.id,
                    scan_cleanup_flags.get("source") or "-",
                    scan_cleanup_flags.get("mode") or "-",
                )
            auto_tagging_enabled = bool(runtime_settings.get("documents", {}).get("auto_tagging", False))

            guard.set_ocr_pages(document.page_count or _count_pdf_pages(original_path))
            job.progress = 40
            db.commit()

            ocr_result = _run_ocr_pipeline_isolated(
                original_path,
                ocr_path,
                runtime_settings,
                timeout_seconds=settings.worker_ocr_timeout_seconds,
                guard=guard,
            )
            quality_payload = dict(ocr_result.get("quality") or {})
            quality_status = str(quality_payload.get("status") or ocr_result.get("quality_status") or "").strip() or None
            confidence_score = quality_payload.get("confidence_score", ocr_result.get("confidence_score"))
            quality_message = str(quality_payload.get("message") or "").strip() or None
            processing_seconds = ocr_result.get("processing_time_seconds")

            extracted_text = str(ocr_result.get("text") or "")
            pages_payload = list(ocr_result.get("pages") or [])
            page_texts = [
                (int(item.get("page") or idx + 1), str(item.get("text") or "").strip())
                for idx, item in enumerate(pages_payload)
                if str(item.get("text") or "").strip()
            ]
            ocr_size = ocr_path.stat().st_size
            classification_warning = apply_ollama_classification(
                classification,
                extracted_text=extracted_text,
                quality_status=quality_status,
                confidence_score=confidence_score,
                allowed_document_types=document_type_names(doc_type_vocab),
                document_type_hints=document_type_hint_map(doc_type_vocab),
                timeout_seconds=settings.ai_classification_timeout_seconds,
            )
            _require_job_lease(db, job_id, lease_token)
            document = db.execute(
                select(Document).where(Document.id == document_id)
                .with_for_update().execution_options(populate_existing=True)
                .options(selectinload(Document.files))
            ).scalar_one()
            stat = original_path.stat()
            current_original_file = _find_document_file(document, "original")
            current_source_key = (
                current_original_file.file_key if current_original_file is not None else document.storage_key
            )
            # ``documents.updated_at`` changes for every metadata edit, including
            # the automatic "read" marker when somebody opens the document while
            # OCR is running. Those edits neither invalidate the input PDF nor the
            # OCR result. Only reject publication if the document was deleted or
            # the actual original file changed during the attempt.
            if document.is_deleted or current_source_key != source_key or (
                stat.st_ino, stat.st_mtime_ns, stat.st_size
            ) != source_version:
                raise RuntimeError("Source PDF changed during OCR; retry OCR")
            for field, value in vars(classification).items():
                if field.startswith("ai_"):
                    setattr(document, field, value)
            flags = dict(document.flags or {})
            if "ai_classification" in classification.flags:
                flags["ai_classification"] = classification.flags["ai_classification"]
            document.flags = flags
            dedupe_service = DocumentDeduplicationService(db)
            logger.info(
                "ocr completion settings document_id=%s auto_ocr=%s auto_tagging=%s",
                document.id,
                bool(runtime_settings.get("documents", {}).get("auto_ocr", True)),
                auto_tagging_enabled,
            )

            ocr_file = _find_document_file(document, "ocr")
            if ocr_file is None:
                db.add(
                    DocumentFile(
                        document_id=document.id,
                        role="ocr",
                        file_key=ocr_key,
                        filename="ocr.pdf",
                        mime_type="application/pdf",
                        bytes=ocr_size,
                    )
                )
            else:
                ocr_file.file_key = ocr_key
                ocr_file.filename = "ocr.pdf"
                ocr_file.mime_type = "application/pdf"
                ocr_file.bytes = ocr_size

            job.progress = 90
            document.text_content = sanitize_text_for_db(extracted_text) or None
            document.text_source = "ocr"
            document.page_count = int(ocr_result.get("page_count") or document.page_count or 0) or document.page_count
            document.ocr_quality_status = quality_status
            document.ocr_confidence_score = float(confidence_score) if isinstance(confidence_score, (int, float)) else None
            document.ocr_quality_message = quality_message
            document.ocr_processing_seconds = float(processing_seconds) if isinstance(processing_seconds, (int, float)) else None
            existing_flags = dict(document.flags or {})
            existing_flags["ocr"] = {
                "engine_requested": ocr_result.get("engine_requested"),
                "engine_used": ocr_result.get("engine_used"),
                "quality": quality_payload,
                "processing_time_seconds": ocr_result.get("processing_time_seconds"),
                "page_metrics": [
                    {
                        "page": item.get("page"),
                        "confidence": item.get("confidence"),
                        "line_count": len(item.get("lines") or []),
                        "word_count": len(item.get("words") or []),
                    }
                    for item in pages_payload
                ],
            }
            document.flags = existing_flags
            extraction_result = extract_document_date_candidates(page_texts)
            date_applied = apply_ocr_document_date_result(document, extraction_result, overwrite_manual=False)
            logger.info(
                "document date extraction document_id=%s applied=%s best=%s confidence=%s candidates=%s",
                document.id,
                date_applied,
                extraction_result.best_date.isoformat() if extraction_result.best_date else None,
                extraction_result.best_confidence,
                len(extraction_result.candidates),
            )
            try:
                dedupe_service.evaluate_document_text_duplicate(document, extracted_text)
            except Exception as exc:  # pragma: no cover - best effort dedupe
                logger.warning("duplicate_text_check_failed document_id=%s error=%s", document.id, exc)
            document.status = "ready"
            document.ocr_status = "done"
            if settings.index_auto_on_ready:
                _queue_index_job(db, document, reason="ocr_done")
            elif auto_tagging_enabled and (document.text_content or "").strip():
                _queue_tag_job(db, document, reason="ocr_done_no_index")
            job.status = "done"
            job.progress = 100
            job.error_message = classification_warning or (quality_message if quality_status in {"warning", "error"} else None)
            job.finished_at = _now_utc()
            _clear_job_lease(job)

            db.flush()
            os.replace(ocr_path, published_path)
            db.commit()
            logger.info(
                "ocr job completed job_id=%s document_id=%s text_bytes=%s engine=%s quality_status=%s confidence=%s quality=%s",
                job.id,
                document.id,
                len(extracted_text or ""),
                ocr_result.get("engine_used"),
                quality_status,
                confidence_score,
                ocr_result.get("quality"),
            )
            if quality_status in {"warning", "error"}:
                logger.warning(
                    "ocr quality issue document_id=%s status=%s confidence=%s message=%s",
                    document.id,
                    quality_status,
                    confidence_score,
                    quality_message,
                )
    except OCRDeadlineExceeded:
        logger.warning("ocr job deadline exceeded job_id=%s deadline=%ss", job_id, int(guard.deadline_seconds))
        _mark_job_failed(job_id, guard.timeout_message(), lease_token, failure_kind="timeout")
    except OCRAborted:
        # Frist im Heartbeat abgelaufen oder vom Nutzer beendet – Status ist schon gesetzt.
        logger.warning("ocr job aborted job_id=%s", job_id)
    except Exception as exc:  # pragma: no cover - infrastructure/runtime path
        _mark_job_failed(job_id, str(exc), lease_token)

    finally:
        if attempt_dir is not None:
            shutil.rmtree(attempt_dir, ignore_errors=True)


def _process_index_job(job_id: uuid.UUID, lease_token: uuid.UUID) -> None:
    try:
        with SessionLocal() as db:
            job = db.execute(
                select(Job).where(Job.id == job_id, Job.lease_token == lease_token)
            ).scalar_one_or_none()
            if job is None:
                return

            document = db.get(Document, job.document_id)
            if document is None:
                raise RuntimeError("Document not found")

            service = EmbeddingService(db)
            stats = service.index_document(
                document.id, publish_guard=lambda: _require_job_lease(db, job_id, lease_token),
            )

            runtime_settings = _load_runtime_settings(db)
            wiki_settings = runtime_settings.get("wiki", {})
            if wiki_settings.get("enabled", True) and wiki_settings.get("auto_compile", True):
                # Die Wiki-Seite entsteht asynchron. Ein Wiki-Fehler darf den
                # bereits erfolgreich committed Dokumentindex nicht entwerten.
                try:
                    refreshed_document = db.get(Document, document.id)
                    if refreshed_document is not None:
                        DocumentWikiService(db).refresh_document(refreshed_document)
                except Exception:
                    db.rollback()
                    logger.exception("wiki compilation failed document_id=%s", document.id)

            refreshed_job = db.get(Job, job_id)
            if refreshed_job is None or not _still_owns_job(db, refreshed_job, lease_token):
                db.rollback()
                return

            refreshed_job.status = "done"
            refreshed_job.progress = 100
            refreshed_job.error_message = None
            refreshed_job.finished_at = _now_utc()
            _clear_job_lease(refreshed_job)
            auto_tagging_enabled = bool(runtime_settings.get("documents", {}).get("auto_tagging", False))
            logger.info(
                "index completion settings document_id=%s auto_tagging=%s",
                document.id,
                auto_tagging_enabled,
            )
            if auto_tagging_enabled and (document.text_content or "").strip():
                _queue_tag_job(db, document, reason="index_done")
            db.commit()

            chunk_count = db.scalar(
                select(func.count()).select_from(DocumentChunk).where(DocumentChunk.doc_id == document.id)
            ) or 0
            logger.info(
                "index job completed job_id=%s document_id=%s chunk_count=%s skipped=%s",
                job_id,
                document.id,
                int(chunk_count),
                bool(stats.get("skipped")),
            )
    except Exception as exc:  # pragma: no cover - infrastructure/runtime path
        _mark_job_failed(job_id, str(exc), lease_token)


def _process_tag_job(job_id: uuid.UUID, lease_token: uuid.UUID) -> None:
    try:
        with SessionLocal() as db:
            job = db.execute(
                select(Job).where(Job.id == job_id, Job.lease_token == lease_token)
            ).scalar_one_or_none()
            if job is None:
                return

            document = db.execute(
                select(Document)
                .where(Document.id == job.document_id)
                .options(selectinload(Document.tags))
            ).scalar_one_or_none()
            if document is None:
                raise RuntimeError("Document not found")

            runtime_settings = _load_runtime_settings(db)
            auto_tagging_enabled = bool(runtime_settings.get("documents", {}).get("auto_tagging", False))
            logger.info(
                "tag job started job_id=%s document_id=%s auto_tagging=%s",
                job_id,
                document.id,
                auto_tagging_enabled,
            )

            if not auto_tagging_enabled:
                _require_job_lease(db, job_id, lease_token)
                job.status = "done"
                job.progress = 100
                job.error_message = None
                job.finished_at = _now_utc()
                _clear_job_lease(job)
                db.commit()
                return

            text_value = " ".join(str(document.text_content or "").split()).strip()
            if not text_value:
                _require_job_lease(db, job_id, lease_token)
                job.status = "done"
                job.progress = 100
                job.error_message = None
                job.finished_at = _now_utc()
                _clear_job_lease(job)
                db.commit()
                logger.info("tag job skipped document_id=%s reason=no_text", document.id)
                return

            candidates = _suggest_tags_with_ai(text_value, max_tags=AUTO_TAG_MAX_TAGS)
            if not _still_owns_job(db, job, lease_token):
                db.rollback()
                return
            added_count, applied_names = _apply_tags_to_document(db, document, candidates)
            job.status = "done"
            job.progress = 100
            job.error_message = None
            job.finished_at = _now_utc()
            _clear_job_lease(job)
            db.commit()
            logger.info(
                "tag job completed job_id=%s document_id=%s suggested=%s applied=%s added=%s",
                job_id,
                document.id,
                candidates,
                applied_names,
                added_count,
            )
    except Exception as exc:  # pragma: no cover - infrastructure/runtime path
        _mark_job_failed(job_id, str(exc), lease_token)


@write_activity()
def _reclaim_orphaned_jobs() -> None:
    """Jobs mit abgelaufener oder alter, lease-loser Ausführung zurückstellen.

    Der Sweep läuft beim Start und anschließend periodisch. Dadurch wird ein Job
    auch dann wieder aufgenommen, wenn der Container schneller neu startet als
    die Lease abläuft.
    """
    with SessionLocal() as db:
        orphaned = (
            db.execute(
                select(Job).where(
                    Job.type.in_(("OCR", "INDEX", "TAG")),
                    Job.status == "running",
                    or_(
                        Job.lease_expires_at.is_(None),
                        Job.lease_expires_at < _now_utc(),
                    ),
                )
            )
            .scalars()
            .all()
        )
        if not orphaned:
            return
        exhausted = []
        for job in orphaned:
            document = db.get(Document, job.document_id)
            if (job.attempts or 0) >= settings.worker_job_max_attempts:
                # Wiederholt unterbrochen (Absturz, Neustart, OOM): nicht endlos neu
                # einreihen, sondern beenden und in der Aktivität darauf hinweisen.
                exhausted.append(job)
                job.status = "failed"
                job.failure_kind = "retry_limit"
                job.error_message = (
                    f"Automatisch beendet: Die Verarbeitung wurde {job.attempts}× unterbrochen "
                    "(z. B. Absturz oder Neustart des Workers). Bitte das Dokument prüfen und bei Bedarf neu starten."
                )
                job.finished_at = _now_utc()
                _clear_job_lease(job)
                if document is not None:
                    if job.type == "OCR":
                        _block_automatic_ocr_retry(document)
                        document.status = "failed"
                        document.ocr_status = "failed"
                    elif job.type == "INDEX":
                        document.embedding_status = "failed"
                        document.embedding_error = job.error_message
                continue
            job.status = "queued"
            job.progress = 0
            job.started_at = None
            job.error_message = None
            _clear_job_lease(job)
            if document is not None:
                if job.type == "OCR":
                    document.status = "processing"
                    document.ocr_status = "queued"
                elif job.type == "INDEX":
                    document.embedding_status = "queued"
        db.commit()
        logger.info(
            "reclaimed orphaned running jobs count=%s ids=%s",
            len(orphaned) - len(exhausted),
            [str(job.id) for job in orphaned if job not in exhausted],
        )
        if exhausted:
            logger.warning(
                "orphaned jobs exceeded max attempts count=%s ids=%s",
                len(exhausted),
                [str(job.id) for job in exhausted],
            )


def _run_ocr_backfill(begin=lambda: None) -> dict | None:
    """OCR-Backfill: reiht in kleinen Chargen OCR-Jobs für Dokumente ohne OCR ein
    und schließt so regelmäßig die Lücken. Wann er läuft, regelt
    ``background.ocr_backfill`` (stündlich, nachts, aus) im Reiter „Hintergrund“.
    """
    with SessionLocal() as db:
        begin()
        result = DocumentService(db).backfill_ocr(
            limit=settings.ocr_backfill_batch_size,
            include_failed=True,
            max_retries=settings.ocr_backfill_max_retries,
        )
    if result.get("queued"):
        logger.info(
            "ocr backfill sweep queued=%s matched=%s skipped_active=%s skipped_retry=%s skipped_no_file=%s",
            result.get("queued"),
            result.get("matched"),
            result.get("skipped_active"),
            result.get("skipped_retry_limit"),
            result.get("skipped_missing_file"),
        )
    return {"queued": int(result.get("queued") or 0)}


def _run_backup_scheduler() -> None:
    """Stößt ein geplantes Backup an, sobald der konfigurierte Zeitpunkt fällig ist."""
    from datetime import datetime

    from sqlalchemy import select

    from app.models.backup_run import BackupRun
    from app.services.backup import BackupBusy, BackupService, previous_scheduled_slot, should_retry_backup

    admission = None
    with SessionLocal() as db:
        try:
            service = BackupService(db)
            config = service.get_config()
            if not config.get("enabled"):
                return
            service.maybe_alert_stale()
            admission = service.acquire_operation()
            service._reap_interrupted_runs()
            now = datetime.now().astimezone()
            runs = list(db.scalars(
                select(BackupRun).where(
                    BackupRun.kind == "scheduled",
                    BackupRun.started_at >= previous_scheduled_slot(config, now=now),
                ).order_by(BackupRun.started_at.desc()).limit(4)
            ))
            if runs and not should_retry_backup(runs, now):
                return
            if _submit_scheduled_backup(admission):
                admission = None
                logger.info("scheduled backup due -> submitted")
        except BackupBusy:
            return
        except Exception as exc:  # noqa: BLE001 - Scheduler darf den Worker nie abbrechen
            logger.warning("backup scheduler check failed: %s", exc)
            return
        finally:
            if admission is not None:
                admission.close()


def _run_wiki_lint(begin=lambda: None) -> dict | None:
    """Nächtliche Prüfung je Nutzer auf unbelegte oder abgelöste Wissensfakten.

    ``background.wiki_lint_fix`` entscheidet, ob unbelegte Fakten gleich als veraltet
    markiert oder nur gemeldet werden."""
    from app.services.wiki import WikiService

    with SessionLocal() as db:
        runtime_settings = SettingsService(db).get_settings()
        if not runtime_settings.wiki.enabled:
            return None
        begin()
        fix = runtime_settings.background.wiki_lint_fix
        owner_ids = list(
            db.scalars(select(User.id).where(User.is_active.is_(True)).order_by(User.created_at.asc()))
        )
        total_issues = 0
        total_fixed = 0
        for owner_id in owner_ids:
            result = WikiService(db, owner_id).lint(fix=fix)
            total_issues += len(result.issues)
            total_fixed += result.fixed_claims
        if total_issues or total_fixed:
            logger.warning(
                "wiki integrity sweep owners=%s issues=%s fixed=%s",
                len(owner_ids),
                total_issues,
                total_fixed,
            )
    return {"issues": total_issues, "fixed": total_fixed}


def _report_lane(function, *args, **kwargs) -> None:
    from app.services import background_lanes

    background_lanes.report(SessionLocal, function, *args, **kwargs)


def _run_lane(key: str, function, *, next_due=lambda: None, trigger: str = "schedule") -> None:
    """Geplanten Lauf ausführen und im Reiter „Hintergrund“ melden.

    ``function(begin)`` ruft ``begin()``, sobald feststeht, dass es etwas tut, und liefert
    Zählwerte – oder None, wenn eine Voraussetzung fehlt (z. B. Wissen ausgeschaltet).
    ``next_due()`` liefert danach den nächsten Termin; ``trigger`` („schedule“ oder
    „manual“ für „Jetzt ausführen“) steht im Verlauf. Fehler werden gemeldet und
    geloggt, nie weitergereicht.
    """
    from app.services import background_lanes

    begun = []

    def begin() -> None:
        begun.append(True)
        _report_lane(background_lanes.start, key)

    try:
        summary = function(begin)
    except Exception as exc:  # noqa: BLE001 - Wartung darf den Worker nie anhalten
        logger.exception("background lane failed key=%s err=%s", key, exc)
        _report_lane(background_lanes.finish, key, status="failed", error=exc, next_due_at=_lane_next_due(next_due),
                     trigger=trigger)
        return
    if not begun and summary is None:
        _report_lane(background_lanes.plan, key, state="off", next_due_at=None)
        return
    _report_lane(background_lanes.finish, key, summary=summary, next_due_at=_lane_next_due(next_due), trigger=trigger)


def _lane_next_due(next_due):
    try:
        return next_due()
    except Exception as exc:  # noqa: BLE001 - nur Anzeige
        logger.warning("background lane next due failed err=%s", exc)
        return None


LANE_FUNCTIONS = {
    "trash": lambda begin: _cleanup_expired_trash(begin),
    "ocr_backfill": lambda begin: _run_ocr_backfill(begin),
    "wiki_lint": lambda begin: _run_wiki_lint(begin),
}


class _LaneCheck:
    """Ergebnis einer Prüfung: fällige geplante Läufe, Anforderungen, Einstellungen."""

    def __init__(self, app_settings, due, requested, quote_requests=False):
        self.settings = app_settings
        self.due = due
        self.requested = requested
        # „Jetzt auswerten“ aus einem Dossier: angeforderte Dokumente für „Fakten entnehmen“.
        self.quote_requests = quote_requests


def _check_lanes() -> "_LaneCheck | None":
    """Welche geplanten Läufe sind fällig, was wurde mit „Jetzt ausführen“ angefordert?

    Fälligkeit zählt ab dem letzten Ende in der Datenbank – Neustarts holen nichts
    doppelt nach, und ein nie gelaufener Lauf startet beim ersten Durchgang.
    """
    from app.services import background_lanes, wiki_quotes
    from app.services import background_schedule as schedule

    try:
        with SessionLocal() as db:
            stored = background_lanes.rows(db)
            app_settings = SettingsService(db).get_settings()
    except Exception as exc:  # noqa: BLE001 - ohne Tabelle (Migration fehlt) einfach später
        logger.warning("background lane check failed err=%s", exc)
        return None
    try:
        with SessionLocal() as db:
            quote_requests = wiki_quotes.has_requests(db)
    except Exception as exc:  # noqa: BLE001 - ohne Tabelle (Migration fehlt) keine Anforderungen
        logger.warning("wiki quote request check failed err=%s", exc)
        quote_requests = False
    local = schedule.local_now()
    window = schedule.window_of(app_settings)
    requested = {key for key, item in stored.items() if item["state"] == "requested"}
    due = []
    for key in schedule.SCHEDULED_LANES:
        mode, interval = schedule.lane_plan(key, app_settings)
        item = stored.get(key)
        last = item["last_finished_at"] if item else None
        if key in requested or schedule.is_due(mode, last, local=local, window=window, interval=interval):
            due.append(key)
    return _LaneCheck(app_settings, due, requested, quote_requests)


def _scheduled_next_due(key, app_settings):
    from app.services import background_schedule as schedule

    def next_due():
        mode, interval = schedule.lane_plan(key, app_settings)
        local = schedule.local_now()
        return schedule.next_run(mode, local, local=local, window=schedule.window_of(app_settings), interval=interval)

    return next_due


def _run_due_lanes(check: "_LaneCheck") -> None:
    for key in check.due:
        _run_lane(key, LANE_FUNCTIONS[key], next_due=_scheduled_next_due(key, check.settings),
                  trigger="manual" if key in check.requested else "schedule")


def _snapshot_event_lanes() -> None:
    """Dokumentverarbeitung und Wissensaufbau laufen ereignisgetrieben; ihr Zustand
    stammt aus den eigenen Tabellen (systemweit, daher in der Worker-Sitzung)."""
    from sqlalchemy import text as sql

    from app.services import background_lanes

    def documents(db):
        counts = db.execute(sql("""
            SELECT count(*) FILTER (WHERE status='queued') AS queued,
                   count(*) FILTER (WHERE status='running') AS running,
                   count(*) FILTER (WHERE status='done' AND finished_at > now() - interval '24 hours') AS done,
                   count(*) FILTER (WHERE status='failed' AND finished_at > now() - interval '24 hours') AS failed,
                   max(finished_at) AS last_finished
            FROM jobs
        """)).mappings().one()
        state = "running" if counts["running"] else "waiting" if counts["queued"] else "idle"
        background_lanes.snapshot(
            db, "documents", state=state,
            summary={name: int(counts[name]) for name in ("queued", "running", "done", "failed")},
            last_finished_at=counts["last_finished"],
            last_status=("failed" if counts["failed"] else "ok") if counts["last_finished"] else None,
        )

    def wiki(db):
        if not SettingsService(db).get_settings().wiki.enabled:
            background_lanes.snapshot(db, "wiki_backfill", state="off", summary={})
            return
        run = db.execute(sql("""
            SELECT status, processed_documents, total_documents, updated_documents, failed_documents, finished_at,
                   started_at, error_message
            FROM wiki_backfill_runs ORDER BY created_at DESC LIMIT 1
        """)).mappings().first()
        if run is None:
            background_lanes.snapshot(db, "wiki_backfill", state="idle", summary={})
            return
        state = {"running": "running", "queued": "waiting", "paused": "paused"}.get(run["status"], "idle")
        summary = {"status": run["status"], "processed": run["processed_documents"], "total": run["total_documents"],
                   "updated": run["updated_documents"], "failed": run["failed_documents"]}
        status = {"done": "ok", "completed": "ok", "failed": "failed", "cancelled": "skipped"}.get(run["status"])
        background_lanes.snapshot(db, "wiki_backfill", state=state, summary=summary,
                                  last_finished_at=run["finished_at"], last_status=status)
        if status and run["finished_at"]:
            # Wissensaufbau startet man selbst; beendete Läufe einmal in den Verlauf.
            background_lanes.record(db, "wiki_backfill", started_at=run["started_at"], finished_at=run["finished_at"],
                                    status=status, summary=summary, error=run["error_message"], trigger="manual")

    _report_lane(documents)
    _report_lane(wiki)


def _claim_next_wiki_backfill() -> tuple[uuid.UUID, uuid.UUID] | None:
    """Claim low-priority wiki work only when no document job is waiting."""
    from app.services.wiki_backfill import WikiBackfillService

    with SessionLocal() as db:
        return WikiBackfillService.claim_next(
            db,
            worker_id=WORKER_ID,
            lease_seconds=settings.worker_job_lease_seconds,
        )


def _heartbeat_wiki_backfill(run_id: uuid.UUID, lease_token: uuid.UUID) -> bool:
    from app.services.wiki_backfill import WikiBackfillService

    with SessionLocal() as db:
        return WikiBackfillService.heartbeat(
            db,
            run_id,
            lease_token,
            lease_seconds=settings.worker_job_lease_seconds,
        )


@contextmanager
def _wiki_backfill_lease_heartbeat(run_id: uuid.UUID, lease_token: uuid.UUID):
    stop = threading.Event()

    def run_heartbeat() -> None:
        interval = min(
            settings.worker_job_heartbeat_seconds,
            max(5, settings.worker_job_lease_seconds // 3),
        )
        while not stop.wait(interval):
            try:
                if not _heartbeat_wiki_backfill(run_id, lease_token):
                    logger.warning("wiki backfill lease lost run_id=%s worker_id=%s", run_id, WORKER_ID)
                    return
            except Exception:
                logger.exception("wiki backfill heartbeat failed run_id=%s", run_id)

    thread = threading.Thread(
        target=run_heartbeat,
        name=f"wiki-backfill-heartbeat-{run_id}",
        daemon=True,
    )
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=2)


def _process_wiki_backfill(run_id: uuid.UUID, lease_token: uuid.UUID) -> None:
    from app.services.wiki_backfill import WikiBackfillService

    try:
        with SessionLocal() as db:
            WikiBackfillService.process_claimed_batch(db, run_id, lease_token)
    except Exception as exc:  # pragma: no cover - infrastructure/runtime path
        logger.exception("wiki backfill batch failed run_id=%s", run_id)
        with SessionLocal() as db:
            WikiBackfillService.mark_failed(db, run_id, lease_token, str(exc))


def _read_process_rss_mb() -> float | None:
    """Resident-Set-Size des eigenen Prozesses in MB (Linux, /proc)."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return round(float(line.split()[1]) / 1024, 1)
    except Exception:  # pragma: no cover - Plattform ohne /proc o. Ä.
        return None
    return None


def _read_cgroup_memory(root: Path | None = None) -> dict | None:
    """Speicher des ganzen Containers (cgroup v2) inklusive aller Kindprozesse.

    Die RSS des Worker-Prozesses allein verschweigt OCR-/Bereinigungs-Kinder,
    die sich dasselbe Limit teilen. ``anon`` ist der nicht zurückgebbare Anteil
    (ohne Page-Cache) und damit das, was zum OOM führt.
    """
    root = root or CGROUP_ROOT
    try:
        current = int((root / "memory.current").read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None

    def keyed(name: str) -> dict[str, int]:
        values: dict[str, int] = {}
        try:
            for line in (root / name).read_text(encoding="ascii").splitlines():
                key, _, value = line.partition(" ")
                if value.strip().isdigit():
                    values[key] = int(value)
        except OSError:
            pass
        return values

    try:
        raw_limit = (root / "memory.max").read_text(encoding="ascii").strip()
        limit = None if raw_limit == "max" else int(raw_limit)
    except (OSError, ValueError):
        limit = None
    return {
        "current": current,
        "anon": keyed("memory.stat").get("anon"),
        "limit": limit,
        "oom_kills": keyed("memory.events").get("oom_kill", 0),
    }


def _log_worker_memory() -> None:
    global _last_oom_kills
    rss_mb = _read_process_rss_mb()
    cgroup = _read_cgroup_memory()
    if cgroup is None:
        if rss_mb is not None:
            logger.info("worker memory rss_mb=%s worker_id=%s", rss_mb, WORKER_ID)
        return

    def mb(value: int | None) -> float | None:
        return None if value is None else round(value / 1024 / 1024, 1)

    logger.info(
        "worker memory rss_mb=%s cgroup_mb=%s anon_mb=%s limit_mb=%s oom_kills=%s worker_id=%s",
        rss_mb, mb(cgroup["current"]), mb(cgroup["anon"]), mb(cgroup["limit"]), cgroup["oom_kills"], WORKER_ID,
    )
    if _last_oom_kills is not None and cgroup["oom_kills"] > _last_oom_kills:
        logger.warning(
            "worker container hit memory limit oom_kills=%s new=%s limit_mb=%s",
            cgroup["oom_kills"], cgroup["oom_kills"] - _last_oom_kills, mb(cgroup["limit"]),
        )
    _last_oom_kills = cgroup["oom_kills"]
    if cgroup["limit"] and cgroup["anon"] is not None and cgroup["anon"] >= cgroup["limit"] * MEMORY_PRESSURE_WARN_RATIO:
        logger.warning(
            "worker memory pressure anon_mb=%s limit_mb=%s", mb(cgroup["anon"]), mb(cgroup["limit"]),
        )


def _run_scanner_dispatch_loop(stop_event: threading.Event) -> None:
    """Scanner-Sync und UI-Scan-Befehle in einem eigenen Thread ausliefern.

    Der Haupt-Loop des Workers ist seriell und kann durch OCR, Scan-Bereinigung
    oder langsame LLM-Voranalysen minutenlang blockieren. Liefe der Scan-Befehl-
    Dispatch dort mit, käme der Befehl für die nächste Seite erst nach dieser
    Blockade beim Host an – der Scanner "springt nicht an". Schlimmer: ein Befehl
    kann in der Zwischenzeit seine Frist (SCAN_COMMAND_EXPIRY_SECONDS) reißen und
    wird dann als scanner_offline verworfen, obwohl die Hardware bereit war. In
    einem eigenen Thread werden Befehle dagegen binnen ~0,5 s ausgeliefert,
    unabhängig von der Last des Haupt-Loops.
    """
    logger.info("scanner dispatch loop started interval=%ss", SCANNER_CONFIG_SYNC_INTERVAL_SECONDS)
    while not stop_event.is_set():
        from app.services.maintenance import is_maintenance_active

        if is_maintenance_active():
            stop_event.wait(SCANNER_CONFIG_SYNC_INTERVAL_SECONDS)
            continue
        try:
            with write_activity():
                _sync_scanner_discovery()
                _sync_scanner_live_mode_config()
                _sync_scanner_scan_status()
                _collect_scanner_scan_results()
                _drain_scanner_scan_commands()
        except Exception:  # noqa: BLE001 - ein transienter Fehler darf den Thread nicht beenden
            logger.exception("scanner dispatch loop iteration failed")
        stop_event.wait(SCANNER_CONFIG_SYNC_INTERVAL_SECONDS)


def _process_claimed_document_job(claimed) -> None:
    job_id, job_type, lease_token = claimed
    _touch_worker_health(state=job_type.lower(), job_id=job_id, force=True)
    with _job_lease_heartbeat(job_id, lease_token, JobGuard(job_type)) as guard:
        if job_type == "OCR":
            _process_ocr_job(job_id, lease_token, guard)
        elif job_type == "INDEX":
            _process_index_job(job_id, lease_token)
        elif job_type == "TAG":
            _process_tag_job(job_id, lease_token)
        else:
            _mark_job_failed(job_id, f"Unsupported job type {job_type}", lease_token)


def _process_note_audio_job(job: dict) -> None:
    job_id = str(job["id"])
    output_path = note_audio_jobs.output_path(job_id)
    incoming_path = output_path.with_suffix(".wav.incoming")
    try:
        speech_options = SpeechOptions.model_validate(job.get("speech_options") or {})
        segments = segment_speech_text(
            str(job.get("text") or ""),
            mode=str(job.get("language_mode") or "auto"),
            max_chars=settings.tts_max_chars,
        )
        if not segments:
            raise ValueError("Die Notiz enthält keinen vorlesbaren Text.")
        audio_parts: list[bytes] = []
        for index, segment in enumerate(segments):
            if note_audio_jobs.is_cancel_requested(job_id):
                note_audio_jobs.finish_cancel(job_id)
                return
            note_audio_jobs.update(
                job_id,
                progress=max(2, round(index / len(segments) * 90)),
                phase=f"Abschnitt {index + 1} von {len(segments)} wird gesprochen",
            )
            audio_parts.append(
                tts_service.synthesize_wav(
                    segment.text,
                    voice=str(job.get("voice") or "standard"),
                    language=segment.language,
                    options=speech_options,
                )
            )
        if note_audio_jobs.is_cancel_requested(job_id):
            note_audio_jobs.finish_cancel(job_id)
            return
        note_audio_jobs.update(job_id, progress=94, phase="Audiodatei wird zusammengesetzt")
        incoming_path.write_bytes(merge_speech_audio(audio_parts, segments, options=speech_options))
        if not note_audio_jobs.complete(job_id, incoming_path):
            incoming_path.unlink(missing_ok=True)
            note_audio_jobs.finish_cancel(job_id)
            return
        logger.info("note audio export completed job_id=%s segments=%s", job_id, len(segments))
    except Exception as exc:  # noqa: BLE001 - native Piper/runtime errors become job failures
        incoming_path.unlink(missing_ok=True)
        if note_audio_jobs.is_cancel_requested(job_id):
            note_audio_jobs.finish_cancel(job_id)
            return
        if note_audio_jobs.get(job_id) is not None:
            note_audio_jobs.update(
                job_id,
                status="failed",
                phase="Audioexport fehlgeschlagen",
                error_message=_truncate_error(str(exc) or "Piper konnte die Audiodatei nicht erzeugen."),
                finished_at=_iso_now(),
                worker_id=None,
            )
        logger.exception("note audio export failed job_id=%s", job_id)


def _iso_now() -> str:
    return _now_utc().isoformat()


def _run_note_audio_job(job: dict, admission) -> None:
    with write_activity(admission=admission):
        _process_note_audio_job(job)


def _main_loop_error_backoff(consecutive_failures: int) -> float:
    """Wartezeit nach einem fehlgeschlagenen Loop-Durchlauf (exponentiell, gedeckelt)."""
    base = max(0.5, float(settings.worker_poll_interval_seconds))
    exponent = max(0, min(consecutive_failures - 1, 10))
    return min(MAIN_LOOP_ERROR_BACKOFF_MAX_SECONDS, base * 2**exponent)


def _mark_main_loop_alive() -> None:
    global _main_loop_tick
    _main_loop_tick = time.monotonic()


def _run_main_loop_watchdog(stop_event: threading.Event, *, stall_seconds: float, exit_process=os._exit) -> None:
    """Beendet den Prozess, wenn der Haupt-Loop zu lange keinen Durchlauf schafft.

    Die Job-Heartbeats laufen in eigenen Threads und halten die Health-Datei
    frisch, auch wenn der Haupt-Loop festhängt. Docker startet einen nur
    "unhealthy" gemeldeten Container aber nie neu - deshalb beendet der Wächter
    den Prozess selbst und überlässt den Neustart ``restart: unless-stopped``.
    """
    interval = max(0.01, min(30.0, stall_seconds / 10))
    while not stop_event.wait(interval):
        stalled = time.monotonic() - _main_loop_tick
        if stalled < stall_seconds:
            continue
        logger.critical(
            "worker main loop stalled seconds=%s limit=%s worker_id=%s - exiting for container restart",
            int(stalled), int(stall_seconds), WORKER_ID,
        )
        for handler in logging.getLogger().handlers:
            try:
                handler.flush()
            except Exception:  # noqa: BLE001 - Beenden darf am Logging nicht scheitern
                pass
        exit_process(MAIN_LOOP_STALL_EXIT_CODE)
        return


def _run_wiki_backfill(run_id: uuid.UUID, lease_token: uuid.UUID, admission) -> None:
    with write_activity(admission=admission):
        with _wiki_backfill_lease_heartbeat(run_id, lease_token):
            _process_wiki_backfill(run_id, lease_token)


def _dispatch_wiki_backfill(loop: "_MainLoopState") -> bool:
    """Startet höchstens einen Wiki-Backfill-Batch in eigener Spur.

    Ein Batch umfasst bis zu 50 LLM-Extraktionen; synchron im Haupt-Loop würde
    er Dokument-Dispatch, Posteingang und Wartung minutenlang blockieren.
    """
    from app.services.maintenance import MaintenanceActive, acquire_write_activity

    future = loop.wiki_future
    if future is not None:
        if not future.done():
            return False
        try:
            future.result()
        except Exception:
            logger.exception("wiki backfill worker lane failed")
        loop.wiki_future = None
    # Wie bisher nur bei freien Dokument-Spuren starten, damit OCR/Index Vorrang haben.
    if loop.document_dispatch.busy:
        return False
    if not _wiki_backfill_allowed(getattr(loop, "lane_check", None)):
        return False
    try:
        admission = acquire_write_activity()
    except MaintenanceActive:
        return False
    try:
        claimed = _claim_next_wiki_backfill()
        if claimed is None:
            admission.close()
            return False
        run_id, lease_token = claimed
        loop.wiki_future = loop.wiki_executor.submit(_run_wiki_backfill, run_id, lease_token, admission)
        return True
    except BaseException:
        admission.close()
        raise


def _summary_trigger(loop) -> str:
    return "manual" if getattr(loop, "summary_forced", False) else "schedule"


def _wiki_backfill_allowed(check: "_LaneCheck | None") -> bool:
    """„Nachts“ (Reiter „Hintergrund“): gestartete Wissensaufbau-Läufe warten aufs Nachtfenster."""
    if check is None or check.settings.background.wiki_backfill != "night":
        return True
    from app.services import background_schedule as schedule

    return schedule.in_night_window(schedule.local_now(), schedule.window_of(check.settings))


def _run_case_summary(owner_id: uuid.UUID, file_id: uuid.UUID, admission, kind: str = "summary") -> None:
    from app.services.case_file_briefing import CaseFileBriefingService
    from app.services.case_file_summary import CaseFileSummaryService

    service = CaseFileBriefingService if kind == "briefing" else CaseFileSummaryService
    with write_activity(admission=admission):
        with SessionLocal() as db:
            service(db, owner_id).generate(file_id)


def _dispatch_case_summary(loop: "_MainLoopState") -> bool:
    """Aktualisiert höchstens einen „Stand der Dinge“ oder ein Fakten-Briefing in eigener Spur.

    Angeforderte Briefings („Jetzt auswerten“) zuerst und ohne Prüfintervall, dann die
    geplanten Zusammenfassungen, dann die geplanten Briefings. Läuft nur, wenn Dokument-,
    Import- und Wiki-Spuren frei sind: Das lokale Modell braucht auf dem Pi Minuten.
    """
    from app.services import background_lanes
    from app.services import case_file_briefing
    from app.services.case_file_summary import next_due, planned_refresh
    from app.services.maintenance import MaintenanceActive, acquire_write_activity

    future = loop.summary_future
    if future is not None:
        if not future.done():
            return False
        file_id = loop.summary_file_id
        kind = getattr(loop, "summary_kind", "summary")
        try:
            future.result()
            logger.info("case %s refreshed file_id=%s", kind, file_id)
            _report_lane(background_lanes.tally, "case_summary", ok=True, trigger=_summary_trigger(loop))
            # Rückstand (z. B. nach dem ersten Start) zügig abarbeiten – weiterhin einzeln.
            loop.last_case_summary_check_at = 0.0
        except Exception as exc:  # noqa: BLE001 - KI-Ausfall darf den Worker nicht stören
            logger.warning("case %s refresh failed file_id=%s err=%s", kind, file_id, exc)
            _report_lane(background_lanes.tally, "case_summary", ok=False, error=exc, trigger=_summary_trigger(loop))
            # Fehlgeschlagene Auswertungen warten getrennt von Zusammenfassungen desselben Dossiers.
            key = ("briefing", file_id) if kind == "briefing" else file_id
            loop.summary_backoff[key] = time.monotonic() + CASE_SUMMARY_RETRY_SECONDS
        loop.summary_future = None
        loop.summary_file_id = None
    check = getattr(loop, "lane_check", None)
    if check is not None and "case_summary" in check.requested:
        # „Jetzt ausführen“: alle geänderten Dossiers einmal, ohne Zeitplan.
        check.requested.discard("case_summary")
        loop.summary_forced = True
        loop.last_case_summary_check_at = 0.0
    now = time.monotonic()
    periodic = now - loop.last_case_summary_check_at >= CASE_SUMMARY_CHECK_INTERVAL_SECONDS
    requests = now - getattr(loop, "last_briefing_request_check_at", 0.0) >= BRIEFING_REQUEST_CHECK_SECONDS
    if not periodic and not requests:
        return False
    if loop.document_dispatch.busy or (loop.wiki_future is not None and not loop.wiki_future.done()) \
            or _quotes_running(loop) \
            or any(not future.done() for future in loop.controlled_futures.values()):
        return False
    loop.last_briefing_request_check_at = now
    if periodic:
        loop.last_case_summary_check_at = now
    loop.summary_backoff = {key: until for key, until in loop.summary_backoff.items() if until > now}
    forced = getattr(loop, "summary_forced", False)
    kind = "briefing"
    try:
        with SessionLocal() as db:
            # Hier läuft gerade nichts: als laufend markierte Briefings sind verwaist.
            case_file_briefing.recover_orphans(db)
            due = case_file_briefing.next_requested(db)
            if due is None and periodic:
                kind = "summary"
                due = next_due(db, skip=frozenset(key for key in loop.summary_backoff if not isinstance(key, tuple)),
                               force=forced)
                if due is None:
                    allowed, night = case_file_briefing.schedule_allows(db, force=forced)
                    if allowed:
                        kind = "briefing"
                        due = case_file_briefing.next_due(
                            db, skip=frozenset(key[1] for key in loop.summary_backoff if isinstance(key, tuple)),
                            force=forced, night=night)
    except Exception:  # noqa: BLE001
        logger.exception("case summary check failed")
        return False
    if due is None:
        if periodic:
            loop.summary_forced = False
            _report_lane(lambda db: background_lanes.plan(db, "case_summary", **planned_refresh(db)))
        return False
    owner_id, file_id, reason = due
    try:
        admission = acquire_write_activity()
    except MaintenanceActive:
        return False
    try:
        loop.summary_future = loop.summary_executor.submit(_run_case_summary, owner_id, file_id, admission, kind)
        loop.summary_file_id = file_id
        loop.summary_kind = kind
        logger.info("case %s refresh started file_id=%s reason=%s", kind, file_id, reason)
        _report_lane(background_lanes.start, "case_summary")
        return True
    except BaseException:
        admission.close()
        raise


def _quotes_running(loop) -> bool:
    future = getattr(loop, "quotes_future", None)
    return future is not None and not future.done()


def _run_wiki_quotes(owner_id: uuid.UUID, document_id: uuid.UUID, admission) -> dict:
    from app.services import wiki_quotes

    with write_activity(admission=admission):
        with SessionLocal() as db:
            return wiki_quotes.extract(db, owner_id, document_id)


def _dispatch_wiki_quotes(loop: "_MainLoopState") -> bool:
    """„Fakten entnehmen“: höchstens ein Dokument gleichzeitig in eigener Spur.

    Das lokale Modell braucht auf dem Pi Minuten je Dokument. Es startet nur, wenn
    Dokumentarbeit, Wissensaufbau und „Stand der Dinge“ ruhen, damit Importe nie
    auf die KI warten. Gescheiterte Dokumente versucht der Lauf in einer späteren
    Runde erneut (siehe app.services.wiki_quotes).
    """
    from app.services import background_lanes, background_schedule as schedule, wiki_quotes
    from app.services.maintenance import MaintenanceActive, acquire_write_activity

    future = loop.quotes_future
    if future is not None:
        if not future.done():
            return False
        document_id = loop.quotes_document_id
        trigger = "manual" if loop.quotes_manual else "schedule"
        try:
            result = future.result()
        except Exception as exc:  # noqa: BLE001 - KI-Ausfall darf den Worker nicht stören
            logger.exception("wiki quotes failed document_id=%s", document_id)
            result = {"status": "failed", "error": str(exc)[:300]}
        if result.get("status") == "failed":
            logger.warning("wiki quotes failed document_id=%s err=%s", document_id, result.get("error"))
            loop.quotes_backoff[document_id] = time.monotonic() + WIKI_QUOTES_RETRY_SECONDS
            _report_lane(background_lanes.tally, "wiki_quotes", ok=False, error=result.get("error"), trigger=trigger)
        elif result.get("status") == "ok":
            logger.info("wiki quotes extracted document_id=%s quotes=%s", document_id, result.get("quotes"))
            _report_lane(background_lanes.tally, "wiki_quotes", ok=True, trigger=trigger)
        else:
            _report_lane(background_lanes.plan, "wiki_quotes", state="idle")
        loop.quotes_future = None
        loop.quotes_document_id = None
        # Rückstand zügig abarbeiten – weiterhin einzeln.
        loop.last_quotes_check_at = 0.0
    check = getattr(loop, "lane_check", None)
    if check is None:
        return False
    mode = check.settings.background.wiki_quotes
    window = schedule.window_of(check.settings)
    night = schedule.in_night_window(schedule.local_now(), window)
    requested_round = night and "wiki_quotes" in check.requested
    manual = night and (requested_round or check.quote_requests)
    automatic = mode == "immediate" or (mode == "night" and night)
    if not manual and not automatic:
        return False
    now = time.monotonic()
    interval = WIKI_QUOTES_REQUEST_CHECK_SECONDS if manual else WIKI_QUOTES_CHECK_INTERVAL_SECONDS
    if not requested_round and now - loop.last_quotes_check_at < interval:
        return False
    # Sicherung/Wartung und „Stand der Dinge“ (dasselbe lokale Modell) gehen immer vor.
    if (loop.summary_future is not None and not loop.summary_future.done()) \
            or any(not future.done() for future in loop.controlled_futures.values()):
        return False
    # Nur angeforderte Dokumente dürfen neben Dokumentarbeit vorgezogen werden.
    busy = loop.document_dispatch.busy or (loop.wiki_future is not None and not loop.wiki_future.done())
    if busy and not manual:
        return False
    loop.last_quotes_check_at = now
    loop.quotes_backoff = {key: until for key, until in loop.quotes_backoff.items() if until > now}
    try:
        with SessionLocal() as db:
            if requested_round:
                # Erst beim Öffnen des Fensters übernehmen und als Einzelaufträge
                # speichern. Ein Worker-Neustart verliert die Runde dadurch nicht.
                if not wiki_quotes.request_open(db, check.settings):
                    return False
                background_lanes.plan(db, "wiki_quotes", state="idle")
                check.requested.discard("wiki_quotes")
                check.quote_requests = True
            due = wiki_quotes.next_document(db, skip=loop.quotes_backoff, requested_only=True) if manual else None
            manual = due is not None
            if due is None and automatic and not busy:
                due = wiki_quotes.next_document(db, skip=loop.quotes_backoff, include_requested=False)
    except Exception:  # noqa: BLE001
        logger.exception("wiki quotes check failed")
        return False
    if due is None or ((manual or mode == "night") and not schedule.in_night_window(schedule.local_now(), window)):
        return False
    owner_id, document_id = due
    try:
        admission = acquire_write_activity()
    except MaintenanceActive:
        return False
    try:
        loop.quotes_future = loop.quotes_executor.submit(_run_wiki_quotes, owner_id, document_id, admission)
        loop.quotes_document_id = document_id
        loop.quotes_manual = manual
        logger.info("wiki quotes started document_id=%s", document_id)
        _report_lane(background_lanes.start, "wiki_quotes")
        return True
    except BaseException:
        admission.close()
        raise


class _MainLoopState:
    def __init__(self, document_dispatch: DocumentJobDispatcher) -> None:
        self.document_dispatch = document_dispatch
        self.audio_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="note-audio")
        self.wiki_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="wiki-backfill")
        self.summary_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="case-summary")
        self.summary_future: Future | None = None
        self.summary_file_id: uuid.UUID | None = None
        # Schlüssel: Dossier-ID (Zusammenfassung) oder ("briefing", Dossier-ID) (Fakten-Briefing).
        self.summary_backoff: dict = {}
        self.summary_kind = "summary"
        self.last_briefing_request_check_at = 0.0
        self.summary_forced = False
        self.quotes_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="wiki-quotes")
        self.quotes_future: Future | None = None
        self.quotes_document_id: uuid.UUID | None = None
        self.quotes_backoff: dict[uuid.UUID, float] = {}
        self.quotes_manual = False
        self.last_quotes_check_at = 0.0
        # Erste Prüfung erst nach einem Intervall: der Worker startet zuerst die Dokumentarbeit.
        self.last_case_summary_check_at = time.monotonic()
        self.controlled_futures: dict[str, Future] = {}
        self.audio_future: Future | None = None
        self.wiki_future: Future | None = None
        now = time.monotonic()
        self.last_user_cleanup_at = 0.0
        self.last_pdf_version_cleanup_at = 0.0
        self.last_backup_check_at = 0.0
        self.last_scanner_job_maintenance_at = 0.0
        self.last_scanner_job_cleanup_at = 0.0
        self.last_memory_log_at = now
        self.last_job_reclaim_at = now
        self.last_lane_snapshot_at = 0.0
        # Geplante Läufe zählen ab ihrem letzten Ende in der Datenbank (siehe _check_lanes).
        self.last_lane_due_check_at = 0.0
        self.lane_check: _LaneCheck | None = None


def _main_loop_iteration(loop: _MainLoopState) -> None:
    from app.services.maintenance import MaintenanceActive, acquire_write_activity, is_maintenance_active

    _submit_restarted_backup(loop)
    for kind, executor, handler in (
        ("preanalysis", _preanalysis_executor, _preanalyze_import_sources),
        ("cleanup", _cleanup_executor, _enhance_scanner_import_sources),
    ):
        future = loop.controlled_futures.get(kind)
        if future is not None and future.done() and not getattr(future, "pm_reported", False):
            future.pm_reported = True
            _report_import_prep_finished(future)
        if future is None or future.done():
            item = claim_queued([kind])
            if item:
                loop.controlled_futures[kind] = executor.submit(execute_activity, item, handler.activity_function)
                from app.services import background_lanes
                _report_lane(background_lanes.start, "import_prep")

    if is_maintenance_active():
        _touch_worker_health(state="maintenance")
        time.sleep(settings.worker_poll_interval_seconds)
        return
    # Nicht blockierend: Beginnt die Wartung genau jetzt, wartet der Loop nicht
    # die ganze Sicherung über auf die Schreibsperre, sondern dreht weiter.
    try:
        loop_admission = acquire_write_activity()
    except MaintenanceActive:
        _touch_worker_health(state="maintenance")
        time.sleep(settings.worker_poll_interval_seconds)
        return
    with write_activity(admission=loop_admission):
        loop.document_dispatch.dispatch()
        if loop.audio_future is not None and loop.audio_future.done():
            try:
                loop.audio_future.result()
            except Exception:
                logger.exception("note audio worker lane failed")
            loop.audio_future = None
        if loop.audio_future is None:
            try:
                audio_admission = acquire_write_activity()
            except MaintenanceActive:
                audio_admission = None
            if audio_admission is not None:
                try:
                    audio_job = note_audio_jobs.claim_next(WORKER_ID)
                except BaseException:
                    audio_admission.close()
                    raise
                if audio_job is None:
                    audio_admission.close()
                else:
                    loop.audio_future = loop.audio_executor.submit(_run_note_audio_job, audio_job, audio_admission)
        now_monotonic = time.monotonic()
        if now_monotonic - loop.last_pdf_version_cleanup_at >= 3600:
            loop.last_pdf_version_cleanup_at = now_monotonic
            from app.services.pdf_version_cleanup import cleanup_pdf_versions
            with SessionLocal() as cleanup_db:
                cleanup_pdf_versions(cleanup_db, settings.storage_path)
        if now_monotonic - loop.last_user_cleanup_at >= 60:
            loop.last_user_cleanup_at = now_monotonic
            from app.services.storage_cleanup import retry_user_cleanups
            with SessionLocal() as cleanup_db:
                retry_user_cleanups(cleanup_db)
        _touch_worker_health(state="idle")
        if now_monotonic - loop.last_job_reclaim_at >= JOB_RECLAIM_INTERVAL_SECONDS:
            loop.last_job_reclaim_at = now_monotonic
            _reclaim_orphaned_jobs()

        if now_monotonic - loop.last_memory_log_at >= WORKER_MEMORY_LOG_INTERVAL_SECONDS:
            loop.last_memory_log_at = now_monotonic
            _log_worker_memory()

        if now_monotonic - loop.last_scanner_job_maintenance_at >= SCANNER_JOB_MAINTENANCE_INTERVAL_SECONDS:
            loop.last_scanner_job_maintenance_at = now_monotonic
            _expire_stale_scanner_jobs()

        if now_monotonic - loop.last_scanner_job_cleanup_at >= SCANNER_JOB_CLEANUP_INTERVAL_SECONDS:
            loop.last_scanner_job_cleanup_at = now_monotonic
            _cleanup_old_scanner_jobs()

        if now_monotonic - loop.last_lane_due_check_at >= LANE_DUE_CHECK_SECONDS:
            loop.last_lane_due_check_at = now_monotonic
            loop.lane_check = _check_lanes()
            if loop.lane_check is not None:
                _run_due_lanes(loop.lane_check)

        if now_monotonic - loop.last_backup_check_at >= BACKUP_CHECK_INTERVAL_SECONDS:
            loop.last_backup_check_at = now_monotonic
            _run_backup_scheduler()

        if now_monotonic - loop.last_lane_snapshot_at >= LANE_SNAPSHOT_INTERVAL_SECONDS:
            loop.last_lane_snapshot_at = now_monotonic
            _snapshot_event_lanes()
            from app.services import background_lanes
            # Sammeleintrag der Aufräumarbeiten: zeigt, dass die Wartungsschleife lebt.
            _report_lane(background_lanes.finish, "maintenance", next_due_at=None, history=False)

        # Inbox-Ordner-Import (SMB-Scanordner): eingeworfene PDFs landen als
        # Posteingang-Einträge (Eigentümer = erster Admin, Ein-Benutzer-Betrieb).
        inbox_drop_file = _claim_next_import_inbox_pdf()
        if inbox_drop_file is not None:
            claimed_path, original_name, preview_path = inbox_drop_file
            _process_import_inbox_drop_file(claimed_path, original_name, preview_path)
            return

        _dispatch_wiki_backfill(loop)
        _dispatch_case_summary(loop)
        _dispatch_wiki_quotes(loop)
        time.sleep(settings.worker_poll_interval_seconds)


def _run_main_loop(loop: _MainLoopState, *, stop_event: threading.Event | None = None, iteration=None) -> None:
    """Haupt-Loop mit Fehlerabschirmung pro Durchlauf.

    Ein transienter Fehler (z. B. DB-Neustart, abgerissene Verbindung) beendet
    den Prozess nicht mehr. Sonst rissen alle laufenden Spuren mit ab und jeder
    Absturz verbrauchte einen Versuch der gerade laufenden Jobs - nach drei
    DB-Aussetzern endete ein gesundes Dokument als ``retry_limit``.
    """
    iteration = iteration or _main_loop_iteration
    consecutive_failures = 0
    while stop_event is None or not stop_event.is_set():
        _mark_main_loop_alive()
        try:
            iteration(loop)
        except Exception:
            consecutive_failures += 1
            delay = _main_loop_error_backoff(consecutive_failures)
            logger.exception(
                "worker main loop iteration failed failures=%s retry_in=%.1fs worker_id=%s",
                consecutive_failures, delay, WORKER_ID,
            )
            _touch_worker_health(state="degraded")
            if stop_event is not None:
                stop_event.wait(delay)
            else:
                time.sleep(delay)
            continue
        if consecutive_failures:
            logger.info("worker main loop recovered after failures=%s", consecutive_failures)
            consecutive_failures = 0


def run() -> None:
    logger.info(
        "worker started worker_id=%s poll_interval=%ss lease=%ss heartbeat=%ss storage=%s",
        WORKER_ID,
        settings.worker_poll_interval_seconds,
        settings.worker_job_lease_seconds,
        settings.worker_job_heartbeat_seconds,
        settings.storage_path,
    )
    _touch_worker_health(state="starting", force=True)
    from app.services import wiki_quotes
    from app.services.backup import BackupBusy, BackupService
    from app.services.background_activity import recover_interrupted
    recover_interrupted(["preanalysis", "cleanup"])
    try:
        with BackupService.acquire_operation():
            recover_interrupted(["backup"])
    except BackupBusy:
        pass
    _report_lane(wiki_quotes.recover_interrupted)
    _reclaim_orphaned_jobs()
    reclaimed_audio_jobs = note_audio_jobs.reclaim_running()
    if reclaimed_audio_jobs:
        logger.info("requeued interrupted note audio exports count=%s", reclaimed_audio_jobs)
    _log_worker_memory()
    # Schwere Nachbearbeitung eines Import-Drops läuft in eigenen Threads, damit
    # der frische Ingest den seriellen Haupt-Loop nicht blockiert. Zwei getrennte
    # Spuren, damit die langsame LLM-Voranalyse die schnelle, sichtbare
    # Bereinigung nicht aufhält (siehe _submit_post_ingest_work).
    global _backup_executor, _cleanup_executor, _preanalysis_executor
    _cleanup_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scan-cleanup")
    _preanalysis_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="preanalysis")
    _backup_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scheduled-backup")
    # Scanner-Dispatch läuft in einem eigenen Thread, damit UI-ausgelöste Scans
    # nicht hinter langlaufender OCR/Bereinigung/LLM-Voranalyse im seriellen
    # Haupt-Loop warten müssen (siehe _run_scanner_dispatch_loop).
    scanner_dispatch_stop = threading.Event()
    scanner_dispatch_thread = threading.Thread(
        target=_run_scanner_dispatch_loop,
        args=(scanner_dispatch_stop,),
        name="scanner-dispatch",
        daemon=True,
    )
    scanner_dispatch_thread.start()
    _mark_main_loop_alive()
    watchdog_stop = threading.Event()
    threading.Thread(
        target=_run_main_loop_watchdog,
        args=(watchdog_stop,),
        kwargs={"stall_seconds": settings.worker_main_loop_stall_seconds},
        name="main-loop-watchdog",
        daemon=True,
    ).start()
    loop = _MainLoopState(DocumentJobDispatcher(_claim_next_job, _process_claimed_document_job))
    _run_main_loop(loop)


if __name__ == "__main__":
    run()
