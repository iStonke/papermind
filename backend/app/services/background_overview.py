"""Reiter „Hintergrund“: alle Hintergrundläufe in Alltagssprache.

Liest die vom Worker gepflegten ``background_lanes`` plus die Datensicherung
(eigene Tabelle) und die Einstellungen. Zeitpunkte gehen roh an die Oberfläche, die
sie relativ formatiert („vor 12 Min.“); Ergebnisse werden hier zu Text, damit sie
überall gleich lauten.
"""
import logging
from datetime import datetime, timedelta, timezone

from app.core.errors import BadRequestError, NotFoundError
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
     "Fasst Dossiers mit dem lokalen Wissensmodell zusammen und wertet ihre Fakten aus.", "runs", "local_ai",
     "KI-Anbieter"),
    ("wiki_backfill", "Wissensaufbau",
     "Wertet Dokumente für die Wissensbasis aus.", "runs", "wiki", "Wissen"),
    ("wiki_quotes", "Fakten entnehmen",
     "Sucht mit dem lokalen Modell wichtige wörtliche Zitate in Dokumenten heraus – die Fakten der Dossiers.",
     "runs", "local_ai", "KI-Anbieter"),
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


# Zeitplan-Auswahl je Lauf (Einstellung background.<key>).
SCHEDULE_OPTIONS = {
    "case_summary": [("night", "Nachts"), ("immediate", "Kurz nach Änderungen"), ("off", "Nur auf Anforderung")],
    "ocr_backfill": [("hourly", "Stündlich"), ("night", "Nachts, stündlich"), ("off", "Aus")],
    "wiki_backfill": [("immediate", "Sofort"), ("night", "Nachts")],
    "wiki_lint": [("night", "Nachts"), ("off", "Aus")],
    "wiki_quotes": [("night", "Nachts"), ("immediate", "Sobald der Worker frei ist"), ("off", "Nur auf Anforderung")],
}
REQUESTED_TEXT = "startet, sobald Dokumentarbeit frei ist"


def _count(value, one, many):
    value = int(value or 0)
    return f"{value} {one if value == 1 else many}"


def _with_failed(text, failed):
    return f"{text}, {failed} fehlgeschlagen" if failed else text


def run_text(key, summary, status):
    """Ergebnis eines Laufs in Alltagssprache – für „Zuletzt …“ und den Verlauf."""
    summary = summary or {}
    number = lambda name: int(summary.get(name) or 0)  # noqa: E731
    counted = {
        "import_prep": ("updated", "Datei vorbereitet", "Dateien vorbereitet"),
        "case_summary": ("updated", "Dossier aktualisiert", "Dossiers aktualisiert"),
        "wiki_backfill": ("processed", "Dokument ausgewertet", "Dokumente ausgewertet"),
        "wiki_quotes": ("updated", "Dokument ausgewertet", "Dokumente ausgewertet"),
    }
    if key in counted:
        name, one, many = counted[key]
        return _with_failed(_count(number(name), one, many), number("failed"))
    if status != "ok":
        return None
    if key == "ocr_backfill":
        queued = number("queued")
        return _count(queued, "Dokument eingereiht", "Dokumente eingereiht") if queued else "nichts zu tun"
    if key == "wiki_lint":
        issues, fixed = number("issues"), number("fixed")
        if not issues:
            return "keine Auffälligkeiten"
        return _count(issues, "Auffälligkeit", "Auffälligkeiten") + (
            f", {_count(fixed, 'Fakt', 'Fakten')} als veraltet markiert" if fixed else "")
    if key == "trash":
        documents, notes = number("documents"), number("notes")
        parts = [part for part in (documents and _count(documents, "Dokument", "Dokumente"),
                                   notes and _count(notes, "Notiz", "Notizen")) if part]
        return " und ".join(parts) + " endgültig gelöscht" if parts else "nichts abgelaufen"
    return None


def _row_text(key, row):
    return run_text(key, row["last_summary"], row["last_status"]) if row and row["last_finished_at"] else None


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
    return {"schedule": "bei jedem Import", "last": _last(row, _row_text("import_prep", row)), "next": {"text": "beim nächsten Import"}}


def _case_summary(row, settings, now):
    mode = settings.background.case_summary
    result = {"last": _last(row, _row_text("case_summary", row)), "can_run_now": bool(settings.ollama.enabled)}
    if not settings.ollama.enabled:
        return {**result, "state": "off", "next": {"text": "lokale KI ist ausgeschaltet"}}
    if row and row["state"] == "running":
        return {**result, "next": {"text": "läuft"}}
    if mode == "off":
        return {**result, "state": "off", "next": {"text": "nur über „Neu erstellen“ oder „Jetzt ausführen“"}}
    if mode == "night":
        local = background_schedule.local_now()
        window = background_schedule.window_of(settings)
        if background_schedule.in_night_window(local, window):
            return {**result, "next": {"text": "läuft, sobald ein Dossier geändert ist"}}
        return {**result, "next": {"at": background_schedule.next_night_start(local, window)}}
    return {**result, "next": {"text": "kurz nach Änderungen an einem Dossier"}}


def _wiki_backfill(row, settings, now):
    summary = row["last_summary"] if row else {}
    if not settings.wiki.enabled:
        return {"state": "off", "last": _last(row), "next": {"text": "Wissen ist ausgeschaltet"}}
    processed, total = int(summary.get("processed") or 0), int(summary.get("total") or 0)
    text = _row_text("wiki_backfill", row)
    state = row["state"] if row else "idle"
    local = background_schedule.local_now()
    window = background_schedule.window_of(settings)
    waits_for_night = settings.background.wiki_backfill == "night" \
        and not background_schedule.in_night_window(local, window)
    # Nur bei ausgesetzter Nacht mit Datum: sonst ist es ohnehin die nächste.
    night_day = f"{background_schedule.next_night_start(local, window):%d.%m.}, " \
        if background_schedule.night_state(local, window)["night_skipped"] else ""
    next_text = {
        "running": "läuft",
        "waiting": f"wartet aufs Nachtfenster ab {night_day}{window[0]:02d}:00 Uhr" if waits_for_night
        else "wartet, bis Importe erledigt sind",
        "paused": "pausiert",
    }.get(state, "wenn du ihn unter „Wissen“ startest")
    progress = f"{processed} von {total} Dokumenten" if state in ("running", "waiting", "paused") and total else None
    return {"schedule": "wenn du ihn startest", "progress": progress, "last": _last(row, text), "next": {"text": next_text}}


def _wiki_quotes(row, settings, now, db=None):
    from app.services import wiki_quotes

    reason = wiki_quotes.unavailable(settings)
    result = {"last": _last(row, _row_text("wiki_quotes", row)), "can_run_now": not reason}
    if reason:
        return {**result, "state": "off", "next": {"text": reason.rstrip(".")}}
    if row and row["state"] == "running":
        return {**result, "next": {"text": "läuft"}}
    pending = wiki_quotes.pending_count(db, settings) if db is not None else 0
    waiting = _count(pending, "Dokument offen", "Dokumente offen") if pending else None
    mode = settings.background.wiki_quotes
    local = background_schedule.local_now()
    window = background_schedule.window_of(settings)
    requested = bool(row and row["state"] == "requested") or (db is not None and wiki_quotes.has_requests(db))
    if not background_schedule.in_night_window(local, window) and (mode == "night" or requested):
        return {**result, **({"state": "waiting"} if requested else {}), "progress": waiting,
                "next": {"at": background_schedule.next_night_start(local, window)}}
    if requested:
        return {**result, "state": "requested", "progress": waiting, "next": {"text": REQUESTED_TEXT}}
    if mode == "off":
        return {**result, "state": "off", "next": {"text": "auf Anforderung im Nachtfenster"}}
    return {**result, "progress": waiting,
            "next": {"text": "sobald Importe erledigt sind" if pending else "beim nächsten neuen Dokument"}}


def _planned_next(key, row, settings):
    """Nächster Termin eines geplanten Laufs aus Einstellungen und letztem Ende."""
    if row and row["state"] == "running":
        return {"text": "läuft"}
    mode, interval = background_schedule.lane_plan(key, settings)
    local = background_schedule.local_now()
    at = background_schedule.next_run(mode, row["last_finished_at"] if row else None, local=local,
                                      window=background_schedule.window_of(settings), interval=interval)
    if at is None:
        return {"text": "ausgeschaltet – nur über „Jetzt ausführen“"}
    if at <= local:
        return {"text": "in Kürze"}
    return {"at": at}


def _ocr_backfill(row, settings, now):
    result = {"last": _last(row, _row_text("ocr_backfill", row)), "next": _planned_next("ocr_backfill", row, settings), "can_run_now": True}
    if settings.background.ocr_backfill == "off":
        result["state"] = "off"
    return result


def _wiki_lint(row, settings, now):
    if not settings.wiki.enabled:
        return {"state": "off", "last": _last(row), "next": {"text": "Wissen ist ausgeschaltet"}}
    result = {"last": _last(row, _row_text("wiki_lint", row)), "next": _planned_next("wiki_lint", row, settings), "can_run_now": True}
    if settings.background.wiki_lint == "off":
        result["state"] = "off"
    return result


def _trash(row, settings, now):
    days = int(settings.documents.trash_retention_days)
    if days <= 0:
        return {"state": "off", "schedule": "nie", "last": _last(row),
                "next": {"text": "Papierkorb wird nie automatisch geleert"}}
    return {"schedule": f"stündlich · nach {days} Tagen", "last": _last(row, _row_text("trash", row)),
            "next": _planned_next("trash", row, settings), "can_run_now": True}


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
        "can_run_now": not status["is_running"],
    }
    if not config.get("enabled"):
        result.update(state="off", schedule=None, next={"text": "ausgeschaltet"}, can_run_now=False)
    return result


BUILDERS = {
    "documents": _documents, "import_prep": _import_prep, "case_summary": _case_summary,
    "wiki_backfill": _wiki_backfill, "wiki_quotes": _wiki_quotes, "ocr_backfill": _ocr_backfill,
    "wiki_lint": _wiki_lint, "trash": _trash, "maintenance": _maintenance,
}


def overview(db, *, now=None):
    now = now or datetime.now(timezone.utc)
    settings = SettingsService(db).get_settings()
    stored = background_lanes.rows(db)
    lanes = []
    for key, label, description, group, category, category_label in LANES:
        row = stored.get(key)
        try:
            if key == "backup":
                built = _backup(db)
            elif key == "wiki_quotes":
                built = _wiki_quotes(row, settings, now, db)
            else:
                built = BUILDERS[key](row, settings, now)
        except Exception as exc:  # noqa: BLE001 - eine kaputte Zeile darf den Reiter nicht leeren
            logger.warning("background overview lane failed key=%s err=%s", key, exc)
            built = {"state": "unknown", "last": {}, "next": {}}
        state = built.pop("state", None) or (row["state"] if row else "unknown")
        if key != "wiki_quotes" and row and row["state"] == "requested" and built.get("can_run_now"):
            state, built["next"] = "requested", {"text": REQUESTED_TEXT}
        if state == "running":
            built["can_run_now"] = False
        options = SCHEDULE_OPTIONS.get(key)
        if options:
            built["schedule"] = None
            built["schedule_key"] = key
            built["schedule_value"] = getattr(settings.background, key)
            built["schedule_options"] = [{"value": value, "label": text} for value, text in options]
        lanes.append({
            "key": key, "label": label, "description": description, "group": group,
            "state": state, "failures_in_row": row["failures_in_row"] if row else 0,
            "settings_category": category, "settings_label": category_label,
            "has_history": key in HISTORY_LANES,
            **built,
        })
    window = background_schedule.window_of(settings)
    return {"lanes": lanes, "night_window": background_schedule.window_text(window),
            "night_start_hour": window[0], "night_end_hour": window[1],
            **background_schedule.night_state(background_schedule.local_now(), window),
            "wiki_lint_fix": settings.background.wiki_lint_fix, "generated_at": now}


def _quotes_unavailable(settings):
    from app.services import wiki_quotes

    return wiki_quotes.unavailable(settings)


def request_run(db, key):
    """„Jetzt ausführen“ für einen geplanten Lauf (nur, wenn seine Voraussetzungen erfüllt sind)."""
    if key not in background_schedule.RUNNABLE_LANES:
        raise NotFoundError("Diesen Hintergrundlauf kann man nicht von Hand starten.")
    settings = SettingsService(db).get_settings()
    missing = {
        "case_summary": not settings.ollama.enabled and "Die lokale KI ist ausgeschaltet.",
        "wiki_lint": not settings.wiki.enabled and "Wissen ist ausgeschaltet.",
        "wiki_quotes": _quotes_unavailable(settings),
        "trash": settings.documents.trash_retention_days <= 0 and "Der Papierkorb wird nie automatisch geleert.",
    }.get(key)
    if missing:
        raise BadRequestError(missing)
    return background_lanes.request(db, key)


# Läufe mit Verlauf: Dokumentverarbeitung zählt nur 24 Std., Aufräumarbeiten laufen ständig.
HISTORY_LANES = ("import_prep", "backup", "case_summary", "wiki_backfill", "wiki_quotes", "ocr_backfill", "wiki_lint",
                 "trash")
HISTORY_LIMIT = 20


def label_of(key):
    return next((label for lane_key, label, *_ in LANES if lane_key == key), key)


def _backup_history(db, limit):
    from sqlalchemy import text as sql

    rows = db.execute(sql("""
        SELECT started_at, finished_at, status, error, kind, size_bytes FROM backup_runs
        WHERE status <> 'running' ORDER BY started_at DESC LIMIT :limit
    """), {"limit": limit}).mappings().all()
    result = []
    for row in rows:
        status = {"success": "ok", "skipped": "skipped"}.get(row["status"], "failed")
        size = row["size_bytes"]
        text = {"ok": "erfolgreich" + (f" · {size / 1024 ** 2:.0f} MB".replace(".", ",") if size else ""),
                "skipped": "übersprungen – nichts geändert"}.get(status)
        result.append({"started_at": row["started_at"], "finished_at": row["finished_at"] or row["started_at"],
                       "status": status, "text": text,
                       "error": background_lanes._error(row["error"]) if status == "failed" else None,
                       "trigger": "schedule" if row["kind"] == "scheduled" else "manual"})
    return result


def history(db, key, *, limit=HISTORY_LIMIT):
    """Die letzten Läufe eines Hintergrundlaufs, neueste zuerst."""
    if key not in HISTORY_LANES:
        raise NotFoundError("Für diesen Hintergrundlauf gibt es keinen Verlauf.")
    if key == "backup":
        runs = _backup_history(db, limit)
    else:
        runs = [{"started_at": row["started_at"], "finished_at": row["finished_at"], "status": row["status"],
                 "text": run_text(key, row["summary"], row["status"]), "error": row["error"],
                 "trigger": row["trigger"]}
                for row in background_lanes.runs(db, key, limit=limit)]
    return {"key": key, "label": label_of(key), "runs": runs}


def warnings(db, *, now=None):
    """Hinweise für die Übersicht: wiederholt fehlgeschlagene Läufe und ein stummer Worker."""
    now = now or datetime.now(timezone.utc)
    result = []
    stored = background_lanes.rows(db)
    for key, label, *_ in LANES:
        row = stored.get(key)
        if row is None:
            continue
        if key == "maintenance":
            if row["last_finished_at"] and now - row["last_finished_at"] > MAINTENANCE_STALE_AFTER:
                minutes = int((now - row["last_finished_at"]).total_seconds() // 60)
                result.append({"key": key, "label": "Hintergrunddienst",
                               "text": f"meldet sich seit {minutes} Min. nicht – Hintergrundläufe stehen still.",
                               "error": None})
            continue
        failures = int(row["failures_in_row"] or 0)
        if failures >= background_lanes.WARN_AFTER_FAILURES:
            result.append({"key": key, "label": label, "text": f"ist {failures}-mal in Folge fehlgeschlagen.",
                           "error": row["last_error"]})
    return {"warnings": result}
