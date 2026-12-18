from datetime import datetime

from pydantic import BaseModel


class BackgroundLastRun(BaseModel):
    started_at: datetime | None = None
    finished_at: datetime | None = None
    status: str | None = None  # ok | failed | skipped
    text: str | None = None
    error: str | None = None


class BackgroundNextRun(BaseModel):
    at: datetime | None = None
    text: str | None = None  # wenn es keinen festen Zeitpunkt gibt („beim nächsten Import“)


class BackgroundLane(BaseModel):
    key: str
    label: str
    description: str
    group: str  # runs | maintenance
    # running | waiting | paused | idle | failed | off | stale | unknown
    state: str
    schedule: str | None = None
    progress: str | None = None
    last: BackgroundLastRun
    next: BackgroundNextRun
    failures_in_row: int = 0
    settings_category: str | None = None
    settings_label: str | None = None


class BackgroundOverview(BaseModel):
    lanes: list[BackgroundLane]
    night_window: str
    generated_at: datetime
