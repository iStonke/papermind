"""Gemeinsame Zeitlogik der Hintergrundläufe (Nachtfenster in Ortszeit des Containers)."""
from datetime import datetime, time, timedelta

NIGHT_START_HOUR = 1
NIGHT_END_HOUR = 6


def local_now():
    # Container laufen mit TZ=Europe/Berlin; astimezone() liefert diese Ortszeit.
    return datetime.now().astimezone()


def in_night_window(local):
    return NIGHT_START_HOUR <= local.hour < NIGHT_END_HOUR


def next_night_start(local):
    """Beginn des nächsten Nachtfensters nach ``local`` (heute oder morgen)."""
    start = datetime.combine(local.date(), time(NIGHT_START_HOUR), tzinfo=local.tzinfo)
    return start if local < start else start + timedelta(days=1)
