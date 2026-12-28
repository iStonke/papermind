"""Gemeinsame Zeitlogik der Hintergrundläufe.

Alle schweren Läufe teilen ein Nachtfenster (Einstellung ``background.night_*_hour``,
Ortszeit des Containers, darf über Mitternacht gehen). Fälligkeit zählt ab dem
letzten Ende in der Datenbank, nicht ab Prozessstart.

Ein einzelnes Fenster lässt sich aussetzen: ``background.night_skip_date`` nennt den Tag,
an dem es beginnt. Vergangene Tage wirken nicht mehr, aufzuräumen ist deshalb nichts.
"""
from datetime import date, datetime, time, timedelta
from typing import NamedTuple

NIGHT_START_HOUR = 1
NIGHT_END_HOUR = 6


class NightWindow(NamedTuple):
    start: int = NIGHT_START_HOUR
    end: int = NIGHT_END_HOUR
    skip: date | None = None  # Beginn-Tag des ausgesetzten Fensters


DEFAULT_WINDOW = NightWindow()


def local_now():
    # Container laufen mit TZ=Europe/Berlin; astimezone() liefert diese Ortszeit.
    return datetime.now().astimezone()


def window_of(settings):
    """Nachtfenster samt ausgesetzter Nacht aus den Einstellungen (oder ihrem Abschnitt „background“)."""
    background = getattr(settings, "background", settings)
    if background is None:
        return DEFAULT_WINDOW
    return NightWindow(int(background.night_start_hour), int(background.night_end_hour),
                       getattr(background, "night_skip_date", None))


def window_text(window):
    start, end = window[:2]
    return f"{start:02d}:00–{end:02d}:00 Uhr"


def _at(local, day_offset, hour):
    return datetime.combine(local.date() + timedelta(days=day_offset), time(hour), tzinfo=local.tzinfo)


def _clock_window_start(local, window):
    """Beginn des Fensters nach der Uhr, auch wenn es ausgesetzt ist – sonst None."""
    start, end = window[:2]
    if start < end:
        return _at(local, 0, start) if start <= local.hour < end else None
    if local.hour >= start:
        return _at(local, 0, start)
    return _at(local, -1, start) if local.hour < end else None


def _skipped_day(window):
    return window[2] if len(window) > 2 else None


def current_window_start(local, window=DEFAULT_WINDOW):
    """Beginn des Fensters, in dem ``local`` liegt – sonst None (auch wenn es ausgesetzt ist)."""
    begin = _clock_window_start(local, window)
    return None if begin is None or begin.date() == _skipped_day(window) else begin


def in_night_window(local, window=DEFAULT_WINDOW):
    return current_window_start(local, window) is not None


def current_window_end(local, window=DEFAULT_WINDOW):
    begin = current_window_start(local, window)
    if begin is None:
        return None
    start, end = window[:2]
    return _at(begin, 0 if start < end else 1, end)


def next_night_start(local, window=DEFAULT_WINDOW):
    """Beginn des nächsten Nachtfensters nach ``local``; ein ausgesetztes wird übersprungen."""
    begin = _at(local, 0, window[0])
    if local >= begin:
        begin += timedelta(days=1)
    return begin + timedelta(days=1) if begin.date() == _skipped_day(window) else begin


def skippable_day(local, window=DEFAULT_WINDOW):
    """Beginn-Tag des laufenden, sonst des bevorstehenden Fensters – unabhängig vom Aussetzen."""
    plain = window[:2]
    return (_clock_window_start(local, plain) or next_night_start(local, plain)).date()


def night_state(local, window=DEFAULT_WINDOW):
    """Für den Reiter „Hintergrund“: Ist das laufende bzw. bevorstehende Fenster ausgesetzt?"""
    return {
        "night_open": _clock_window_start(local, window) is not None,
        "night_skipped": _skipped_day(window) == skippable_day(local, window),
        "night_next_at": next_night_start(local, window),
    }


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
