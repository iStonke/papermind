import unittest
from datetime import date, datetime, timedelta, timezone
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

    def test_window_across_midnight(self):
        tz = timezone(timedelta(hours=1))
        window = (22, 4)
        at = lambda day, hour: datetime(2026, 12, day, hour, 0, tzinfo=tz)  # noqa: E731
        self.assertTrue(background_schedule.in_night_window(at(18, 23), window))
        self.assertTrue(background_schedule.in_night_window(at(19, 3), window))
        self.assertFalse(background_schedule.in_night_window(at(19, 4), window))
        self.assertEqual(background_schedule.current_window_start(at(19, 3), window), at(18, 22))
        self.assertEqual(background_schedule.current_window_end(at(18, 23), window), at(19, 4))
        self.assertEqual(background_schedule.next_night_start(at(19, 3), window), at(19, 22))
        self.assertEqual(background_schedule.window_text(window), "22:00–04:00 Uhr")


class NightSkipTest(unittest.TestCase):
    tz = timezone(timedelta(hours=1))

    def at(self, day, hour, minute=0):
        return datetime(2026, 12, day, hour, minute, tzinfo=self.tz)

    def test_only_the_skipped_night_is_left_out(self):
        s = background_schedule
        window = s.NightWindow(3, 6, date(2026, 12, 29))
        self.assertFalse(s.in_night_window(self.at(29, 4), window))
        self.assertTrue(s.in_night_window(self.at(30, 4), window))
        self.assertEqual(s.next_night_start(self.at(28, 14), window), self.at(30, 3))
        self.assertEqual(s.next_night_start(self.at(29, 4), window), self.at(30, 3))
        self.assertEqual(s.next_night_start(self.at(29, 7), window), self.at(30, 3))
        self.assertFalse(s.is_due("night", None, local=self.at(29, 4), window=window))
        self.assertEqual(s.next_run("night", self.at(28, 4), local=self.at(28, 14), window=window), self.at(30, 3))
        # Ausgelassene Arbeit ist in der Nacht danach fällig; Intervalle laufen unverändert.
        self.assertTrue(s.is_due("night", self.at(28, 4), local=self.at(30, 3), window=window))
        self.assertTrue(s.is_due("interval", self.at(29, 3), local=self.at(29, 4), window=window, interval=timedelta(hours=1)))

    def test_state_expires_by_itself(self):
        window = background_schedule.NightWindow(3, 6, date(2026, 12, 29))
        state = lambda *when: background_schedule.night_state(self.at(*when), window)  # noqa: E731
        self.assertEqual(state(28, 14), {"night_open": False, "night_skipped": True, "night_next_at": self.at(30, 3)})
        self.assertEqual(state(29, 4), {"night_open": True, "night_skipped": True, "night_next_at": self.at(30, 3)})
        self.assertEqual(state(29, 6), {"night_open": False, "night_skipped": False, "night_next_at": self.at(30, 3)})

    def test_across_midnight_the_start_day_counts(self):
        s = background_schedule
        self.assertEqual(s.skippable_day(self.at(19, 3), (22, 4)), date(2026, 12, 18))
        self.assertEqual(s.skippable_day(self.at(19, 5), (22, 4)), date(2026, 12, 19))
        window = s.NightWindow(22, 4, date(2026, 12, 18))
        self.assertFalse(s.in_night_window(self.at(18, 23), window))
        self.assertFalse(s.in_night_window(self.at(19, 3), window))
        self.assertTrue(s.in_night_window(self.at(19, 22), window))

    def test_setting_the_skip_and_changing_the_hours(self):
        from app.services.settings import DEFAULT_SETTINGS, SettingsService

        service = SettingsService(mock.Mock())
        row = SimpleNamespace(settings_json={**DEFAULT_SETTINGS, "background": {"night_start_hour": 3}}, updated_at=None)
        with mock.patch.object(service, "_get_or_create_row", return_value=row), \
                mock.patch.object(background_schedule, "local_now", return_value=self.at(28, 14)) as clock:
            self.assertEqual(service.set_night_skip(True).background.night_skip_date, date(2026, 12, 29))
            self.assertEqual(row.settings_json["background"]["night_skip_date"], "2026-12-29")
            # Andere Zeitpläne lassen die Pause stehen; neue Uhrzeiten nehmen sie mit.
            patched = service.update_settings({"background": {"wiki_lint": "off"}}).background
            self.assertEqual(patched.night_skip_date, date(2026, 12, 29))
            patched = service.update_settings({"background": {"night_start_hour": 22}}).background
            self.assertEqual(patched.night_skip_date, date(2026, 12, 28))
            self.assertIsNone(service.set_night_skip(False).background.night_skip_date)
            service.set_night_skip(True)
            # Abgelaufen: neue Uhrzeiten beleben die alte Pause nicht wieder.
            clock.return_value = self.at(30, 14)
            self.assertIsNone(service.update_settings({"background": {"night_start_hour": 3}}).background.night_skip_date)


class DueTest(unittest.TestCase):
    tz = timezone(timedelta(hours=1))

    def at(self, hour, minute=0, day=18):
        return datetime(2026, 12, day, hour, minute, tzinfo=self.tz)

    def test_interval_counts_from_the_last_end(self):
        hour = timedelta(hours=1)
        due = background_schedule.is_due
        self.assertTrue(due("interval", None, local=self.at(14), interval=hour))
        self.assertFalse(due("interval", self.at(13, 30), local=self.at(14), interval=hour))
        self.assertTrue(due("interval", self.at(13), local=self.at(14), interval=hour))
        self.assertEqual(background_schedule.next_run("interval", self.at(13, 30), local=self.at(14), interval=hour),
                         self.at(14, 30))
        self.assertFalse(due("off", None, local=self.at(14)))
        self.assertIsNone(background_schedule.next_run("off", None, local=self.at(14)))

    def test_night_runs_once_per_window_or_repeats_with_an_interval(self):
        due, next_run = background_schedule.is_due, background_schedule.next_run
        self.assertFalse(due("night", None, local=self.at(14)))
        self.assertTrue(due("night", self.at(14, day=17), local=self.at(1, 5)))
        self.assertFalse(due("night", self.at(1, 10), local=self.at(3)))
        self.assertEqual(next_run("night", self.at(1, 10), local=self.at(3)), self.at(1, day=19))
        self.assertEqual(next_run("night", self.at(9), local=self.at(14)), self.at(1, day=19))
        hour = timedelta(hours=1)
        self.assertTrue(due("night", self.at(1, 30), local=self.at(2, 40), interval=hour))
        self.assertEqual(next_run("night", self.at(2), local=self.at(2, 30), interval=hour), self.at(3))
        # Der letzte Durchgang im Fenster: danach erst wieder in der nächsten Nacht.
        self.assertEqual(next_run("night", self.at(5, 30), local=self.at(5, 40), interval=hour), self.at(1, day=19))

    def test_lane_plan_follows_the_settings(self):
        settings = _settings()
        self.assertEqual(background_schedule.lane_plan("trash", settings), ("interval", timedelta(hours=1)))
        self.assertEqual(background_schedule.lane_plan("ocr_backfill", settings)[0], "interval")
        self.assertEqual(background_schedule.lane_plan("wiki_lint", settings), ("night", None))
        off = _settings(background=_background(ocr_backfill="off", wiki_lint="off"),
                        documents=SimpleNamespace(trash_retention_days=0))
        for key in background_schedule.SCHEDULED_LANES:
            self.assertEqual(background_schedule.lane_plan(key, off), ("off", None), key)


class CaseSummaryPlanTest(unittest.TestCase):
    def test_next_term_follows_the_schedule(self):
        from app.services import case_file_summary

        local = datetime(2026, 12, 18, 14, 0, tzinfo=timezone(timedelta(hours=1)))
        with mock.patch.object(case_file_summary, "background_settings") as background:
            background.return_value = _background(night_start_hour=2)
            self.assertEqual(case_file_summary.planned_refresh(mock.Mock(), local_now=local),
                             {"state": "idle", "next_due_at": datetime(2026, 12, 19, 2, 0, tzinfo=local.tzinfo)})
            background.return_value = _background(case_summary="immediate")
            self.assertEqual(case_file_summary.planned_refresh(mock.Mock(), local_now=local),
                             {"state": "idle", "next_due_at": None})
            background.return_value = _background(case_summary="off")
            self.assertEqual(case_file_summary.planned_refresh(mock.Mock(), local_now=local),
                             {"state": "off", "next_due_at": None})


class BackgroundSettingsTest(unittest.TestCase):
    def test_former_switches_become_the_start_values(self):
        from app.services.settings import _merge_defaults

        merged = _merge_defaults({"ollama": {"case_summary_schedule": "immediate"},
                                  "documents": {"ocr_backfill_enabled": False}})
        self.assertEqual((merged["background"]["case_summary"], merged["background"]["ocr_backfill"]),
                         ("immediate", "off"))
        self.assertEqual(merged["background"]["night_start_hour"], 1)
        # Gibt es den Abschnitt schon, gelten nur noch seine Werte.
        kept = _merge_defaults({"ollama": {"case_summary_schedule": "immediate"}, "background": {"wiki_lint": "off"}})
        self.assertEqual((kept["background"]["case_summary"], kept["background"]["wiki_lint"]), ("night", "off"))

    def test_window_needs_two_different_hours(self):
        from pydantic import ValidationError

        from app.schemas.settings import AppSettingsRead, BackgroundSettingsPatch

        with self.assertRaises(ValidationError):
            BackgroundSettingsPatch(night_start_hour=3, night_end_hour=3)
        with self.assertRaises(ValidationError):
            AppSettingsRead.model_validate({"background": {"night_start_hour": 4, "night_end_hour": 4}})
        self.assertEqual(AppSettingsRead().background.wiki_lint_fix, True)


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
        self.db.execute(text("DELETE FROM background_runs WHERE key LIKE 'test-%'"))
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

    def test_every_finished_run_lands_in_the_history(self):
        start = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        lanes.start(self.db, self.key, now=start)
        lanes.finish(self.db, self.key, summary={"queued": 2}, now=start + timedelta(minutes=3), trigger="manual")
        lanes.finish(self.db, self.key, status="failed", error="Platte\nvoll", now=start + timedelta(hours=1))
        history = lanes.runs(self.db, self.key)
        self.assertEqual([(run["status"], run["trigger"], run["error"]) for run in history],
                         [("failed", "schedule", "Platte voll"), ("ok", "manual", None)])
        self.assertEqual((history[1]["started_at"], history[1]["summary"]), (start, {"queued": 2}))

    def test_heartbeat_without_history(self):
        lanes.finish(self.db, self.key, history=False)
        self.assertEqual(lanes.runs(self.db, self.key), [])
        self.assertEqual(lanes.row(self.db, self.key)["last_status"], "ok")

    def test_tally_keeps_one_history_row_per_round(self):
        night = datetime(2026, 12, 18, 1, 0, tzinfo=timezone.utc)
        lanes.tally(self.db, self.key, ok=True, now=night)
        lanes.tally(self.db, self.key, ok=False, error="Zeitüberschreitung", now=night + timedelta(minutes=5))
        lanes.tally(self.db, self.key, ok=True, now=night + timedelta(minutes=9))
        lanes.tally(self.db, self.key, ok=False, error="weg", now=night + timedelta(days=1))
        history = lanes.runs(self.db, self.key)
        self.assertEqual([(run["status"], run["summary"]) for run in history],
                         [("failed", {"updated": 0, "failed": 1}), ("ok", {"updated": 2, "failed": 1})])
        self.assertEqual((history[1]["finished_at"], history[1]["error"]), (night + timedelta(minutes=9), "Zeitüberschreitung"))

    def test_history_is_capped_and_records_each_end_once(self):
        base = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        with mock.patch.object(lanes, "HISTORY_KEEP", 3):
            for minute in range(5):
                lanes.finish(self.db, self.key, now=base + timedelta(minutes=minute))
            lanes.record(self.db, self.key, finished_at=base + timedelta(minutes=4), status="ok")
            self.db.commit()
        history = lanes.runs(self.db, self.key)
        self.assertEqual([run["finished_at"].minute for run in history], [4, 3, 2])

    def test_third_failure_in_a_row_raises_one_alert(self):
        with mock.patch.object(lanes, "_alert") as alert:
            for _ in range(4):
                lanes.finish(self.db, self.key, status="failed", error="kaputt")
        alert.assert_called_once_with(self.key, "kaputt", 3)

    def test_request_waits_for_the_worker_but_never_interrupts_a_run(self):
        self.assertEqual(lanes.request(self.db, self.key), "requested")
        self.assertEqual(lanes.row(self.db, self.key)["state"], "requested")
        lanes.start(self.db, self.key)
        self.assertEqual(lanes.request(self.db, self.key), "running")
        self.assertEqual(lanes.row(self.db, self.key)["state"], "running")

    def test_plan_and_snapshot(self):
        now = datetime.now(timezone.utc)
        lanes.plan(self.db, self.key, state="off", next_due_at=None)
        self.assertEqual(lanes.row(self.db, self.key)["state"], "off")
        lanes.snapshot(self.db, self.key, state="waiting", summary={"queued": 2}, last_finished_at=now - timedelta(minutes=10),
                       last_status="ok")
        row = lanes.row(self.db, self.key)
        self.assertEqual((row["state"], row["last_summary"]), ("waiting", {"queued": 2}))


def _background(**overrides):
    values = {"night_start_hour": 1, "night_end_hour": 6, "case_summary": "night", "ocr_backfill": "hourly",
              "wiki_backfill": "immediate", "wiki_lint": "night", "wiki_quotes": "night", "wiki_lint_fix": True}
    values.update(overrides)
    return SimpleNamespace(**values)


def _settings(**overrides):
    values = {
        "ollama": SimpleNamespace(enabled=True, model="llama3.2:3b"),
        "wiki": SimpleNamespace(enabled=True, llm_claim_extraction=True),
        "documents": SimpleNamespace(trash_retention_days=30),
        "background": _background(),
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

    def render(self, rows, settings=None, backup=None, local=datetime(2026, 12, 18, 14, 0), pending=0, requested=False):
        tz = timezone(timedelta(hours=1))
        backup = backup or {"config": {"enabled": True, "time": "03:00"}, "is_running": False,
                            "last_run": {"status": "success", "started_at": self.now, "finished_at": self.now},
                            "next_run_at": self.now + timedelta(hours=14)}
        with mock.patch.object(background_overview.background_lanes, "rows", return_value={r["key"]: r for r in rows}), \
                mock.patch.object(background_overview, "SettingsService") as service, \
                mock.patch("app.services.backup.BackupService") as backup_service, \
                mock.patch.object(background_schedule, "local_now", return_value=local.replace(tzinfo=tz)), \
                mock.patch("app.services.wiki_quotes.pending_count", return_value=pending), \
                mock.patch("app.services.wiki_quotes.has_requests", return_value=requested):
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
        # Stündlich ab dem letzten Ende (vor 10 Std.): gleich wieder dran.
        self.assertEqual(lanes_["ocr_backfill"]["next"], {"text": "in Kürze"})
        self.assertEqual(lanes_["wiki_lint"]["next"]["at"].hour, 1)
        self.assertEqual((lanes_["wiki_lint"]["schedule_value"], [o["value"] for o in lanes_["wiki_lint"]["schedule_options"]]),
                         ("night", ["night", "off"]))
        self.assertTrue(all(lanes_[key]["can_run_now"] for key in ("case_summary", "ocr_backfill", "wiki_lint", "trash", "backup")))
        self.assertFalse(lanes_["documents"].get("can_run_now"))
        self.assertEqual(lanes_["wiki_lint"]["last"]["text"], "3 Auffälligkeiten, 2 Fakten als veraltet markiert")
        self.assertEqual(lanes_["trash"]["last"]["text"], "1 Dokument und 2 Notizen endgültig gelöscht")
        self.assertEqual(lanes_["maintenance"]["last"]["text"], "alles in Ordnung")
        self.assertEqual((lanes_["backup"]["schedule"], lanes_["backup"]["last"]["text"]), ("täglich 03:00 Uhr", "erfolgreich"))
        self.assertEqual(lanes_["wiki_backfill"]["state"], "unknown")

    def test_switched_off_lanes_say_why(self):
        lanes_ = self.render([], settings=_settings(
            ollama=SimpleNamespace(enabled=False, model=""),
            wiki=SimpleNamespace(enabled=False, llm_claim_extraction=True),
            documents=SimpleNamespace(trash_retention_days=0),
            background=_background(ocr_backfill="off"),
        ), backup={"config": {"enabled": False}, "is_running": False, "last_run": None, "next_run_at": None})
        for key in ("case_summary", "wiki_backfill", "wiki_quotes", "ocr_backfill", "wiki_lint", "trash", "backup"):
            self.assertEqual(lanes_[key]["state"], "off", key)
        self.assertEqual(lanes_["trash"]["next"]["text"], "Papierkorb wird nie automatisch geleert")
        self.assertEqual(lanes_["wiki_quotes"]["next"]["text"], "Wissen ist ausgeschaltet")
        # Voraussetzung fehlt: kein Knopf. Nur per Zeitplan aus: weiter von Hand startbar.
        self.assertEqual([key for key, lane in lanes_.items() if lane.get("can_run_now")], ["ocr_backfill"])

    def test_fact_extraction_waits_for_night_and_counts_open_documents(self):
        failed = self.now - timedelta(hours=9)
        lanes_ = self.render([_row("wiki_quotes", state="failed", last_finished_at=failed, last_status="failed",
                                   last_summary={"updated": 2, "failed": 1},
                                   last_error="Zeitüberschreitung des lokalen Modells")], pending=17)
        lane = lanes_["wiki_quotes"]
        self.assertEqual((lane["state"], lane["progress"], lane["next"]["at"].hour), ("failed", "17 Dokumente offen", 1))
        self.assertEqual(lane["last"]["text"], "2 Dokumente ausgewertet, 1 fehlgeschlagen")
        self.assertEqual(lane["last"]["error"], "Zeitüberschreitung des lokalen Modells")
        self.assertEqual([option["value"] for option in lane["schedule_options"]], ["night", "immediate", "off"])
        self.assertTrue(lane["can_run_now"])
        # Sobald der Worker frei ist: kein Nachttermin.
        lanes_ = self.render([], settings=_settings(background=_background(wiki_quotes="immediate")), pending=1)
        self.assertEqual(lanes_["wiki_quotes"]["next"], {"text": "sobald Importe erledigt sind"})
        # Lokale KI aus: kein Knopf, klarer Grund.
        lanes_ = self.render([], settings=_settings(ollama=SimpleNamespace(enabled=False, model="x")))
        self.assertEqual((lanes_["wiki_quotes"]["state"], lanes_["wiki_quotes"]["can_run_now"]), ("off", False))
        self.assertEqual(lanes_["wiki_quotes"]["next"]["text"], "Die lokale KI ist ausgeschaltet")

    def test_manually_queued_facts_display_the_next_night_window(self):
        settings = _settings(background=_background(wiki_quotes="off", night_start_hour=3))
        for rows, requested in (([_row("wiki_quotes", state="requested")], False), ([], True)):
            lane = self.render(rows, settings=settings, pending=2, requested=requested)["wiki_quotes"]
            self.assertEqual((lane["state"], lane["next"]["at"].hour), ("waiting", 3))

    def test_silent_worker_and_running_summary(self):
        lanes_ = self.render([
            _row("maintenance", last_finished_at=self.now - timedelta(minutes=20), last_status="ok"),
            _row("case_summary", state="running", last_finished_at=self.now, last_summary={"updated": 3}),
            _row("wiki_backfill", state="paused", last_summary={"processed": 3, "total": 9, "status": "paused"}),
        ], settings=_settings(background=_background(case_summary="immediate")))
        self.assertEqual(lanes_["maintenance"]["state"], "stale")
        self.assertEqual(lanes_["case_summary"]["next"]["text"], "läuft")
        self.assertFalse(lanes_["case_summary"]["can_run_now"])
        self.assertEqual(lanes_["case_summary"]["schedule_value"], "immediate")
        self.assertEqual((lanes_["wiki_backfill"]["progress"], lanes_["wiki_backfill"]["next"]["text"]),
                         ("3 von 9 Dokumenten", "pausiert"))

    def test_requested_lane_and_night_waiting_backfill(self):
        lanes_ = self.render([
            _row("wiki_lint", state="requested"),
            _row("wiki_backfill", state="waiting", last_summary={"processed": 0, "total": 4, "status": "queued"}),
        ], settings=_settings(background=_background(wiki_backfill="night")))
        self.assertEqual((lanes_["wiki_lint"]["state"], lanes_["wiki_lint"]["next"]["text"]),
                         ("requested", background_overview.REQUESTED_TEXT))
        self.assertEqual(lanes_["wiki_backfill"]["next"]["text"], "wartet aufs Nachtfenster ab 01:00 Uhr")

    def test_skipped_night_moves_every_night_lane(self):
        settings = _settings(background=_background(wiki_backfill="night", ocr_backfill="night",
                                                    night_skip_date=date(2026, 12, 19)))
        lanes_ = self.render([
            _row("ocr_backfill", last_finished_at=self.now), _row("wiki_lint", last_finished_at=self.now),
            _row("wiki_backfill", state="waiting", last_summary={"processed": 0, "total": 4, "status": "queued"}),
        ], settings=settings, pending=2)
        for key in ("case_summary", "wiki_quotes", "ocr_backfill", "wiki_lint"):
            self.assertEqual((lanes_[key]["next"]["at"].day, lanes_[key]["next"]["at"].hour), (20, 1), key)
        self.assertEqual(lanes_["wiki_backfill"]["next"]["text"], "wartet aufs Nachtfenster ab 20.12., 01:00 Uhr")

    def test_request_run_checks_the_lane_and_its_prerequisites(self):
        from app.core.errors import BadRequestError, NotFoundError

        with mock.patch.object(background_overview, "SettingsService") as service, \
                mock.patch.object(background_overview.background_lanes, "request", return_value="requested") as request:
            service.return_value.get_settings.return_value = _settings(wiki=SimpleNamespace(enabled=False))
            with self.assertRaises(NotFoundError):
                background_overview.request_run(mock.Mock(), "documents")
            with self.assertRaises(BadRequestError):
                background_overview.request_run(mock.Mock(), "wiki_lint")
            self.assertEqual(background_overview.request_run(mock.Mock(), "ocr_backfill"), "requested")
        request.assert_called_once()

    def test_run_texts_and_history_flags(self):
        text_ = background_overview.run_text
        self.assertEqual(text_("case_summary", {"updated": 3, "failed": 1}, "ok"), "3 Dossiers aktualisiert, 1 fehlgeschlagen")
        self.assertEqual(text_("trash", {"documents": 0, "notes": 1}, "ok"), "1 Notiz endgültig gelöscht")
        self.assertIsNone(text_("wiki_lint", {}, "failed"))
        lanes_ = self.render([])
        self.assertEqual({key for key, lane in lanes_.items() if lane["has_history"]}, set(background_overview.HISTORY_LANES))

    def test_history_texts_and_unknown_lanes(self):
        from app.core.errors import NotFoundError

        stored = [{"started_at": None, "finished_at": self.now, "status": "ok", "summary": {"queued": 4},
                   "error": None, "trigger": "manual"}]
        with mock.patch.object(background_overview.background_lanes, "runs", return_value=stored):
            result = background_overview.history(mock.Mock(), "ocr_backfill")
        self.assertEqual((result["label"], result["runs"][0]["text"], result["runs"][0]["trigger"]),
                         ("OCR nachholen", "4 Dokumente eingereiht", "manual"))
        with self.assertRaises(NotFoundError):
            background_overview.history(mock.Mock(), "maintenance")

    def test_warnings_for_repeated_failures_and_a_silent_worker(self):
        rows = {
            "case_summary": _row("case_summary", failures_in_row=3, last_error="Ollama nicht erreichbar"),
            "trash": _row("trash", failures_in_row=2),
            "maintenance": _row("maintenance", last_finished_at=self.now - timedelta(minutes=12)),
        }
        with mock.patch.object(background_overview.background_lanes, "rows", return_value=rows):
            result = background_overview.warnings(mock.Mock(), now=self.now)["warnings"]
        self.assertEqual([(w["key"], w["text"]) for w in result], [
            ("case_summary", "ist 3-mal in Folge fehlgeschlagen."),
            ("maintenance", "meldet sich seit 12 Min. nicht – Hintergrundläufe stehen still."),
        ])
        self.assertEqual(result[0]["error"], "Ollama nicht erreichbar")

    def test_broken_lane_does_not_empty_the_tab(self):
        with mock.patch.dict(background_overview.BUILDERS, {"trash": mock.Mock(side_effect=KeyError("x"))}):
            lanes_ = self.render([])
        self.assertEqual(lanes_["trash"]["state"], "unknown")
        self.assertEqual(len(lanes_), len(background_overview.LANES))


if __name__ == "__main__":
    unittest.main()
