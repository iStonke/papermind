import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

from sqlalchemy import text

from app.db.session import SessionLocal, engine
from app.services import background_lanes as lanes
from app.services import background_overview, background_schedule


def _table_ready():
    try:
        with engine.connect() as conn:
            return conn.execute(text("SELECT to_regclass('public.background_lanes')")).scalar() is not None
    except Exception:  # noqa: BLE001
        return False


class NightWindowTest(unittest.TestCase):
    def test_window_and_next_start(self):
        tz = timezone(timedelta(hours=1))
        self.assertFalse(background_schedule.in_night_window(datetime(2026, 12, 18, 0, 59, tzinfo=tz)))
        self.assertTrue(background_schedule.in_night_window(datetime(2026, 12, 18, 1, 0, tzinfo=tz)))
        self.assertFalse(background_schedule.in_night_window(datetime(2026, 12, 18, 6, 0, tzinfo=tz)))
        self.assertEqual(background_schedule.next_night_start(datetime(2026, 12, 18, 0, 30, tzinfo=tz)),
                         datetime(2026, 12, 18, 1, 0, tzinfo=tz))
        self.assertEqual(background_schedule.next_night_start(datetime(2026, 12, 18, 14, 0, tzinfo=tz)),
                         datetime(2026, 12, 19, 1, 0, tzinfo=tz))


class CaseSummaryPlanTest(unittest.TestCase):
    def test_next_term_follows_the_schedule(self):
        from app.services import case_file_summary

        local = datetime(2026, 12, 18, 14, 0, tzinfo=timezone(timedelta(hours=1)))
        with mock.patch.object(case_file_summary, "SettingsService") as service:
            service.return_value.get_settings.return_value.ollama.case_summary_schedule = "night"
            self.assertEqual(case_file_summary.planned_refresh(mock.Mock(), local_now=local),
                             {"state": "idle", "next_due_at": datetime(2026, 12, 19, 1, 0, tzinfo=local.tzinfo)})
            service.return_value.get_settings.return_value.ollama.case_summary_schedule = "immediate"
            self.assertEqual(case_file_summary.planned_refresh(mock.Mock(), local_now=local),
                             {"state": "idle", "next_due_at": None})


class ReportTest(unittest.TestCase):
    def test_report_swallows_database_errors(self):
        broken = mock.MagicMock(side_effect=RuntimeError("DB weg"))
        with self.assertLogs("papermind.background", level="WARNING"):
            lanes.report(broken, lanes.start, "trash")

    def test_errors_are_shortened_and_flattened(self):
        self.assertEqual(lanes._error("a\n  b"), "a b")
        self.assertEqual(len(lanes._error("x" * 1000)), lanes.ERROR_CHARS)
        self.assertIsNone(lanes._error(""))


@unittest.skipUnless(_table_ready(), "background_lanes fehlt (Migration 129)")
class LaneStorageTest(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.key = f"test-{uuid4().hex[:12]}"
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.db.rollback()
        self.db.execute(text("DELETE FROM background_lanes WHERE key LIKE 'test-%'"))
        self.db.commit()
        self.db.close()

    def test_start_finish_counts_failures_in_a_row(self):
        now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        lanes.start(self.db, self.key, now=now)
        self.assertEqual(lanes.row(self.db, self.key)["state"], "running")
        lanes.finish(self.db, self.key, status="failed", error="Ollama\nnicht erreichbar", now=now)
        lanes.finish(self.db, self.key, status="failed", error="noch immer", now=now)
        row = lanes.row(self.db, self.key)
        self.assertEqual((row["state"], row["last_status"], row["failures_in_row"], row["last_error"]),
                         ("failed", "failed", 2, "noch immer"))
        due = now + timedelta(hours=1)
        lanes.finish(self.db, self.key, summary={"queued": 3}, next_due_at=due, now=now)
        row = lanes.row(self.db, self.key)
        self.assertEqual((row["state"], row["failures_in_row"], row["last_error"], row["last_summary"], row["next_due_at"]),
                         ("idle", 0, None, {"queued": 3}, due))
        # Ohne next_due_at bleibt der geplante Termin stehen.
        lanes.finish(self.db, self.key, now=now)
        self.assertEqual(lanes.row(self.db, self.key)["next_due_at"], due)

    def test_tally_adds_up_one_round_and_starts_a_new_one_after_a_gap(self):
        night = datetime(2026, 12, 18, 1, 0, tzinfo=timezone.utc)
        lanes.tally(self.db, self.key, ok=True, now=night)
        lanes.tally(self.db, self.key, ok=True, now=night + timedelta(minutes=4))
        lanes.tally(self.db, self.key, ok=False, error="Zeitüberschreitung", now=night + timedelta(minutes=9))
        self.assertEqual(lanes.row(self.db, self.key)["last_summary"], {"updated": 2, "failed": 1})
        lanes.tally(self.db, self.key, ok=True, now=night + timedelta(days=1))
        self.assertEqual(lanes.row(self.db, self.key)["last_summary"], {"updated": 1, "failed": 0})

    def test_plan_snapshot_and_elapsed(self):
        now = datetime.now(timezone.utc)
        lanes.plan(self.db, self.key, state="off", next_due_at=None)
        self.assertEqual(lanes.row(self.db, self.key)["state"], "off")
        lanes.snapshot(self.db, self.key, state="waiting", summary={"queued": 2}, last_finished_at=now - timedelta(minutes=10),
                       last_status="ok")
        row = lanes.row(self.db, self.key)
        self.assertEqual((row["state"], row["last_summary"]), ("waiting", {"queued": 2}))
        elapsed = lanes.elapsed_since_finish(self.db, {self.key}, now=now)
        self.assertAlmostEqual(elapsed[self.key], 600, delta=1)


def _settings(**overrides):
    values = {
        "ollama": SimpleNamespace(enabled=True, case_summary_schedule="night"),
        "wiki": SimpleNamespace(enabled=True),
        "documents": SimpleNamespace(ocr_backfill_enabled=True, trash_retention_days=30),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _row(key, **values):
    base = {"key": key, "state": "idle", "last_started_at": None, "last_finished_at": None, "last_status": None,
            "last_summary": {}, "last_error": None, "next_due_at": None, "failures_in_row": 0}
    base.update(values)
    return base


class OverviewTest(unittest.TestCase):
    now = datetime(2026, 12, 18, 13, 0, tzinfo=timezone.utc)

    def render(self, rows, settings=None, backup=None, local=datetime(2026, 12, 18, 14, 0)):
        tz = timezone(timedelta(hours=1))
        backup = backup or {"config": {"enabled": True, "time": "03:00"}, "is_running": False,
                            "last_run": {"status": "success", "started_at": self.now, "finished_at": self.now},
                            "next_run_at": self.now + timedelta(hours=14)}
        with mock.patch.object(background_overview.background_lanes, "rows", return_value={r["key"]: r for r in rows}), \
                mock.patch.object(background_overview, "SettingsService") as service, \
                mock.patch("app.services.backup.BackupService") as backup_service, \
                mock.patch.object(background_schedule, "local_now", return_value=local.replace(tzinfo=tz)):
            service.return_value.get_settings.return_value = settings or _settings()
            backup_service.return_value.get_status.return_value = backup
            result = background_overview.overview(mock.Mock(), now=self.now)
        return {lane["key"]: lane for lane in result["lanes"]}

    def test_all_lanes_in_fixed_order_with_plain_texts(self):
        finished = self.now - timedelta(hours=10)
        lanes_ = self.render([
            _row("documents", last_finished_at=finished, last_status="failed",
                 last_summary={"done": 12, "failed": 1, "queued": 0, "running": 0}),
            _row("case_summary", last_finished_at=finished, last_status="ok", last_summary={"updated": 14, "failed": 0}),
            _row("ocr_backfill", last_finished_at=finished, last_status="ok", last_summary={"queued": 0},
                 next_due_at=self.now + timedelta(minutes=48)),
            _row("wiki_lint", last_finished_at=finished, last_status="ok", last_summary={"issues": 3, "fixed": 2}),
            _row("trash", last_finished_at=finished, last_status="ok", last_summary={"documents": 1, "notes": 2}),
            _row("maintenance", last_finished_at=self.now - timedelta(minutes=1), last_status="ok"),
        ])
        self.assertEqual(list(lanes_), [key for key, *_ in background_overview.LANES])
        self.assertEqual(lanes_["documents"]["last"]["text"], "24 Std.: 12 erledigt, 1 fehlgeschlagen")
        self.assertEqual(lanes_["documents"]["next"]["text"], "beim nächsten Import")
        self.assertEqual(lanes_["case_summary"]["last"]["text"], "14 Dossiers aktualisiert")
        self.assertEqual(lanes_["case_summary"]["next"]["at"].hour, 1)
        self.assertEqual(lanes_["ocr_backfill"]["last"]["text"], "nichts zu tun")
        self.assertEqual(lanes_["wiki_lint"]["last"]["text"], "3 Auffälligkeiten, 2 Fakten als veraltet markiert")
        self.assertEqual(lanes_["trash"]["last"]["text"], "1 Dokument und 2 Notizen endgültig gelöscht")
        self.assertEqual(lanes_["maintenance"]["last"]["text"], "alles in Ordnung")
        self.assertEqual((lanes_["backup"]["schedule"], lanes_["backup"]["last"]["text"]), ("täglich 03:00 Uhr", "erfolgreich"))
        self.assertEqual(lanes_["wiki_backfill"]["state"], "unknown")

    def test_switched_off_lanes_say_why(self):
        lanes_ = self.render([], settings=_settings(
            ollama=SimpleNamespace(enabled=False, case_summary_schedule="night"),
            wiki=SimpleNamespace(enabled=False),
            documents=SimpleNamespace(ocr_backfill_enabled=False, trash_retention_days=0),
        ), backup={"config": {"enabled": False}, "is_running": False, "last_run": None, "next_run_at": None})
        for key in ("case_summary", "wiki_backfill", "ocr_backfill", "wiki_lint", "trash", "backup"):
            self.assertEqual(lanes_[key]["state"], "off", key)
        self.assertEqual(lanes_["trash"]["next"]["text"], "Papierkorb wird nie automatisch geleert")

    def test_silent_worker_and_running_summary(self):
        lanes_ = self.render([
            _row("maintenance", last_finished_at=self.now - timedelta(minutes=20), last_status="ok"),
            _row("case_summary", state="running", last_finished_at=self.now, last_summary={"updated": 3}),
            _row("wiki_backfill", state="paused", last_summary={"processed": 3, "total": 9, "status": "paused"}),
        ], settings=_settings(ollama=SimpleNamespace(enabled=True, case_summary_schedule="immediate")))
        self.assertEqual(lanes_["maintenance"]["state"], "stale")
        self.assertEqual(lanes_["case_summary"]["next"]["text"], "läuft")
        self.assertEqual(lanes_["case_summary"]["schedule"], "kurz nach Änderungen")
        self.assertEqual((lanes_["wiki_backfill"]["progress"], lanes_["wiki_backfill"]["next"]["text"]),
                         ("3 von 9 Dokumenten", "pausiert"))

    def test_broken_lane_does_not_empty_the_tab(self):
        with mock.patch.dict(background_overview.BUILDERS, {"trash": mock.Mock(side_effect=KeyError("x"))}):
            lanes_ = self.render([])
        self.assertEqual(lanes_["trash"]["state"], "unknown")
        self.assertEqual(len(lanes_), len(background_overview.LANES))


if __name__ == "__main__":
    unittest.main()
