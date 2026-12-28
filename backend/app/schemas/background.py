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


class BackgroundScheduleOption(BaseModel):
    value: str
    label: str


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
    # Zeitplan-Auswahl im Reiter: Einstellung background.<schedule_key>.
    schedule_key: str | None = None
    schedule_value: str | None = None
    schedule_options: list[BackgroundScheduleOption] = []
    can_run_now: bool = False
    has_history: bool = False


class BackgroundOverview(BaseModel):
    lanes: list[BackgroundLane]
    night_window: str
    night_start_hour: int
    night_end_hour: int
    night_open: bool = False  # nach der Uhr im Fenster, auch wenn es ausgesetzt ist
    night_skipped: bool = False  # laufendes bzw. bevorstehendes Fenster ausgesetzt
    night_next_at: datetime | None = None
    wiki_lint_fix: bool = True
    generated_at: datetime


class BackgroundNightSkip(BaseModel):
    skip: bool


class BackgroundRun(BaseModel):
    started_at: datetime | None = None
    finished_at: datetime | None = None
    status: str  # ok | failed | skipped
    text: str | None = None
    error: str | None = None
    trigger: str = "schedule"  # schedule | manual


class BackgroundHistory(BaseModel):
    key: str
    label: str
    runs: list[BackgroundRun]


class BackgroundWarning(BaseModel):
    key: str
    label: str
    text: str
    error: str | None = None


class BackgroundWarnings(BaseModel):
    warnings: list[BackgroundWarning]
