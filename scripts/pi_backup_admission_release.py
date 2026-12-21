"""Fixed rollout of the Backup admission fix. Reuses the pinned rollout machinery."""
from __future__ import annotations

import json
import secrets
import subprocess

import pi_dossier_release as release


BASE = "55ae5967cc077c063d16d96e3ab129220ecdea8e"
TARGET = "c40d0dea7ebb6767b3efb4e881276f06ca24e92e"
SCHEMA = "133_drop_smart_folders"
DIGEST = "637a4b77121671f5da6edd0097821deb32e6d29c705bcea1467675011e88ec93"
CONTROL = release.ROOT / ".runtime/backup-admission-c40d0de"

# This release changes application code shared by Backend and Worker only.
SERVICES = ("backend", "worker")
UNTOUCHED = ("db", "ai", "caddy", "frontend")

BACKUP = """
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from app.db.session import SessionLocal
from app.services.backup import BackupService
from app.services.backup_crypto import backup_encryption_key, sha256_file
from app.services.maintenance import is_maintenance_active, system_state_dir

root = system_state_dir() / "backup-admission-safety-c40d0de"
assert not root.is_symlink()

def verify_artifacts(directory, service, *, expected_bytes=None):
    paths = [directory / name for name in ("database.dump.enc", "storage.tar.gz.enc", "manifest.json")]
    assert all(path.is_file() and not path.is_symlink() for path in paths)
    total_bytes = sum(path.stat().st_size for path in paths)
    assert expected_bytes is None or total_bytes == expected_bytes
    manifest = json.loads(paths[-1].read_text())
    assert manifest["encrypted"] is True and manifest["database"]["alembic_revision"] == SCHEMA
    created = datetime.fromisoformat(manifest["created_at"])
    assert timedelta(0) <= datetime.now(timezone.utc) - created <= timedelta(hours=1)
    key = backup_encryption_key()
    assert key is not None
    service._verify_manifest_signature(manifest, key)
    entries = manifest["artifacts"]
    assert len(entries) == 2 and {entry["filename"] for entry in entries} == {path.name for path in paths[:2]}
    for entry in entries:
        path = directory / entry["filename"]
        assert path.stat().st_size == entry["size_bytes"] and sha256_file(path) == entry["sha256"]
    return total_bytes

with SessionLocal() as db:
    service = BackupService(db)
    with service._exclusive_operation():
        assert not is_maintenance_active()
        total_bytes = None
        if REUSABLE_BYTES:
            for candidate in sorted(root.glob("20*T*-*"), reverse=True)[:3]:
                if candidate.is_symlink():
                    continue
                try:
                    total_bytes = verify_artifacts(candidate, service, expected_bytes=REUSABLE_BYTES)
                    break
                except (AssertionError, KeyError, OSError, TypeError, ValueError, RuntimeError):
                    continue
        reused = total_bytes is not None
        if not reused:
            directory = root / ATTEMPT
            directory.mkdir(mode=0o700, parents=True)
            service._require_free_space(directory, service._storage_size_bytes() * 2 + 1024**3, "Rollout-Sicherung")
            service._build_artifacts(directory, datetime.now().strftime("%Y-%m-%d_%H%M%S"))
            total_bytes = verify_artifacts(directory, service)
print(json.dumps({"verified_encrypted": True, "bytes": total_bytes,
                  "local_recovery_copy": True, "reused_recent_copy": reused}))
"""

NETWORK = """
import os
import urllib.error, urllib.request
from app.services.maintenance import is_maintenance_active
assert os.environ.get("APP_REVISION") == TARGET
assert is_maintenance_active() is EXPECT_MAINTENANCE
assert urllib.request.urlopen("http://127.0.0.1:8040/health/ready", timeout=10).status == 200
try:
    urllib.request.urlopen("http://127.0.0.1:8040/api/backup", timeout=10)
except urllib.error.HTTPError as error:
    assert error.code == (503 if EXPECT_MAINTENANCE else 401)
else:
    raise RuntimeError("anonymous backup access accepted")
"""


def check_idle(before):
    # A backup can hold its lock before it creates a database run or after it
    # finishes the row. The same lock is also held by the cutover guard.
    probe = release.IDLE + """
from app.services.backup import BackupService
with BackupService(None)._exclusive_operation():
    pass
"""
    release.execute(before["backend"]["id"], release.code(probe), timeout=55)


def verify_services(installed, *, maintenance, smoke):
    backend = installed["backend"]["id"]
    worker = installed["worker"]["id"]
    if maintenance:
        release.update("verifying_backend_http")
    release.execute(backend, release.code(release.BASE_CHECK + NETWORK, TARGET=TARGET,
                                          EXPECT_MAINTENANCE=maintenance), timeout=55)
    if maintenance:
        release.update("verifying_worker_revision")
    assert release.command("docker", "exec", worker, "printenv", "APP_REVISION", timeout=15) == TARGET
    if not smoke:
        return None
    if maintenance:
        release.update("verifying_backup_competition")

    token = secrets.token_hex(6)
    source = (CONTROL / "pi_backup_admission_probe.py").read_text()
    manual_args = ["docker", "exec", backend, "python", "-c", source + f"\nmain({token!r}, 'manual')\n"]
    cleanup = ("from app.services.maintenance import system_state_dir; import shutil; "
               f"shutil.rmtree(system_state_dir() / {'backup-admission-test-' + token!r}, ignore_errors=True)")
    with subprocess.Popen(manual_args, cwd=release.ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as manual:
        try:
            result = json.loads(release.execute(worker, source + f"\nmain({token!r}, 'scheduled')\n", timeout=60))
            output, _ = manual.communicate(timeout=10)
            assert manual.returncode == 0
            assert json.loads(output) == {"manual_started": True, "manual_finished": True}
            assert result == {"scheduled_waited": True, "single_running_activity": True,
                              "scheduled_started_after_release": True}
        finally:
            if manual.poll() is None:
                # The in-container fixture has its own bounded timeout. Give it
                # a release signal before deleting its private test directory.
                signal = ("from app.services.maintenance import system_state_dir; "
                          f"p=system_state_dir()/{'backup-admission-test-' + token!r}; "
                          "(p/'release-manual').touch() if p.is_dir() else None")
                release.execute(backend, signal, timeout=10)
                manual.communicate(timeout=45)
            release.execute(backend, cleanup, timeout=15)
    return result


def configure():
    # The helper's child launcher must restart this fixed wrapper so the
    # release constants and verification are applied in the background process.
    release.__file__ = __file__
    release.CONTROL = CONTROL
    release.STATE = CONTROL / "state.json"
    release.SOURCE = CONTROL / "source"
    release.BUNDLE = CONTROL / "release.bundle"
    release.CANDIDATE = CONTROL / "candidate.json"
    release.PREVIOUS = CONTROL / "previous.json"
    release.LIVE = CONTROL / "live.json"
    release.BASE, release.TARGET, release.SCHEMA, release.BUNDLE_SHA = BASE, TARGET, SCHEMA, DIGEST
    release.REF = "refs/heads/release/backup-admission"
    release.SERVICES, release.UNTOUCHED, release.ALL = SERVICES, UNTOUCHED, SERVICES + UNTOUCHED
    previous_backup = release.state().get("backup", {})
    reusable = previous_backup.get("bytes", 0) if previous_backup.get("verified_encrypted") else 0
    release.BACKUP = f"REUSABLE_BYTES = {int(reusable)}\n" + BACKUP
    release.BACKUP_NAME = "papermind-backup-admission-c40d0de-safety"
    release.GUARD_NAME = "papermind-backup-admission-c40d0de-guard"
    release.GUARD = (
        "from app.services.backup import BackupService\n" +
        release.h.GUARD.replace("rollout-guard", "backup-admission-c40d0de-guard").replace(
            'with maintenance_mode("application_rollout"):',
            'with BackupService(None)._exclusive_operation(), maintenance_mode("application_rollout"):',
        )
    )
    release.READY = release.h.READY.replace("rollout-guard", "backup-admission-c40d0de-guard")
    release.RELEASE = release.h.RELEASE.replace("rollout-guard", "backup-admission-c40d0de-guard")
    release.candidate_tag = lambda name: f"papermind-backup-admission-{name}:{TARGET[:12]}"
    release.idle = check_idle
    release.verify_services = verify_services


if __name__ == "__main__":
    configure()
    release.main()
