"""Reiter „Hintergrund“: alle Hintergrundläufe in Alltagssprache.

Liest die vom Worker gepflegten ``background_lanes`` plus die Datensicherung
(eigene Tabelle) und die Einstellungen. Zeitpunkte gehen roh an die Oberfläche, die
sie relativ formatiert („vor 12 Min.“); Ergebnisse werden hier zu Text, damit sie
überall gleich lauten.
"""
import logging
from datetime import datetime, timedelta, timezone

from app.services import background_lanes, background_schedule
from app.services.settings import SettingsService

logger = logging.getLogger("papermind.background")

# Der Worker gleicht die Wartung jede Minute ab; bleibt sie länger aus, hängt er.
MAINTENANCE_STALE_AFTER = timedelta(minutes=5)
WEEKDAYS = ["montags", "dienstags", "mittwochs", "donnerstags", "freitags", "samstags", "sonntags"]

LANES = [
    ("documents", "Dokumentverarbeitung",
     "Texterkennung, Schlagwörter und Suchindex für neue Dokumente.", "runs", "import", "Import"),
    ("import_prep", "Import-Vorbereitung",
     "Analysiert neue Dateien vor dem Import und bereinigt gescannte Seiten.", "runs", "import", "Import"),
    ("backup", "Datensicherung",
     "Sichert Datenbank und Dateien auf das eingestellte Ziel.", "runs", "backup", "Backup"),
    ("case_summary", "Stand der Dinge",
     "Fasst Dossiers mit dem lokalen Wissensmodell zusammen.", "runs", "local_ai", "KI-Anbieter"),
    ("wiki_backfill", "Wissensaufbau",
     "Wertet Dokumente für die Wissensbasis aus.", "runs", "wiki", "Wissen"),
    ("ocr_backfill", "OCR nachholen",
     "Macht Dokumente ohne Texterkennung nachträglich durchsuchbar.", "runs", "ai", "Texterkennung"),
    ("wiki_lint", "Wissensprüfung",
     "Prüft, ob Fakten der Wissensbasis noch durch Dokumente belegt sind, und markiert unbelegte als veraltet.",
     "runs", "wiki", "Wissen"),
    ("trash", "Papierkorb leeren",
     "Löscht Einträge endgültig, deren Aufbewahrungszeit im Papierkorb abgelaufen ist.",
     "runs", "document_details", "Dokumente"),
    ("maintenance", "Automatische Aufräumarbeiten",
     "Holt hängengebliebene Aufgaben zurück und räumt alte PDF-Versionen und Scan-Aufträge auf.",
     "maintenance", None, None),
]


def _count(value, one, many):
    value = int(value or 0)
    return f"{value} {one if value == 1 else many}"


def _with_failed(text, failed):
    return f"{text}, {failed} fehlgeschlagen" if failed else text


def _last(row, text=None):
    if row is None:
        return {}
    return {"started_at": row["last_started_at"], "finished_at": row["last_finished_at"],
            "status": row["last_status"], "text": text, "error": row["last_error"]}


def _documents(row, settings, now):
    summary = row["last_summary"] if row else {}
    done, failed, queued = (int(summary.get(name, 0)) for name in ("done", "failed", "queued"))
    text = _with_failed(f"24 Std.: {done} erledigt", failed) if done or failed else "In den letzten 24 Std. nichts zu tun"
    next_text = "läuft" if row and row["state"] == "running" else (
        f"{queued} in der Warteschlange" if queued else "beim nächsten Import")
    return {"schedule": "bei jedem Import", "last": _last(row, text), "next": {"text": next_text}}


def _import_prep(row, settings, now):
    summary = row["last_summary"] if row else {}
    text = _with_failed(_count(summary.get("updated"), "Datei vorbereitet", "Dateien vorbereitet"),
                        summary.get("failed")) if row and row["last_finished_at"] else None
    return {"schedule": "bei jedem Import", "last": _last(row, text), "next": {"text": "beim nächsten Import"}}


def _case_summary(row, settings, now):
    summary = row["last_summary"] if row else {}
    text = _with_failed(_count(summary.get("updated"), "Dossier aktualisiert", "Dossiers aktualisiert"),
                        summary.get("failed")) if row and row["last_finished_at"] else None
    night = settings.ollama.case_summary_schedule == "night"
    result = {"schedule": "nachts" if night else "kurz nach Änderungen", "last": _last(row, text)}
    if not settings.ollama.enabled:
        return {**result, "state": "off", "next": {"text": "lokale KI ist ausgeschaltet"}}
    if row and row["state"] == "running":
        return {**result, "next": {"text": "läuft"}}
    if night:
        local = background_schedule.local_now()
        if background_schedule.in_night_window(local):
            return {**result, "next": {"text": "läuft, sobald ein Dossier geändert ist"}}
        return {**result, "next": {"at": background_schedule.next_night_start(local)}}
    return {**result, "next": {"text": "kurz nach Änderungen an einem Dossier"}}


def _wiki_backfill(row, settings, now):
    summary = row["last_summary"] if row else {}
    if not settings.wiki.enabled:
        return {"state": "off", "last": _last(row), "next": {"text": "Wissen ist ausgeschaltet"}}
    processed, total = int(summary.get("processed") or 0), int(summary.get("total") or 0)
    text = _with_failed(_count(processed, "Dokument ausgewertet", "Dokumente ausgewertet"),
                        summary.get("failed")) if row and row["last_finished_at"] else None
    state = row["state"] if row else "idle"
    next_text = {
        "running": "läuft",
        "waiting": "wartet, bis Importe erledigt sind",
        "paused": "pausiert",
    }.get(state, "wenn du ihn unter „Wissen“ startest")
    progress = f"{processed} von {total} Dokumenten" if state in ("running", "waiting", "paused") and total else None
    return {"schedule": "auf Anforderung", "progress": progress, "last": _last(row, text), "next": {"text": next_text}}


def _ocr_backfill(row, settings, now):
    if not settings.documents.ocr_backfill_enabled:
        return {"state": "off", "schedule": "stündlich", "last": _last(row), "next": {"text": "ausgeschaltet"}}
    summary = row["last_summary"] if row else {}
    queued = int(summary.get("queued") or 0)
    text = (_count(queued, "Dokument eingereiht", "Dokumente eingereiht") if queued else "nichts zu tun") \
        if row and row["last_status"] == "ok" else None
    return {"schedule": "stündlich", "last": _last(row, text), "next": {"at": row["next_due_at"] if row else None}}


def _wiki_lint(row, settings, now):
    if not settings.wiki.enabled:
        return {"state": "off", "schedule": "täglich", "last": _last(row), "next": {"text": "Wissen ist ausgeschaltet"}}
    summary = row["last_summary"] if row else {}
    issues, fixed = int(summary.get("issues") or 0), int(summary.get("fixed") or 0)
    text = None
    if row and row["last_status"] == "ok":
        text = "keine Auffälligkeiten" if not issues else (
            _count(issues, "Auffälligkeit", "Auffälligkeiten")
            + (f", {_count(fixed, 'Fakt', 'Fakten')} als veraltet markiert" if fixed else ""))
    return {"schedule": "täglich", "last": _last(row, text), "next": {"at": row["next_due_at"] if row else None}}


def _trash(row, settings, now):
    days = int(settings.documents.trash_retention_days)
    if days <= 0:
        return {"state": "off", "schedule": "nie", "last": _last(row),
                "next": {"text": "Papierkorb wird nie automatisch geleert"}}
    summary = row["last_summary"] if row else {}
    documents, notes = int(summary.get("documents") or 0), int(summary.get("notes") or 0)
    text = None
    if row and row["last_status"] == "ok":
        parts = [part for part in (documents and _count(documents, "Dokument", "Dokumente"),
                                   notes and _count(notes, "Notiz", "Notizen")) if part]
        text = " und ".join(parts) + " endgültig gelöscht" if parts else "nichts abgelaufen"
    return {"schedule": f"stündlich · nach {days} Tagen", "last": _last(row, text),
            "next": {"at": row["next_due_at"] if row else None}}


def _maintenance(row, settings, now):
    if row is None or row["last_finished_at"] is None:
        return {"last": {}, "next": {"text": "laufend"}}
    if now - row["last_finished_at"] > MAINTENANCE_STALE_AFTER:
        return {"state": "stale", "last": _last(row, "Worker meldet sich nicht"), "next": {"text": "laufend"}}
    return {"schedule": "laufend", "last": _last(row, "alles in Ordnung"), "next": {"text": "laufend"}}


def _backup(db):
    from app.services.backup import BackupService

    status = BackupService(db).get_status()
    config = status["config"] or {}
    last = status["last_run"] or {}
    time = config.get("time") or "03:00"
    if config.get("frequency") == "weekly":
        schedule = f"{WEEKDAYS[int(config.get('weekday', 6)) % 7]} {time} Uhr"
    else:
        schedule = f"täglich {time} Uhr"
    raw = last.get("status")
    mapped = {"success": "ok", "skipped": "skipped", "failed": "failed", "running": None}.get(raw)
    text = {"success": "erfolgreich", "skipped": "übersprungen – nichts geändert"}.get(raw)
    result = {
        "state": "running" if status["is_running"] else ("failed" if raw == "failed" else "idle"),
        "schedule": schedule,
        "last": {"started_at": last.get("started_at"), "finished_at": last.get("finished_at"),
                 "status": mapped, "text": text, "error": background_lanes._error(last.get("error")) if raw == "failed" else None},
        "next": {"at": status["next_run_at"]},
    }
    if not config.get("enabled"):
        result.update(state="off", schedule=None, next={"text": "ausgeschaltet"})
    return result


BUILDERS = {
    "documents": _documents, "import_prep": _import_prep, "case_summary": _case_summary,
    "wiki_backfill": _wiki_backfill, "ocr_backfill": _ocr_backfill, "wiki_lint": _wiki_lint,
    "trash": _trash, "maintenance": _maintenance,
}


def overview(db, *, now=None):
    now = now or datetime.now(timezone.utc)
    settings = SettingsService(db).get_settings()
    stored = background_lanes.rows(db)
    lanes = []
    for key, label, description, group, category, category_label in LANES:
        row = stored.get(key)
        try:
            built = _backup(db) if key == "backup" else BUILDERS[key](row, settings, now)
        except Exception as exc:  # noqa: BLE001 - eine kaputte Zeile darf den Reiter nicht leeren
            logger.warning("background overview lane failed key=%s err=%s", key, exc)
            built = {"state": "unknown", "last": {}, "next": {}}
        state = built.pop("state", None) or (row["state"] if row else "unknown")
        lanes.append({
            "key": key, "label": label, "description": description, "group": group,
            "state": state, "failures_in_row": row["failures_in_row"] if row else 0,
            "settings_category": category, "settings_label": category_label,
            **built,
        })
    start, end = background_schedule.NIGHT_START_HOUR, background_schedule.NIGHT_END_HOUR
    return {"lanes": lanes, "night_window": f"{start:02d}:00–{end:02d}:00 Uhr", "generated_at": now}
