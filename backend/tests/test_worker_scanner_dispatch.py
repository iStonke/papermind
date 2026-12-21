import json
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

from app.worker import main as worker_main


class ScannerDispatchLoopTest(unittest.TestCase):
    """Der Scanner-Dispatch läuft in einem eigenen Thread, damit UI-Scans nicht
    hinter langlaufender OCR/Bereinigung/LLM-Voranalyse im seriellen Haupt-Loop
    warten. Geprüft wird der Thread-Vertrag, nicht die Scanner-Hardware."""

    def _run_loop_briefly(self, drain_side_effect=None, iterations=3):
        stop_event = threading.Event()
        drain_calls = []

        def fake_drain():
            drain_calls.append(time.monotonic())
            if drain_side_effect is not None:
                drain_side_effect(len(drain_calls))
            if len(drain_calls) >= iterations:
                stop_event.set()

        with mock.patch.object(worker_main, "_sync_scanner_live_mode_config"), \
             mock.patch.object(worker_main, "_sync_scanner_scan_status"), \
             mock.patch.object(worker_main, "_collect_scanner_scan_results"), \
             mock.patch.object(worker_main, "_drain_scanner_scan_commands", side_effect=fake_drain), \
             mock.patch.object(worker_main, "SCANNER_CONFIG_SYNC_INTERVAL_SECONDS", 0.01):
            thread = threading.Thread(
                target=worker_main._run_scanner_dispatch_loop,
                args=(stop_event,),
                daemon=True,
            )
            thread.start()
            thread.join(timeout=5)
        return thread, stop_event, drain_calls

    def test_loop_drains_repeatedly_and_stops_on_event(self) -> None:
        thread, stop_event, drain_calls = self._run_loop_briefly(iterations=3)
        self.assertFalse(thread.is_alive(), "Loop endet nach gesetztem Stop-Event")
        self.assertGreaterEqual(len(drain_calls), 3, "Dispatch läuft wiederholt, nicht nur einmal")

    def test_iteration_error_does_not_kill_thread(self) -> None:
        def raise_once(call_number):
            if call_number == 1:
                raise RuntimeError("transienter DB-Fehler")

        thread, _stop_event, drain_calls = self._run_loop_briefly(
            drain_side_effect=raise_once, iterations=3
        )
        self.assertFalse(thread.is_alive())
        # Nach dem Fehler in Iteration 1 muss der Thread weiterlaufen.
        self.assertGreaterEqual(len(drain_calls), 3, "Ein Fehler beendet den Thread nicht")


class ScannerLivePreviewSyncTest(unittest.TestCase):
    def test_preview_is_published_atomically_and_removed_after_scan(self) -> None:
        scanner_id = uuid.uuid4()
        with tempfile.TemporaryDirectory() as drop_raw, tempfile.TemporaryDirectory() as storage_raw:
            drop = Path(drop_raw)
            storage = Path(storage_raw)
            (drop / worker_main.SCANNER_LIVE_PREVIEW_FILENAME).write_bytes(b"png-preview")
            (drop / worker_main.SCANNER_LIVE_PREVIEW_STATUS_FILENAME).write_text(
                "PROGRESS=42\nREVISION=7\n",
                encoding="utf-8",
            )

            with mock.patch.object(worker_main, "_storage_root", return_value=storage):
                worker_main._sync_scanner_live_preview(drop, scanner_id, active=True)
                preview, metadata = worker_main._scanner_live_preview_targets(scanner_id)
                self.assertEqual(preview.read_bytes(), b"png-preview")
                self.assertEqual(json.loads(metadata.read_text(encoding="utf-8")), {"progress": 42, "revision": 7})

                worker_main._sync_scanner_live_preview(drop, scanner_id, active=False)
                self.assertFalse(preview.exists())
                self.assertFalse(metadata.exists())


if __name__ == "__main__":
    unittest.main()


class ScannerHostResultTest(unittest.TestCase):
    """Abbruch und Fehler meldet der Host über Ergebnisdateien zurück."""

    def _collect(self, files: dict[str, str]):
        service = mock.Mock()
        service.fail_scan_job.return_value = object()
        session = mock.MagicMock()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, content in files.items():
                (root / name).write_text(content)
            with mock.patch.object(worker_main, "_import_inbox_drop_root", return_value=root), \
                 mock.patch.object(worker_main, "SessionLocal", return_value=session), \
                 mock.patch.object(worker_main, "ScannerService", return_value=service):
                worker_main._collect_scanner_scan_results()
            remaining = sorted(path.name for path in root.iterdir())
        return service, remaining

    def test_host_outcomes_end_the_named_jobs_and_files_are_consumed(self) -> None:
        cancelled, failed = uuid.uuid4(), uuid.uuid4()
        service, remaining = self._collect({
            f".papermind-scan-result-{cancelled}": "cancelled\n",
            f".papermind-scan-result-{failed}": "failed\n",
            ".papermind-scan-result-kaputt": "failed\n",
            f".papermind-scan-result-{uuid.uuid4()}.part": "failed\n",
        })
        calls = {call.kwargs["job_id"]: call.kwargs["error_kind"] for call in service.fail_scan_job.call_args_list}
        self.assertEqual(calls, {cancelled: "cancelled", failed: "failed"})
        self.assertEqual(len(remaining), 1)
        self.assertTrue(remaining[0].endswith(".part"), "halbfertige Meldungen bleiben liegen")

    def test_unknown_outcome_is_ignored_but_removed(self) -> None:
        service, remaining = self._collect({f".papermind-scan-result-{uuid.uuid4()}": "ready\n"})
        service.fail_scan_job.assert_not_called()
        self.assertEqual(remaining, [])
