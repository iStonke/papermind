"""Hintergrundlauf „Fakten entnehmen“ (``wiki_quotes``).

Das lokale Sprachmodell sucht je Dokument wörtliche, wichtige Zitate heraus; sie
sind die Grundlage der Dossier-Fakten. Früher lief das mitten im Wissensaufbau
mit 90 Sekunden Zeitlimit – auf dem Pi scheiterte es dort still und wurde nie
wiederholt. Jetzt:

* ein Dokument pro Durchgang, Dossier-Dokumente zuerst, neueste zuerst;
* Ergebnis je Dokument in ``wiki_quote_extractions`` (ok / gescheitert mit Grund);
* Gescheiterte frühestens nach ``RETRY_AFTER`` erneut, höchstens ``MAX_ATTEMPTS``
  Versuche je Text und Modell („Jetzt ausführen“ überspringt nur die Wartezeit);
* „Jetzt auswerten“ im Dossier stellt dessen Dokumente in ``wiki_quote_requests``
  nach vorn, auch nach ausgeschöpften Versuchen. Manuelle Anforderungen
  werden nur im Nachtfenster abgearbeitet.
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.models.document import Document
from app.services.settings import SettingsService
from app.services.wiki_extraction import WIKI_EXTRACTION_PROMPT_VERSION, WikiClaimExtractionService

logger = logging.getLogger("papermind.wiki.quotes")

MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(hours=6)

# Aktuell ausgewertet: derselbe Text mit der aktuellen Anweisung (ältere Anweisungen
# kennen etwa keine Bezeichnungen). Dieselbe Bedingung nutzt case_file_facts.
CURRENT = "q.text_hash IS NOT DISTINCT FROM d.text_hash AND q.prompt_version IS NOT DISTINCT FROM :prompt_version"
# Dokumente, die (wieder) dran sind. :force überspringt die Wartezeit nach Fehlern.
_OPEN = f"""
    d.is_deleted = false AND d.embedding_status = 'done'
    AND EXISTS (SELECT 1 FROM doc_chunks c WHERE c.doc_id = d.id)
    AND (q.document_id IS NULL
         OR NOT ({CURRENT})
         OR (q.status = 'failed'
             AND (q.attempts < :max_attempts OR q.model IS DISTINCT FROM :model)
             AND (:force OR q.attempted_at < now() - CAST(:retry_after AS interval))))
"""
# Ausdrücklich angefordert („Jetzt auswerten“): alles, was nicht schon zum aktuellen Text passt.
_REQUESTED = f"""
    r.document_id IS NOT NULL AND d.is_deleted = false AND d.embedding_status = 'done'
    AND EXISTS (SELECT 1 FROM doc_chunks c WHERE c.doc_id = d.id)
    AND NOT (q.status IS NOT DISTINCT FROM 'ok' AND {CURRENT})
"""
NEXT = f"""
    SELECT d.id, d.owner_id FROM documents d
    LEFT JOIN wiki_quote_extractions q ON q.document_id = d.id
    LEFT JOIN wiki_quote_requests r ON r.document_id = d.id
    WHERE ((NOT :requested_only AND {_OPEN}) OR ({_REQUESTED}))
      AND (:include_requested OR r.document_id IS NULL)
      AND NOT (d.id = ANY(CAST(:skip AS uuid[])))
      AND (CAST(:owner AS uuid) IS NULL OR d.owner_id = CAST(:owner AS uuid))
    ORDER BY r.requested_at NULLS LAST,
             EXISTS (SELECT 1 FROM case_file_links l WHERE l.document_id = d.id) DESC,
             d.created_at DESC, d.id
    LIMIT 1
"""
PENDING = f"""
    SELECT count(*) FROM documents d
    LEFT JOIN wiki_quote_extractions q ON q.document_id = d.id
    LEFT JOIN wiki_quote_requests r ON r.document_id = d.id
    WHERE ({_OPEN}) OR ({_REQUESTED})
"""
# Anfordern: nur Dokumente mit Text, deren aktueller Text noch nicht ausgewertet ist.
REQUEST = f"""
    INSERT INTO wiki_quote_requests (document_id, owner_id)
    SELECT d.id, d.owner_id FROM documents d
    LEFT JOIN wiki_quote_extractions q ON q.document_id = d.id
    WHERE d.owner_id = :owner AND d.id = ANY(CAST(:ids AS uuid[])) AND d.is_deleted = false
      AND EXISTS (SELECT 1 FROM doc_chunks c WHERE c.doc_id = d.id)
      AND NOT (q.status IS NOT DISTINCT FROM 'ok' AND {CURRENT})
    ON CONFLICT (document_id) DO NOTHING
"""
REQUEST_OPEN = f"""
    INSERT INTO wiki_quote_requests (document_id, owner_id)
    SELECT d.id, d.owner_id FROM documents d
    LEFT JOIN wiki_quote_extractions q ON q.document_id = d.id
    WHERE ({_OPEN})
    ON CONFLICT (document_id) DO NOTHING
"""
RECORD = """
    INSERT INTO wiki_quote_extractions
        (document_id, owner_id, status, text_hash, model, quote_count, attempts, last_error, attempted_at,
         duration_seconds, prompt_version)
    VALUES (:document_id, :owner_id, CAST(:status AS varchar), :text_hash, :model, :quote_count,
            CASE WHEN CAST(:status AS varchar) = 'failed' THEN 1 ELSE 0 END, :error, now(), :duration,
            :prompt_version)
    ON CONFLICT (document_id) DO UPDATE SET
        attempts = CASE
            WHEN excluded.status = 'ok' THEN 0
            WHEN wiki_quote_extractions.text_hash IS DISTINCT FROM excluded.text_hash
              OR wiki_quote_extractions.model IS DISTINCT FROM excluded.model
              OR wiki_quote_extractions.prompt_version IS DISTINCT FROM excluded.prompt_version THEN 1
            ELSE wiki_quote_extractions.attempts + 1 END,
        status = excluded.status, text_hash = excluded.text_hash, model = excluded.model,
        quote_count = excluded.quote_count, last_error = excluded.last_error, attempted_at = now(),
        duration_seconds = excluded.duration_seconds, prompt_version = excluded.prompt_version
"""


def unavailable(settings) -> str | None:
    """Warum der Lauf nicht arbeiten kann – oder None."""
    if not settings.wiki.enabled:
        return "Wissen ist ausgeschaltet."
    if not settings.wiki.llm_claim_extraction:
        return "Die Entnahme von Fakten ist ausgeschaltet."
    if not settings.ollama.enabled:
        return "Die lokale KI ist ausgeschaltet."
    if not str(settings.ollama.model or "").strip():
        return "Kein lokales Modell eingestellt."
    return None


def _params(model: str, *, force: bool = False) -> dict:
    return {"max_attempts": MAX_ATTEMPTS, "model": model, "force": force,
            "prompt_version": WIKI_EXTRACTION_PROMPT_VERSION,
            "retry_after": f"{int(RETRY_AFTER.total_seconds())} seconds"}


def next_document(db: Session, *, force: bool = False, skip=(), owner_id=None,
                  requested_only: bool = False, include_requested: bool = True) -> tuple[uuid.UUID, uuid.UUID] | None:
    """(owner_id, document_id) des nächsten offenen Dokuments – systemweit (Worker-Sitzung),
    mit ``owner_id`` nur für einen Besitzer. Außerhalb des Nachtfensters bleiben
    angemeldete Dokumente auch beim automatischen Sofortmodus zurückgestellt."""
    settings = SettingsService(db).get_settings()
    if unavailable(settings):
        return None
    row = db.execute(text(NEXT), {**_params(settings.ollama.model, force=force), "requested_only": requested_only,
                                  "include_requested": include_requested,
                                  "skip": [str(item) for item in skip], "owner": owner_id}).first()
    return (row.owner_id, row.id) if row else None


def has_requests(db: Session) -> bool:
    """Gibt es angeforderte Dokumente? (Worker-Sitzung, systemweit)"""
    return bool(db.execute(text("SELECT EXISTS (SELECT 1 FROM wiki_quote_requests)")).scalar())


def request_open(db: Session, settings) -> bool:
    """Eine manuelle Runde als dauerhafte Einzelanforderungen vormerken."""
    if unavailable(settings):
        return False
    db.execute(text(REQUEST_OPEN), _params(settings.ollama.model, force=True))
    return True


def recover_interrupted(db: Session) -> None:
    """Beim Worker-Start bleibt der Auftrag erhalten, ein alter Startmarker verfällt."""
    db.execute(text("UPDATE wiki_quote_requests SET started_at = NULL WHERE started_at IS NOT NULL"))
    db.execute(text("UPDATE background_lanes SET state = 'idle' WHERE key = 'wiki_quotes' AND state = 'running'"))
    db.commit()


def request(db: Session, owner_id, document_ids) -> int:
    """„Jetzt auswerten“: Dokumente nach vorn stellen. Ergebnis: Anzahl neu angeforderter."""
    ids = [str(item) for item in document_ids]
    if not ids:
        return 0
    return db.execute(text(REQUEST), {"owner": owner_id, "ids": ids,
                                      "prompt_version": WIKI_EXTRACTION_PROMPT_VERSION}).rowcount or 0


def pending_count(db: Session, settings=None) -> int:
    settings = settings or SettingsService(db).get_settings()
    if unavailable(settings):
        return 0
    return int(db.execute(text(PENDING), _params(settings.ollama.model, force=True)).scalar() or 0)


def _snapshot(document: Document):
    """Nur die Felder, die die Entnahme liest – damit keine Transaktion offen bleibt,
    solange das Modell rechnet (das dauert auf dem Pi Minuten)."""
    chunks = [SimpleNamespace(id=chunk.id, text=chunk.text, chunk_index=chunk.chunk_index,
                              page_from=chunk.page_from, page_to=chunk.page_to)
              for chunk in document.chunks]
    return SimpleNamespace(id=document.id, display_name=document.display_name,
                           original_filename=document.original_filename), chunks


def record(db: Session, *, owner_id, document_id, status, text_hash, model, quote_count=0, error=None,
           duration=None) -> None:
    db.execute(text(RECORD), {"document_id": document_id, "owner_id": owner_id, "status": status,
                              "text_hash": text_hash, "model": (model or "")[:160] or None,
                              "quote_count": quote_count, "error": (error or None) and error[:500],
                              "duration": None if duration is None else int(round(duration)),
                              "prompt_version": WIKI_EXTRACTION_PROMPT_VERSION})
    # Eine Anforderung gilt mit dem Versuch als erledigt – auch wenn er scheitert.
    db.execute(text("DELETE FROM wiki_quote_requests WHERE document_id = :document_id"), {"document_id": document_id})


def extract(db: Session, owner_id: uuid.UUID, document_id: uuid.UUID) -> dict:
    """Zitate eines Dokuments entnehmen und den Ausgang festhalten.

    Ergebnis: {"status": "ok"|"failed"|"skipped", "quotes": n, "error": …}."""
    from app.services.wiki import WikiService

    settings = SettingsService(db).get_settings()
    reason = unavailable(settings)
    document = db.execute(
        select(Document).where(Document.id == document_id, Document.owner_id == owner_id)
        .options(selectinload(Document.chunks))
    ).scalar_one_or_none()
    if reason or document is None or document.is_deleted:
        db.rollback()
        return {"status": "skipped", "quotes": 0, "error": reason}
    text_hash = document.text_hash
    snapshot, chunks = _snapshot(document)
    model = settings.ollama.model
    service = WikiClaimExtractionService(base_url=settings.ollama.base_url, model=model,
                                         timeout_seconds=settings.ollama.timeout_seconds)
    # Für den Fakten-Reiter: An diesem angeforderten Dokument arbeitet das Modell gerade.
    db.execute(text("UPDATE wiki_quote_requests SET started_at = now() WHERE document_id = :id"), {"id": document_id})
    db.commit()
    started = time.monotonic()
    result = service.extract(snapshot, chunks)
    duration = time.monotonic() - started
    if not result.ok:
        record(db, owner_id=owner_id, document_id=document_id, status="failed", text_hash=text_hash,
               model=model, error=result.error, duration=duration)
        db.commit()
        return {"status": "failed", "quotes": 0, "error": result.error}
    if result.claims:
        WikiService(db, owner_id).refresh_document(document_id, commit=False, quotes=result)
    record(db, owner_id=owner_id, document_id=document_id, status="ok", text_hash=text_hash,
           model=model, quote_count=len(result.claims), duration=duration)
    db.commit()
    return {"status": "ok", "quotes": len(result.claims), "error": None}
