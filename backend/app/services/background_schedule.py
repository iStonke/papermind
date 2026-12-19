"""Gemeinsame Zeitlogik der Hintergrundläufe.

Alle schweren Läufe teilen ein Nachtfenster (Einstellung ``background.night_*_hour``,
Ortszeit des Containers, darf über Mitternacht gehen). Fälligkeit zählt ab dem
letzten Ende in der Datenbank, nicht ab Prozessstart.
"""
from datetime import datetime, time, timedelta

NIGHT_START_HOUR = 1
NIGHT_END_HOUR = 6
DEFAULT_WINDOW = (NIGHT_START_HOUR, NIGHT_END_HOUR)


def local_now():
    # Container laufen mit TZ=Europe/Berlin; astimezone() liefert diese Ortszeit.
    return datetime.now().astimezone()


def window_of(settings):
    """(Anfang, Ende) des Nachtfensters aus den Einstellungen (oder ihrem Abschnitt „background“)."""
    background = getattr(settings, "background", settings)
    if background is None:
        return DEFAULT_WINDOW
    return int(background.night_start_hour), int(background.night_end_hour)


def window_text(window):
    start, end = window
    return f"{start:02d}:00–{end:02d}:00 Uhr"


def in_night_window(local, window=DEFAULT_WINDOW):
    start, end = window
    if start < end:
        return start <= local.hour < end
    return local.hour >= start or local.hour < end


def _at(local, day_offset, hour):
    return datetime.combine(local.date() + timedelta(days=day_offset), time(hour), tzinfo=local.tzinfo)


def current_window_start(local, window=DEFAULT_WINDOW):
    """Beginn des Fensters, in dem ``local`` liegt – sonst None."""
    start, end = window
    if not in_night_window(local, window):
        return None
    if start < end or local.hour >= start:
        return _at(local, 0, start)
    return _at(local, -1, start)


def current_window_end(local, window=DEFAULT_WINDOW):
    begin = current_window_start(local, window)
    if begin is None:
        return None
    start, end = window
    return _at(begin, 0 if start < end else 1, end)


def next_night_start(local, window=DEFAULT_WINDOW):
    """Beginn des nächsten Nachtfensters nach ``local`` (heute oder morgen)."""
    begin = _at(local, 0, window[0])
    return begin if local < begin else begin + timedelta(days=1)


def is_due(mode, last_finished, *, local, window=DEFAULT_WINDOW, interval=None):
    """Ist ein geplanter Lauf jetzt fällig?

    ``mode``: „interval“ (jederzeit alle ``interval``), „night“ (nur im Fenster; mit
    ``interval`` darin wiederholt, sonst einmal je Nacht) oder „off“.
    """
    if mode == "off":
        return False
    if mode == "night":
        begin = current_window_start(local, window)
        if begin is None:
            return False
        if last_finished is None or last_finished < begin:
            return True
        return interval is not None and local - last_finished >= interval
    return last_finished is None or local - last_finished >= interval


def next_run(mode, last_finished, *, local, window=DEFAULT_WINDOW, interval=None):
    """Nächster Termin eines geplanten Laufs (None = abgeschaltet)."""
    if mode == "off":
        return None
    if mode == "night":
        if is_due(mode, last_finished, local=local, window=window, interval=interval):
            return local
        end = current_window_end(local, window)
        if end is not None and interval is not None and last_finished is not None \
                and last_finished + interval < end:
            return last_finished + interval
        return next_night_start(local, window)
    if last_finished is None:
        return local
    return max(last_finished + interval, local)


TRASH_INTERVAL = timedelta(hours=1)
# Läufe, die der Worker nach Plan startet und die „Jetzt ausführen“ kennen.
SCHEDULED_LANES = ("trash", "ocr_backfill", "wiki_lint")
# Ereignisgetriebene Läufe mit eigener Spur im Worker, die man trotzdem anstoßen kann.
RUNNABLE_LANES = SCHEDULED_LANES + ("case_summary", "wiki_quotes")


def lane_plan(key, settings):
    """(Modus, Intervall) eines geplanten Laufs nach den aktuellen Einstellungen."""
    background = settings.background
    if key == "trash":
        return ("interval", TRASH_INTERVAL) if settings.documents.trash_retention_days > 0 else ("off", None)
    if key == "ocr_backfill":
        from app.core.config import get_settings

        interval = timedelta(seconds=get_settings().ocr_backfill_interval_seconds)
        return {"hourly": ("interval", interval), "night": ("night", interval)}.get(background.ocr_backfill, ("off", None))
    if key == "wiki_lint":
        if not settings.wiki.enabled or background.wiki_lint == "off":
            return ("off", None)
        return ("night", None)
    raise KeyError(key)
