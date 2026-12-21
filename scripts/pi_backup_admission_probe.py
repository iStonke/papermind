"""Cross-container competition test using a private backup lock and fake NAS work."""
import json
import os
from pathlib import Path
import re
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services import background_activity
from app.services.backup import BackupService
from app.services.maintenance import system_state_dir


def wait_for(path, *, timeout=35):
    end = time.monotonic() + timeout
    while not path.is_file():
        if time.monotonic() >= end:
            raise RuntimeError("fixture synchronization timed out")
        time.sleep(0.1)


def session_factory():
    return MagicMock()


def manual(directory):
    from app.routers import backup as backup_router

    threads = []

    def make_thread(*args, **kwargs):
        thread = threading.Thread(*args, **kwargs)
        threads.append(thread)
        return thread

    def fake_backup(kind, *, apply_retention, preserve_to):
        assert kind == "manual" and apply_retention and preserve_to is None
        (directory / "manual-started").touch()
        wait_for(directory / "release-manual")
        return SimpleNamespace(status="success", error=None)

    with (
        patch("app.db.session.SessionLocal", session_factory()),
        patch.object(backup_router, "read_restore_status", return_value=None),
        patch.object(backup_router, "threading", SimpleNamespace(Thread=make_thread)),
        patch.object(BackupService, "_run_backup_locked", side_effect=fake_backup),
    ):
        assert backup_router.run_backup_now().started
        assert len(threads) == 1
        threads[0].join(45)
        assert not threads[0].is_alive()
        statuses = [json.loads(path.read_text())["status"] for path in directory.glob("*.json")]
        assert statuses == ["done"], "manual fixture did not finish normally"
        (directory / "manual-finished").touch()
        print(json.dumps({"manual_started": True, "manual_finished": True}))


def scheduled(directory):
    from app.worker import main as worker_main

    executed_kinds = []

    def fake_backup(kind, *, apply_retention, preserve_to):
        assert apply_retention and preserve_to is None
        executed_kinds.append(kind)
        return SimpleNamespace(status="success", error=None)

    session = session_factory()
    session.return_value.__enter__.return_value.scalars.return_value = []
    waiting = False
    try:
        with (
            patch("app.db.session.SessionLocal", session),
            patch.object(worker_main, "SessionLocal", session),
            patch.object(BackupService, "get_config", return_value={
                "enabled": True, "frequency": "daily", "time": "03:00",
            }),
            patch.object(BackupService, "maybe_alert_stale"),
            patch.object(BackupService, "_reap_interrupted_runs"),
            patch.object(BackupService, "_run_backup_locked", side_effect=fake_backup),
        ):
            assert worker_main._backup_future is None
            try:
                worker_main._run_backup_scheduler()
                statuses = [json.loads(path.read_text())["status"] for path in directory.glob("*.json")]
                waiting = worker_main._backup_future is None and not executed_kinds and statuses == ["running"]
                assert waiting, "scheduled backup started during the manual backup"
            finally:
                (directory / "release-manual").touch()
            wait_for(directory / "manual-finished")
            worker_main._run_backup_scheduler()
            future = worker_main._backup_future
            assert future is not None, "scheduled backup was not admitted after release"
            assert future.result(timeout=10).status == "success"
            assert executed_kinds == ["scheduled"]
            statuses = sorted(json.loads(path.read_text())["status"] for path in directory.glob("*.json"))
            assert statuses == ["done", "done"]
    finally:
        if worker_main._backup_executor:
            worker_main._backup_executor.shutdown(wait=True)
    print(json.dumps({"scheduled_waited": waiting, "single_running_activity": True,
                      "scheduled_started_after_release": True}))


def main(token, phase):
    assert re.fullmatch(r"[a-f0-9]{12}", token)
    directory = system_state_dir() / ("backup-admission-test-" + token)
    if phase == "manual":
        assert not directory.is_symlink()
        directory.mkdir(mode=0o700)
    else:
        assert phase == "scheduled"
        wait_for(directory / "manual-started")
    assert directory.is_dir() and not directory.is_symlink()
    with patch.dict(os.environ, {"BACKUP_STATE_PATH": str(directory)}), patch.object(
        background_activity, "_root", return_value=directory,
    ):
        if phase == "manual":
            manual(directory)
        else:
            scheduled(directory)
