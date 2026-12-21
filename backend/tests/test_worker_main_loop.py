import contextlib
import threading
import time
import unittest
import uuid
from datetime import datetime
from types import SimpleNamespace
from unittest import mock

from sqlalchemy.exc import OperationalError

from app.services.maintenance import MaintenanceActive
from app.worker import main as worker_main


def _db_error() -> OperationalError:
    return OperationalError("SELECT 1", {}, Exception("server closed the connection unexpectedly"))


class MainLoopErrorGuardTest(unittest.TestCase):
    """Befund 1: Ein transienter DB-Fehler darf den Worker-Prozess nicht beenden."""

    def test_db_error_in_iteration_does_not_end_loop(self) -> None:
        stop_event = threading.Event()
        calls = []

        def iteration(_loop):
            calls.append(time.monotonic())
            if len(calls) <= 2:
                raise _db_error()
            stop_event.set()

        with mock.patch.object(worker_main, "_main_loop_error_backoff", return_value=0.0) as backoff, \
             mock.patch.object(worker_main, "_touch_worker_health"):
            thread = threading.Thread(
                target=worker_main._run_main_loop,
                args=(object(),),
                kwargs={"stop_event": stop_event, "iteration": iteration},
                daemon=True,
            )
            thread.start()
            thread.join(timeout=5)

        self.assertFalse(thread.is_alive())
        self.assertEqual(len(calls), 3, "Nach zwei DB-Fehlern läuft der Loop weiter")
        self.assertEqual([call.args[0] for call in backoff.call_args_list], [1, 2])

    def test_failure_counter_resets_after_successful_iteration(self) -> None:
        stop_event = threading.Event()
        outcomes = iter([_db_error(), None, _db_error(), "stop"])

        def iteration(_loop):
            outcome = next(outcomes)
            if outcome == "stop":
                stop_event.set()
            elif outcome is not None:
                raise outcome

        with mock.patch.object(worker_main, "_main_loop_error_backoff", return_value=0.0) as backoff, \
             mock.patch.object(worker_main, "_touch_worker_health"):
            worker_main._run_main_loop(object(), stop_event=stop_event, iteration=iteration)

        self.assertEqual([call.args[0] for call in backoff.call_args_list], [1, 1])

    def test_backoff_grows_exponentially_and_is_capped(self) -> None:
        with mock.patch.object(worker_main, "settings", SimpleNamespace(worker_poll_interval_seconds=1)):
            delays = [worker_main._main_loop_error_backoff(n) for n in range(1, 9)]
        self.assertEqual(delays[:5], [1.0, 2.0, 4.0, 8.0, 16.0])
        self.assertTrue(all(delay == worker_main.MAIN_LOOP_ERROR_BACKOFF_MAX_SECONDS for delay in delays[5:]))

    def test_iteration_does_not_block_when_maintenance_starts(self) -> None:
        loop = SimpleNamespace(controlled_futures={}, document_dispatch=mock.Mock())
        with mock.patch.object(worker_main, "claim_queued", return_value=None), \
             mock.patch("app.services.maintenance.is_maintenance_active", return_value=False), \
             mock.patch("app.services.maintenance.acquire_write_activity", side_effect=MaintenanceActive("busy")), \
             mock.patch.object(worker_main, "_touch_worker_health") as health, \
             mock.patch.object(worker_main.time, "sleep") as sleep:
            worker_main._main_loop_iteration(loop)

        loop.document_dispatch.dispatch.assert_not_called()
        health.assert_called_with(state="maintenance")
        sleep.assert_called_once()


class WikiBackfillLaneTest(unittest.TestCase):
    """Befund 2: Ein Wiki-Backfill-Batch läuft in eigener Spur statt im Haupt-Loop."""

    def setUp(self) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.loop = SimpleNamespace(
            document_dispatch=SimpleNamespace(busy=False),
            wiki_executor=worker_main.ThreadPoolExecutor(max_workers=1),
            wiki_future=None,
        )
        self.admission = mock.Mock()

    def tearDown(self) -> None:
        self.release.set()
        self.loop.wiki_executor.shutdown(wait=True)

    def _patches(self, claim):
        def slow_batch(_run_id, _lease_token):
            self.started.set()
            self.release.wait(5)

        return (
            mock.patch("app.services.maintenance.acquire_write_activity", return_value=self.admission),
            mock.patch.object(worker_main, "_claim_next_wiki_backfill", side_effect=claim),
            mock.patch.object(worker_main, "_process_wiki_backfill", side_effect=slow_batch),
            mock.patch.object(worker_main, "_heartbeat_wiki_backfill", return_value=True),
        )

    def test_dispatch_returns_while_batch_runs_and_claims_only_once(self) -> None:
        claim = mock.Mock(return_value=(uuid.uuid4(), uuid.uuid4()))
        patches = self._patches(claim)
        with patches[0], patches[1], patches[2], patches[3]:
            started_at = time.monotonic()
            self.assertTrue(worker_main._dispatch_wiki_backfill(self.loop))
            self.assertLess(time.monotonic() - started_at, 1.0, "Dispatch blockiert den Haupt-Loop nicht")
            self.assertTrue(self.started.wait(2))
            self.assertFalse(worker_main._dispatch_wiki_backfill(self.loop), "kein zweiter Batch parallel")
            self.assertEqual(claim.call_count, 1)
            self.release.set()
            self.loop.wiki_future.result(timeout=5)
        self.admission.close.assert_called_once()

    def test_no_claim_while_document_lanes_are_busy(self) -> None:
        claim = mock.Mock(return_value=(uuid.uuid4(), uuid.uuid4()))
        self.loop.document_dispatch.busy = True
        patches = self._patches(claim)
        with patches[0], patches[1], patches[2], patches[3]:
            self.assertFalse(worker_main._dispatch_wiki_backfill(self.loop))
        claim.assert_not_called()

    def test_admission_released_when_nothing_to_claim(self) -> None:
        patches = self._patches(mock.Mock(return_value=None))
        with patches[0], patches[1], patches[2], patches[3]:
            self.assertFalse(worker_main._dispatch_wiki_backfill(self.loop))
        self.admission.close.assert_called_once()
        self.assertIsNone(self.loop.wiki_future)


class MainLoopWatchdogTest(unittest.TestCase):
    """Befund 3: Ein festhängender Haupt-Loop beendet den Prozess für den Docker-Neustart."""

    def setUp(self) -> None:
        self.original_tick = worker_main._main_loop_tick

    def tearDown(self) -> None:
        worker_main._main_loop_tick = self.original_tick

    def _run_watchdog(self, *, stall_seconds: float, keep_alive: bool, duration: float = 0.5):
        stop_event = threading.Event()
        exit_process = mock.Mock(side_effect=lambda _code: stop_event.set())
        worker_main._mark_main_loop_alive()
        thread = threading.Thread(
            target=worker_main._run_main_loop_watchdog,
            args=(stop_event,),
            kwargs={"stall_seconds": stall_seconds, "exit_process": exit_process},
            daemon=True,
        )
        thread.start()
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline and not stop_event.is_set():
            if keep_alive:
                worker_main._mark_main_loop_alive()
            time.sleep(0.01)
        stop_event.set()
        thread.join(timeout=2)
        return exit_process

    def test_stalled_loop_exits_process(self) -> None:
        exit_process = self._run_watchdog(stall_seconds=0.1, keep_alive=False)
        exit_process.assert_called_once_with(worker_main.MAIN_LOOP_STALL_EXIT_CODE)

    def test_live_loop_is_left_alone(self) -> None:
        exit_process = self._run_watchdog(stall_seconds=0.2, keep_alive=True)
        exit_process.assert_not_called()

    def test_main_loop_marks_itself_alive_each_iteration(self) -> None:
        stop_event = threading.Event()
        worker_main._main_loop_tick = 0.0
        ticks = []

        def iteration(_loop):
            ticks.append(worker_main._main_loop_tick)
            if len(ticks) >= 2:
                stop_event.set()

        worker_main._run_main_loop(object(), stop_event=stop_event, iteration=iteration)
        self.assertTrue(all(tick > 0.0 for tick in ticks))
        self.assertLessEqual(ticks[0], ticks[1])


if __name__ == "__main__":
    unittest.main()


class CaseSummaryLaneTest(unittest.TestCase):
    """„Stand der Dinge“ läuft in eigener Spur und nur, wenn alles andere ruht."""

    def setUp(self) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.loop = SimpleNamespace(
            document_dispatch=SimpleNamespace(busy=False), wiki_future=None, controlled_futures={},
            summary_executor=worker_main.ThreadPoolExecutor(max_workers=1), summary_future=None,
            summary_file_id=None, summary_backoff={}, last_case_summary_check_at=0.0,
        )
        self.admission = mock.Mock()
        self.file_id = uuid.uuid4()

    def tearDown(self) -> None:
        self.release.set()
        self.loop.summary_executor.shutdown(wait=True)

    def _patches(self, due, run=None, briefing_due=None, requested=None):
        def slow(_owner, _file, _admission, _kind="summary"):
            self.started.set()
            self.release.wait(5)

        self.briefing_due = briefing_due or mock.Mock(return_value=None)
        self.requested = requested or mock.Mock(return_value=None)
        stack = contextlib.ExitStack()
        for patch in (
            mock.patch("app.services.maintenance.acquire_write_activity", return_value=self.admission),
            mock.patch("app.services.case_file_summary.next_due", side_effect=due),
            mock.patch.object(worker_main, "SessionLocal"),
            mock.patch.object(worker_main, "_run_case_summary", side_effect=run or slow),
            mock.patch("app.services.case_file_briefing.next_due", side_effect=self.briefing_due),
            mock.patch("app.services.case_file_briefing.schedule_allows", return_value=(True, False)),
            mock.patch("app.services.case_file_briefing.next_requested", side_effect=self.requested),
            mock.patch("app.services.case_file_briefing.recover_orphans"),
        ):
            stack.enter_context(patch)
        return stack

    def test_one_refresh_at_a_time_without_blocking_the_loop(self) -> None:
        due = mock.Mock(return_value=(uuid.uuid4(), self.file_id, "missing"))
        p = self._patches(due)
        with p:
            started_at = time.monotonic()
            self.assertTrue(worker_main._dispatch_case_summary(self.loop))
            self.assertLess(time.monotonic() - started_at, 1.0)
            self.assertTrue(self.started.wait(2))
            self.loop.last_case_summary_check_at = 0.0
            self.assertFalse(worker_main._dispatch_case_summary(self.loop), "kein zweiter Lauf parallel")
            self.assertEqual(due.call_count, 1)
            self.release.set()
            self.loop.summary_future.result(timeout=5)
            self.loop.last_case_summary_check_at = time.monotonic()
            due.return_value = None
            worker_main._dispatch_case_summary(self.loop)
            self.assertEqual(due.call_count, 2, "nach Erfolg sofort das nächste fällige Dossier prüfen")

    def test_waits_for_interval_and_idle_lanes(self) -> None:
        due = mock.Mock(return_value=(uuid.uuid4(), self.file_id, "missing"))
        p = self._patches(due)
        with p:
            self.loop.last_case_summary_check_at = time.monotonic()
            self.assertFalse(worker_main._dispatch_case_summary(self.loop))
            self.loop.last_case_summary_check_at = 0.0
            self.loop.document_dispatch.busy = True
            self.assertFalse(worker_main._dispatch_case_summary(self.loop))
            self.loop.document_dispatch.busy = False
            self.loop.controlled_futures = {"preanalysis": mock.Mock(done=mock.Mock(return_value=False))}
            self.assertFalse(worker_main._dispatch_case_summary(self.loop))
        due.assert_not_called()

    def test_failed_refresh_backs_off_for_that_file(self) -> None:
        due = mock.Mock(return_value=(uuid.uuid4(), self.file_id, "changed"))
        p = self._patches(due, run=mock.Mock(side_effect=RuntimeError("Ollama nicht erreichbar")))
        with p:
            self.assertTrue(worker_main._dispatch_case_summary(self.loop))
            self.loop.summary_future.exception(timeout=5)
            self.loop.last_case_summary_check_at = 0.0
            due.return_value = None
            self.assertFalse(worker_main._dispatch_case_summary(self.loop))
        self.assertIn(self.file_id, self.loop.summary_backoff)
        self.assertEqual(due.call_args.kwargs["skip"], frozenset({self.file_id}))

    def test_briefings_follow_once_no_summary_is_due_and_back_off_separately(self) -> None:
        due = mock.Mock(return_value=None)
        briefing_due = mock.Mock(return_value=(uuid.uuid4(), self.file_id, "changed"))
        run = mock.Mock(side_effect=RuntimeError("Ollama nicht erreichbar"))
        p = self._patches(due, run=run, briefing_due=briefing_due)
        with p:
            self.assertTrue(worker_main._dispatch_case_summary(self.loop))
            self.loop.summary_future.exception(timeout=5)
            self.assertEqual(run.call_args.args[3], "briefing")
            self.loop.last_case_summary_check_at = 0.0
            self.loop.last_briefing_request_check_at = 0.0
            briefing_due.return_value = None
            self.assertFalse(worker_main._dispatch_case_summary(self.loop))
        self.assertIn(("briefing", self.file_id), self.loop.summary_backoff)
        # Ein gescheitertes Briefing hält die Zusammenfassung desselben Dossiers nicht auf.
        self.assertEqual(due.call_args.kwargs["skip"], frozenset())
        self.assertEqual(briefing_due.call_args.kwargs["skip"], frozenset({self.file_id}))

    def test_requested_briefing_starts_without_interval_and_before_summaries(self) -> None:
        due = mock.Mock(return_value=(uuid.uuid4(), uuid.uuid4(), "missing"))
        requested = mock.Mock(return_value=(uuid.uuid4(), self.file_id, "requested"))
        p = self._patches(due, requested=requested)
        with p:
            self.loop.last_case_summary_check_at = time.monotonic()
            self.assertTrue(worker_main._dispatch_case_summary(self.loop))
            self.assertTrue(self.started.wait(2))
            self.assertEqual((self.loop.summary_kind, self.loop.summary_file_id), ("briefing", self.file_id))
            self.release.set()
            self.loop.summary_future.result(timeout=5)

    def test_requests_are_checked_every_few_seconds_only(self) -> None:
        due = mock.Mock(return_value=None)
        p = self._patches(due)
        with p:
            self.loop.last_case_summary_check_at = time.monotonic()
            self.assertFalse(worker_main._dispatch_case_summary(self.loop))
            self.assertFalse(worker_main._dispatch_case_summary(self.loop))
            self.assertEqual(self.requested.call_count, 1)
        due.assert_not_called()


class BackgroundLaneReportTest(unittest.TestCase):
    """Geplante Läufe melden sich im Reiter „Hintergrund“, ohne den Worker zu gefährden."""

    next_due = worker_main.datetime(2026, 12, 19, 1, 0, tzinfo=worker_main.timezone.utc)

    def run_lane(self, function):
        calls = []
        with mock.patch.object(worker_main, "_report_lane", side_effect=lambda fn, *a, **kw: calls.append((fn.__name__, a, kw))):
            worker_main._run_lane("trash", function, next_due=lambda: self.next_due)
        return calls

    def test_switched_off_lane_is_marked_off_without_start(self) -> None:
        calls = self.run_lane(lambda begin: None)
        self.assertEqual([(name, kw.get("state")) for name, _a, kw in calls], [("plan", "off")])

    def test_successful_lane_reports_start_summary_and_next_run(self) -> None:
        def work(begin):
            begin()
            return {"documents": 2, "notes": 0}

        calls = self.run_lane(work)
        self.assertEqual([name for name, _a, _kw in calls], ["start", "finish"])
        finish = calls[1][2]
        self.assertEqual(finish["summary"], {"documents": 2, "notes": 0})
        self.assertEqual(finish["next_due_at"], self.next_due)

    def test_failing_lane_is_reported_and_not_raised(self) -> None:
        def work(begin):
            begin()
            raise RuntimeError("Platte voll")

        with self.assertLogs("papermind.worker", level="ERROR"):
            calls = self.run_lane(work)
        self.assertEqual(calls[-1][0], "finish")
        self.assertEqual(calls[-1][2]["status"], "failed")
        self.assertEqual(str(calls[-1][2]["error"]), "Platte voll")

    def check(self, stored, background=None, wiki=True, retention=30):
        from types import SimpleNamespace as NS

        app_settings = NS(
            background=NS(**{"night_start_hour": 1, "night_end_hour": 6, "ocr_backfill": "hourly",
                             "wiki_lint": "night", "wiki_backfill": "immediate", **(background or {})}),
            wiki=NS(enabled=wiki), documents=NS(trash_retention_days=retention),
        )
        rows = {key: {"state": "idle", "last_finished_at": None, **row} for key, row in stored.items()}
        local = worker_main.datetime(2026, 12, 18, 14, 0, tzinfo=worker_main.timezone.utc)
        with mock.patch.object(worker_main, "SessionLocal"), \
                mock.patch("app.services.background_lanes.rows", return_value=rows), \
                mock.patch.object(worker_main, "SettingsService") as service, \
                mock.patch("app.services.background_schedule.local_now", return_value=local):
            service.return_value.get_settings.return_value = app_settings
            return worker_main._check_lanes()

    def test_due_lanes_count_from_the_last_finish_in_the_database(self) -> None:
        recent = worker_main.datetime(2026, 12, 18, 13, 30, tzinfo=worker_main.timezone.utc)
        # Noch nie gelaufen: beim ersten Durchgang fällig – außer der Wissensprüfung, die nachts läuft.
        self.assertEqual(self.check({}).due, ["trash", "ocr_backfill"])
        # Vor 30 Minuten gelaufen: nichts fällig, auch nach einem Neustart des Workers.
        self.assertEqual(self.check({"trash": {"last_finished_at": recent}, "ocr_backfill": {"last_finished_at": recent}}).due, [])
        # Abgeschaltet ist nicht fällig, „Jetzt ausführen“ schon.
        check = self.check({"ocr_backfill": {"state": "requested"}, "wiki_lint": {"state": "requested"}},
                           background={"ocr_backfill": "off"}, retention=0)
        self.assertEqual((check.due, check.requested), (["ocr_backfill", "wiki_lint"], {"ocr_backfill", "wiki_lint"}))

    def test_requested_lanes_run_as_manual(self) -> None:
        from types import SimpleNamespace as NS

        check = NS(settings=NS(), due=["trash", "wiki_lint"], requested={"wiki_lint"})
        with mock.patch.object(worker_main, "_run_lane") as run_lane, \
                mock.patch.object(worker_main, "_scheduled_next_due"):
            worker_main._run_due_lanes(check)
        self.assertEqual([(call.args[0], call.kwargs["trigger"]) for call in run_lane.call_args_list],
                         [("trash", "schedule"), ("wiki_lint", "manual")])

    def test_lane_check_survives_database_errors(self) -> None:
        with mock.patch.object(worker_main, "SessionLocal", side_effect=RuntimeError("DB weg")), \
                self.assertLogs("papermind.worker", level="WARNING"):
            self.assertIsNone(worker_main._check_lanes())

    def test_wiki_backfill_waits_for_the_night_window_when_set_to_night(self) -> None:
        from types import SimpleNamespace as NS

        night = NS(settings=NS(background=NS(wiki_backfill="night", night_start_hour=1, night_end_hour=6)))
        at = lambda hour: worker_main.datetime(2026, 12, 18, hour, 0, tzinfo=worker_main.timezone.utc)  # noqa: E731
        with mock.patch("app.services.background_schedule.local_now", return_value=at(14)):
            self.assertFalse(worker_main._wiki_backfill_allowed(night))
            self.assertTrue(worker_main._wiki_backfill_allowed(None))
        with mock.patch("app.services.background_schedule.local_now", return_value=at(2)):
            self.assertTrue(worker_main._wiki_backfill_allowed(night))


class WikiQuotesLaneTest(unittest.TestCase):
    """„Fakten entnehmen“: ein Dokument zur Zeit, nach Zeitplan und nur bei ruhendem Worker."""

    def setUp(self) -> None:
        self.loop = SimpleNamespace(
            document_dispatch=SimpleNamespace(busy=False), wiki_future=None, summary_future=None, controlled_futures={},
            quotes_executor=worker_main.ThreadPoolExecutor(max_workers=1), quotes_future=None,
            quotes_document_id=None, quotes_backoff={}, quotes_manual=False, last_quotes_check_at=0.0,
            lane_check=self._check("immediate"),
        )
        self.document_id = uuid.uuid4()

    def tearDown(self) -> None:
        self.loop.quotes_executor.shutdown(wait=True)

    @staticmethod
    def _check(mode, requested=(), quote_requests=False):
        background = SimpleNamespace(wiki_quotes=mode, night_start_hour=3, night_end_hour=6)
        return SimpleNamespace(settings=SimpleNamespace(background=background), requested=set(requested),
                               quote_requests=quote_requests)

    def _patches(self, due, result):
        return (
            mock.patch("app.services.maintenance.acquire_write_activity", return_value=mock.Mock()),
            mock.patch("app.services.wiki_quotes.next_document", side_effect=due),
            mock.patch.object(worker_main, "SessionLocal"),
            mock.patch.object(worker_main, "_run_wiki_quotes", return_value=result),
            mock.patch.object(worker_main, "_report_lane"),
        )

    def test_extracts_one_document_and_reports_it(self) -> None:
        due = mock.Mock(return_value=(uuid.uuid4(), self.document_id))
        p = self._patches(due, {"status": "ok", "quotes": 3})
        with p[0], p[1], p[2], p[3], p[4] as report:
            self.assertTrue(worker_main._dispatch_wiki_quotes(self.loop))
            self.loop.quotes_future.result(timeout=5)
            due.return_value = None
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
        tallies = [call for call in report.call_args_list if call.args[1] == "wiki_quotes" and "ok" in call.kwargs]
        self.assertEqual([call.kwargs["ok"] for call in tallies], [True])
        self.assertEqual(due.call_count, 2, "nach einem Dokument sofort das nächste suchen")

    def test_failed_document_backs_off_and_is_reported_as_failed(self) -> None:
        due = mock.Mock(return_value=(uuid.uuid4(), self.document_id))
        p = self._patches(due, {"status": "failed", "error": "Zeitüberschreitung des lokalen Modells"})
        with p[0], p[1], p[2], p[3], p[4] as report:
            self.assertTrue(worker_main._dispatch_wiki_quotes(self.loop))
            self.loop.quotes_future.result(timeout=5)
            due.return_value = None
            worker_main._dispatch_wiki_quotes(self.loop)
        self.assertIn(self.document_id, self.loop.quotes_backoff)
        self.assertIn(self.document_id, due.call_args.kwargs["skip"])
        failed = [call for call in report.call_args_list if call.kwargs.get("ok") is False]
        self.assertEqual(failed[0].kwargs["error"], "Zeitüberschreitung des lokalen Modells")

    def test_daytime_schedule_and_document_work_hold_back_extraction(self) -> None:
        due = mock.Mock(return_value=None)
        p = self._patches(due, {"status": "ok"})
        afternoon = datetime(2026, 12, 19, 14, 0).astimezone()
        with p[0], p[1], p[2], p[3], p[4], \
                mock.patch("app.services.background_schedule.local_now", return_value=afternoon):
            self.loop.lane_check = self._check("night")
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
            self.loop.lane_check = self._check("off")
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
            self.loop.lane_check = self._check("immediate")
            self.loop.document_dispatch.busy = True
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
            due.assert_not_called()
            self.loop.document_dispatch.busy = False
            self.loop.lane_check = self._check("night", requested={"wiki_quotes"}, quote_requests=True)
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
            self.assertEqual(self.loop.lane_check.requested, {"wiki_quotes"})
            due.assert_not_called()

    def test_dossier_requests_at_night_start_even_while_documents_are_processed(self) -> None:
        due = mock.Mock(return_value=(uuid.uuid4(), self.document_id))
        p = self._patches(due, {"status": "ok", "quotes": 1})
        with p[0], p[1], p[2], p[3], p[4], mock.patch("app.services.background_schedule.local_now",
                                                        return_value=datetime(2026, 12, 19, 3).astimezone()):
            self.loop.lane_check = self._check("immediate", quote_requests=True)
            self.loop.document_dispatch.busy = True
            self.loop.wiki_future = mock.Mock(done=mock.Mock(return_value=False))
            self.assertTrue(worker_main._dispatch_wiki_quotes(self.loop))
            self.assertEqual(due.call_args.kwargs["requested_only"], True, "neben Dokumentarbeit nur Angefordertes")
            self.loop.quotes_future.result(timeout=5)
            self.loop.quotes_future = None
            # „Stand der Dinge“ nutzt dasselbe Modell und geht vor.
            self.loop.summary_future = mock.Mock(done=mock.Mock(return_value=False))
            self.loop.last_quotes_check_at = 0.0
            due.reset_mock()
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
            due.assert_not_called()

    def test_global_manual_round_waits_until_three_and_finishes_only_current_document_at_cutoff(self) -> None:
        due = mock.Mock(return_value=(uuid.uuid4(), self.document_id))
        p = self._patches(due, {"status": "ok", "quotes": 1})
        self.loop.lane_check = self._check("off", requested={"wiki_quotes"})
        with p[0], p[1], p[2], p[3], p[4] as report, \
                mock.patch("app.services.background_schedule.local_now") as local, \
                mock.patch("app.services.wiki_quotes.request_open", return_value=True) as enqueue, \
                mock.patch("app.services.background_lanes.plan") as plan:
            local.return_value = datetime(2026, 12, 19, 2, 59).astimezone()
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
            enqueue.assert_not_called()
            due.assert_not_called()
            local.return_value = datetime(2026, 12, 19, 3).astimezone()
            self.assertTrue(worker_main._dispatch_wiki_quotes(self.loop))
            enqueue.assert_called_once()
            plan.assert_called_once()
            self.assertTrue(due.call_args.kwargs["requested_only"])
            self.loop.quotes_future.result(timeout=5)
            local.return_value = datetime(2026, 12, 19, 6).astimezone()
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
            self.assertEqual(due.call_count, 1)
            self.assertTrue(self.loop.lane_check.quote_requests)
            tallies = [call for call in report.call_args_list if call.kwargs.get("ok") is True]
            self.assertEqual([call.kwargs["trigger"] for call in tallies], ["manual"])

    def test_immediate_mode_does_not_take_manually_requested_documents_during_the_day(self) -> None:
        due = mock.Mock(return_value=None)
        p = self._patches(due, {"status": "ok"})
        self.loop.lane_check = self._check("immediate", quote_requests=True)
        with p[0], p[1], p[2], p[3], p[4], mock.patch("app.services.background_schedule.local_now",
                                                        return_value=datetime(2026, 12, 19, 14).astimezone()):
            self.assertFalse(worker_main._dispatch_wiki_quotes(self.loop))
        self.assertFalse(due.call_args.kwargs["include_requested"])
