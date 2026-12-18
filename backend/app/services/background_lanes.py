"""Zustand der Hintergrundläufe: der Worker meldet, der Reiter „Hintergrund“ liest.

Je Lauf („Spur“) eine Zeile in ``background_lanes``: Zeitpunkte, Ergebnis als
Zählwerte und ein gekürzter Fehlertext – nie Titel oder Inhalte, denn die Tabelle
ist systemweit und für Administratoren lesbar.

Die Meldefunktionen committen selbst. Der Worker ruft sie über ``report`` auf, das
jeden Fehler schluckt: Protokollierung darf keinen Lauf abbrechen.
"""
import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

logger = logging.getLogger("papermind.background")

ERROR_CHARS = 300
# Einzelne Dossier-Läufe gehören zur selben Runde, solange zwischen ihnen keine zwei Stunden liegen.
TALLY_GAP = timedelta(hours=2)
_KEEP = object()


def _now():
    return datetime.now(timezone.utc)


def _error(value):
    value = " ".join(str(value or "").split())
    return value[:ERROR_CHARS] or None


def _upsert(db, key, values):
    columns = ", ".join(values)
    params = ", ".join(f":{name}" for name in values)
    updates = ", ".join(f"{name}=EXCLUDED.{name}" for name in values)
    payload = {name: json.dumps(value) if name == "last_summary" else value for name, value in values.items()}
    casts = params.replace(":last_summary", "CAST(:last_summary AS jsonb)")
    db.execute(text(f"""
        INSERT INTO background_lanes (key, {columns}, updated_at) VALUES (:key, {casts}, now())
        ON CONFLICT (key) DO UPDATE SET {updates}, updated_at=now()
    """), {"key": key, **payload})
    db.commit()


def row(db, key):
    return db.execute(text("SELECT * FROM background_lanes WHERE key=:key"), {"key": key}).mappings().first()


def rows(db):
    return {item["key"]: item for item in db.execute(text("SELECT * FROM background_lanes")).mappings().all()}


def start(db, key, *, now=None):
    _upsert(db, key, {"state": "running", "last_started_at": now or _now()})


def finish(db, key, *, status="ok", summary=None, error=None, next_due_at=_KEEP, now=None):
    """Ende eines Laufs. ``status``: ok | failed | skipped."""
    previous = row(db, key)
    failures = (previous["failures_in_row"] if previous else 0) + 1 if status == "failed" else 0
    values = {
        "state": "failed" if status == "failed" else "idle",
        "last_finished_at": now or _now(),
        "last_status": status,
        "last_summary": summary or {},
        "last_error": _error(error) if status == "failed" else None,
        "failures_in_row": failures,
    }
    if next_due_at is not _KEEP:
        values["next_due_at"] = next_due_at
    _upsert(db, key, values)


def tally(db, key, *, ok, error=None, next_due_at=_KEEP, now=None):
    """Ende eines Teillaufs, der mit vorherigen zu einer Runde zusammengezählt wird.

    Beispiel: Der „Stand der Dinge“ aktualisiert nachts Dossier für Dossier; angezeigt
    wird „14 Dossiers aktualisiert“ für die ganze Nacht.
    """
    now = now or _now()
    previous = row(db, key)
    summary = {"updated": 0, "failed": 0}
    if previous and previous["last_finished_at"] and now - previous["last_finished_at"] < TALLY_GAP:
        summary.update({name: int(previous["last_summary"].get(name, 0)) for name in summary})
    summary["updated" if ok else "failed"] += 1
    finish(db, key, status="ok" if ok else "failed", summary=summary, error=error, next_due_at=next_due_at, now=now)


def plan(db, key, *, state=None, next_due_at=_KEEP):
    """Nur Zustand und/oder nächsten Termin setzen (z. B. „aus“ oder „ab 01:00“)."""
    values = {}
    if state is not None:
        values["state"] = state
    if next_due_at is not _KEEP:
        values["next_due_at"] = next_due_at
    if values:
        _upsert(db, key, values)


def snapshot(db, key, *, state, summary, last_finished_at=None, last_status=None, next_due_at=None):
    """Zustand eines ereignisgetriebenen Laufs, abgeleitet aus seinen eigenen Tabellen."""
    _upsert(db, key, {"state": state, "last_summary": summary, "last_finished_at": last_finished_at,
                      "last_status": last_status, "next_due_at": next_due_at})


def report(session_factory, function, *args, **kwargs):
    """Meldung aus dem Worker: eigene Sitzung, Fehler nur ins Log."""
    try:
        with session_factory() as db:
            function(db, *args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - Protokollierung darf den Worker nie stören
        logger.warning("background lane report failed function=%s err=%s", getattr(function, "__name__", function), exc)


def request(db, key):
    """„Jetzt ausführen“: der Worker startet den Lauf bei nächster Gelegenheit.

    Läuft er schon, bleibt es dabei. Liefert den Zustand danach.
    """
    state = db.execute(text("""
        INSERT INTO background_lanes (key, state, updated_at) VALUES (:key, 'requested', now())
        ON CONFLICT (key) DO UPDATE SET state='requested', updated_at=now()
            WHERE background_lanes.state <> 'running'
        RETURNING state
    """), {"key": key}).scalar()
    db.commit()
    return state or "running"
