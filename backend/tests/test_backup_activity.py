import json
import threading
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.models.backup_run import BackupRun
from app.routers import backup as backup_router
from app.services import background_activity
from app.services.backup import BackupService, run_backup_in_background
from app.worker import main as worker_main


@pytest.mark.parametrize("kind", ["manual", "scheduled"])
@pytest.mark.parametrize("queued", [False, True])
@pytest.mark.parametrize(
    ("status", "error", "activity_status"),
    [
        ("success", None, "done"),
        ("skipped", None, "done"),
        ("failed", "NAS nicht erreichbar", "failed"),
    ],
)
def test_backup_activity_keeps_result_after_session_closes(
    tmp_path, monkeypatch, kind, queued, status, error, activity_status,
):
    monkeypatch.setenv("BACKUP_STATE_PATH", str(tmp_path))
    engine = create_engine("sqlite://")
    BackupRun.__table__.create(engine)
    db = Session(engine)
    run = BackupRun(
        id=uuid.uuid4(),
        started_at=datetime.now(timezone.utc),
        status=status,
        kind=kind,
        error=error,
    )

    def finish_backup(service, kind, *, apply_retention, preserve_to):
        assert service.db is db
        assert kind == run.kind
        assert apply_retention and preserve_to is None
        db.add(run)
        db.commit()
        db.refresh(run)
        # Releasing the backup operation lock commits once more, expiring the
        # result even though run_backup refreshed it before returning.
        db.commit()
        assert inspect(run).expired
        return run

    try:
        with (
            patch("app.db.session.SessionLocal", return_value=db),
            patch.object(BackupService, "_run_backup_locked", autospec=True, side_effect=finish_backup),
            patch.object(background_activity, "_root", return_value=tmp_path),
        ):
            item = None
            if queued:
                item = {
                    "id": str(uuid.uuid4()), "kind": "backup", "title": "NAS-Backup",
                    "owner_id": "None", "status": "running", "args": [], "kwargs": {"kind": kind},
                }
                background_activity._write(item)
            result = run_backup_in_background(BackupService.acquire_operation(), kind=kind, item=item)

            assert inspect(run).detached
            assert result.status == status
            assert result.error == error
            activity = json.loads(next(tmp_path.glob("*.json")).read_text())
            assert activity["status"] == activity_status
            assert activity["error_message"] == error
    finally:
        db.close()
        engine.dispose()


def test_running_manual_backup_blocks_scheduled_manual_and_restarted_starts(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUP_STATE_PATH", str(tmp_path))
    running = threading.Event()
    release = threading.Event()
    threads = []
    queued = {
        "id": str(uuid.uuid4()), "kind": "backup", "title": "NAS-Backup", "owner_id": "None",
        "status": "queued", "args": [], "kwargs": {"kind": "manual"},
    }

    def start_thread(*args, **kwargs):
        thread = threading.Thread(*args, **kwargs)
        threads.append(thread)
        return thread

    def do_backup(kind, *, apply_retention, preserve_to):
        assert kind == "manual"
        assert apply_retention and preserve_to is None
        running.set()
        assert release.wait(5)
        return SimpleNamespace(status="success", error=None)

    executor = Mock()
    loop = SimpleNamespace(controlled_futures={})
    session_factory = MagicMock()
    with (
        patch.object(background_activity, "_root", return_value=tmp_path),
        patch.object(backup_router, "threading", SimpleNamespace(Thread=start_thread)),
        patch.object(backup_router, "read_restore_status", return_value=None),
        patch("app.db.session.SessionLocal", session_factory),
        patch.object(BackupService, "_run_backup_locked", side_effect=do_backup),
        patch.object(worker_main, "SessionLocal", session_factory),
        patch.object(BackupService, "get_config", return_value={"enabled": True}),
        patch.object(BackupService, "maybe_alert_stale"),
        patch.object(worker_main, "_submit_scheduled_backup") as scheduled,
        patch.object(worker_main, "_backup_executor", executor),
    ):
        try:
            assert backup_router.run_backup_now().started
            assert running.wait(2)
            background_activity._write(queued)

            assert not backup_router.run_backup_now().started
            worker_main._run_backup_scheduler()
            scheduled.assert_not_called()
            worker_main._submit_restarted_backup(loop)
            executor.submit.assert_not_called()

            items = background_activity.activity(None, admin=True)
            assert sorted(item["status"] for item in items) == ["queued", "running"]
        finally:
            release.set()
            for thread in threads:
                thread.join(5)
        assert len(threads) == 1 and not threads[0].is_alive()
        with BackupService.acquire_operation():
            assert [item["status"] for item in background_activity.activity(None, admin=True)] == ["queued"]
