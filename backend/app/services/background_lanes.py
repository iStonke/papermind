"""Zustand der Hintergrundläufe: der Worker meldet, der Reiter „Hintergrund“ liest.

Je Lauf („Spur“) eine Zeile in ``background_lanes``: Zeitpunkte, Ergebnis als
Zählwerte und ein gekürzter Fehlertext – nie Titel oder Inhalte, denn die Tabelle
ist systemweit und für Administratoren lesbar.

Abgeschlossene Läufe landen zusätzlich in ``background_runs`` (Verlauf, je Lauf die
letzten ``HISTORY_KEEP``). Die Meldefunktionen committen selbst. Der Worker ruft sie über ``report`` auf, das
jeden Fehler schluckt: Protokollierung darf keinen Lauf abbrechen.
"""
import json
import logging
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

logger = logging.getLogger("papermind.background")

ERROR_CHARS = 300
# Einzelne Dossier-Läufe gehören zur selben Runde, solange zwischen ihnen keine zwei Stunden liegen.
TALLY_GAP = timedelta(hours=2)
HISTORY_KEEP = 50
# Ab so vielen Fehlschlägen in Folge: Hinweis auf der Übersicht und einmalig ein Alarm.
WARN_AFTER_FAILURES = 3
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


def _record(db, key, *, started_at, finished_at, status, summary, error, trigger, continue_after=None):
    """Verlaufseintrag schreiben; ``continue_after`` setzt die Runde fort, die dann endete."""
    params = {"key": key, "started_at": started_at, "finished_at": finished_at, "status": status,
              "summary": json.dumps(summary or {}), "error": _error(error),
              "trigger": trigger}
    if continue_after is not None:
        updated = db.execute(text("""
            UPDATE background_runs SET finished_at=:finished_at, status=:status,
                   summary=CAST(:summary AS jsonb), error=coalesce(CAST(:error AS text), error)
            WHERE id=(SELECT id FROM background_runs WHERE key=:key ORDER BY finished_at DESC LIMIT 1)
              AND finished_at=:previous
        """), {**params, "previous": continue_after}).rowcount
        if updated:
            return
    db.execute(text("""
        INSERT INTO background_runs (key, started_at, finished_at, status, summary, error, trigger)
        SELECT CAST(:key AS varchar), CAST(:started_at AS timestamptz), CAST(:finished_at AS timestamptz),
               CAST(:status AS varchar), CAST(:summary AS jsonb), CAST(:error AS text), CAST(:trigger AS varchar)
        WHERE NOT EXISTS (SELECT 1 FROM background_runs
                          WHERE key=CAST(:key AS varchar) AND finished_at=CAST(:finished_at AS timestamptz))
    """), params)
    db.execute(text("""
        DELETE FROM background_runs WHERE key=:key AND id NOT IN (
            SELECT id FROM background_runs WHERE key=:key ORDER BY finished_at DESC LIMIT :keep)
    """), {"key": key, "keep": HISTORY_KEEP})


def record(db, key, *, finished_at, status, summary=None, error=None, started_at=None, trigger="schedule"):
    """Verlaufseintrag für Läufe mit eigener Tabelle (z. B. Wissensaufbau); doppelte Enden zählen einmal."""
    _record(db, key, started_at=started_at, finished_at=finished_at, status=status, summary=summary,
            error=error, trigger=trigger)
    db.commit()


def runs(db, key, *, limit=20):
    return db.execute(text("""
        SELECT started_at, finished_at, status, summary, error, trigger FROM background_runs
        WHERE key=:key ORDER BY finished_at DESC LIMIT :limit
    """), {"key": key, "limit": limit}).mappings().all()


def _alert(key, error, failures):
    """Einmaliger Alarm über den Webhook der Datensicherung (falls eingerichtet)."""
    def send():
        try:
            from app.services.background_overview import label_of
            from app.services.backup import BackupService

            BackupService._send_alert(
                "background_failing",
                f"Hintergrundlauf „{label_of(key)}“ ist {failures}-mal in Folge fehlgeschlagen: {_error(error) or 'unbekannter Fehler'}",
            )
        except Exception as exc:  # noqa: BLE001 - Alarm ist Zusatz
            logger.warning("background alert failed key=%s err=%s", key, exc)

    threading.Thread(target=send, name="background-alert", daemon=True).start()


def _started_at(previous):
    return previous["last_started_at"] if previous and previous["state"] == "running" else None


def finish(db, key, *, status="ok", summary=None, error=None, next_due_at=_KEEP, now=None, trigger="schedule",
           history=True):
    """Ende eines Laufs. ``status``: ok | failed | skipped. ``trigger``: schedule | manual."""
    previous = row(db, key)
    failures = (previous["failures_in_row"] if previous else 0) + 1 if status == "failed" else 0
    now = now or _now()
    if history:
        _record(db, key, started_at=_started_at(previous), finished_at=now, status=status, summary=summary,
                error=error, trigger=trigger)
    values = {
        "state": "failed" if status == "failed" else "idle",
        "last_finished_at": now,
        "last_status": status,
        "last_summary": summary or {},
        "last_error": _error(error) if status == "failed" else None,
        "failures_in_row": failures,
    }
    if next_due_at is not _KEEP:
        values["next_due_at"] = next_due_at
    _upsert(db, key, values)
    if failures == WARN_AFTER_FAILURES:
        _alert(key, error, failures)


def tally(db, key, *, ok, error=None, next_due_at=_KEEP, now=None, trigger="schedule"):
    """Ende eines Teillaufs, der mit vorherigen zu einer Runde zusammengezählt wird.

    Beispiel: Der „Stand der Dinge“ aktualisiert nachts Dossier für Dossier; angezeigt
    wird „14 Dossiers aktualisiert“ für die ganze Nacht.
    """
    now = now or _now()
    previous = row(db, key)
    summary = {"updated": 0, "failed": 0}
    continues = bool(previous and previous["last_finished_at"] and now - previous["last_finished_at"] < TALLY_GAP)
    if continues:
        summary.update({name: int(previous["last_summary"].get(name, 0)) for name in summary})
    summary["updated" if ok else "failed"] += 1
    # Im Verlauf eine Zeile je Runde: fehlgeschlagen nur, wenn gar nichts gelang.
    _record(db, key, started_at=_started_at(previous), finished_at=now,
            status="failed" if not summary["updated"] else "ok", summary=summary, error=error, trigger=trigger,
            continue_after=previous["last_finished_at"] if continues else None)
    finish(db, key, status="ok" if ok else "failed", summary=summary, error=error, next_due_at=next_due_at, now=now,
           history=False)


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
