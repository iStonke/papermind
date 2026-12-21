"""Frontend-only release for removing the document cover view."""
from __future__ import annotations

import json
import re

import pi_dossier_release as release


BASE = "0285f8c2268bac7b7a7e3694ae7170eb853d0556"
TARGET = "753cd28c96758affe5d1d40ecd2a13feabf068f7"
BUNDLE_SHA = "3203af62cd3c4214076e4bcf31e1c455a6d935085348968bacd3f0740017bf9d"
SCHEMA = "134_case_file_hidden_facts"
NAME = "cover-view-753cd28"
CONTROL = release.ROOT / ".runtime" / NAME

BACKUP = """
import json
from datetime import datetime
from app.db.session import SessionLocal
from app.services.backup import BackupService
from app.services.backup_crypto import backup_encryption_key, sha256_file
from app.services.maintenance import is_maintenance_active, system_state_dir

root = system_state_dir() / 'cover-view-753cd28-backups'
assert not root.is_symlink()
directory = root / ATTEMPT
with SessionLocal() as db:
    service = BackupService(db)
    with service._exclusive_operation():
        assert not is_maintenance_active()
        directory.mkdir(mode=0o700, parents=True)
        service._require_free_space(directory, service._storage_size_bytes() * 2 + 1024**3, 'Rollout-Sicherung')
        service._build_artifacts(directory, datetime.now().strftime('%Y-%m-%d_%H%M%S'))
        manifest_path = directory / 'manifest.json'
        assert manifest_path.is_file() and not manifest_path.is_symlink()
        manifest = json.loads(manifest_path.read_text())
        key = backup_encryption_key()
        assert key is not None and manifest['encrypted'] is True
        assert manifest['database']['alembic_revision'] == SCHEMA
        service._verify_manifest_signature(manifest, key)
        entries = manifest['artifacts']
        assert len(entries) == 2
        assert {entry['filename'] for entry in entries} == {'database.dump.enc', 'storage.tar.gz.enc'}
        total = manifest_path.stat().st_size
        for entry in entries:
            path = directory / entry['filename']
            assert path.is_file() and not path.is_symlink()
            assert path.stat().st_size == entry['size_bytes'] and sha256_file(path) == entry['sha256']
            total += entry['size_bytes']
print(json.dumps({'verified_encrypted': True, 'bytes': total}))
"""

NETWORK_CHECK = release.BASE_CHECK + """
import hashlib, json
from urllib.error import HTTPError
from urllib.request import urlopen

def get(url, limit):
    with urlopen(url, timeout=12) as response:
        data = response.read(limit + 1)
        assert len(data) <= limit
        return data

def sha256(data):
    return hashlib.sha256(data).hexdigest()

assert is_maintenance_active() is EXPECT_MAINTENANCE
get('http://127.0.0.1:8040/health/ready', 65536)
get('http://frontend/healthz', 65536)
index = get('http://frontend/', 65536)
assert sha256(index) == FILES['index']['sha256'], 'served HTML differs from the release image'
assert ('/' + FILES['entry']['file']).encode() in index
entry = get('http://frontend/' + FILES['entry']['file'], 2 * 1024**2)
assert sha256(entry) == FILES['entry']['sha256']
assert FILES['workspace']['file'].encode() in entry, 'document workspace is not on the active import path'
workspace = get('http://frontend/' + FILES['workspace']['file'], 2 * 1024**2)
assert sha256(workspace) == FILES['workspace']['sha256']
assert all(marker.encode() in workspace for marker in ('pm.documentViewMode', 'document-list', 'Zeitleiste'))
assert all(marker not in workspace for marker in (b'Cover-Ansicht', b'document-flow', b'DocumentFlowWorkspace'))
try:
    get('http://frontend/api/documents?limit=1', 65536)
except HTTPError as error:
    assert error.code == (503 if EXPECT_MAINTENANCE else 401)
else:
    raise AssertionError('anonymous document request succeeded')
print(json.dumps({'served_index_sha256': sha256(index), 'served_entry_sha256': sha256(entry),
                  'served_workspace_sha256': sha256(workspace), 'cover_view_absent': True}))
"""

def check_idle(before):
    release.execute(before["backend"]["id"], release.code(release.IDLE + """
from app.services.backup import BackupService
with BackupService(None)._exclusive_operation():
    pass
"""))


def verify_services(installed, *, maintenance, smoke):
    frontend = installed["frontend"]["id"]
    manifest = json.loads(release.command("docker", "exec", frontend, "cat",
                                         "/opt/papermind-dist/.vite/manifest.json", timeout=20))
    files = {
        "index": {"file": "index.html"},
        "entry": manifest["index.html"],
        "workspace": manifest["src/views/DocumentsWorkspace.vue"],
    }
    names = [entry["file"] for entry in files.values()]
    assert re.fullmatch(r"assets/index-[a-zA-Z0-9_-]+\.js", names[1])
    assert re.fullmatch(r"assets/DocumentsWorkspace-[a-zA-Z0-9_-]+\.js", names[2])
    paths = ["/opt/papermind-dist/" + name for name in names]
    sums = release.command("docker", "exec", frontend, "sha256sum", *paths, timeout=20).splitlines()
    assert len(sums) == len(files)
    for (key, entry), path, row in zip(files.items(), paths, sums):
        digest, hashed_path = row.split()
        assert path == hashed_path and re.fullmatch(r"[a-f0-9]{64}", digest)
        files[key] = {"file": entry["file"], "sha256": digest}
    result = release.execute(installed["backend"]["id"], release.code(NETWORK_CHECK, FILES=files,
                             EXPECT_MAINTENANCE=maintenance), timeout=80)
    return json.loads(result)


def configure():
    release.__file__ = __file__
    release.CONTROL = CONTROL
    release.STATE = CONTROL / "state.json"
    release.SOURCE = CONTROL / "source"
    release.BUNDLE = CONTROL / "release.bundle"
    release.CANDIDATE = CONTROL / "candidate.json"
    release.PREVIOUS = CONTROL / "previous.json"
    release.LIVE = CONTROL / "live.json"
    release.BASE, release.TARGET, release.SCHEMA, release.BUNDLE_SHA = BASE, TARGET, SCHEMA, BUNDLE_SHA
    release.REF = "refs/heads/release/remove-cover-view"
    release.SERVICES = ("frontend",)
    release.UNTOUCHED = ("backend", "worker", "db", "ai", "caddy")
    release.ALL = release.SERVICES + release.UNTOUCHED
    release.BACKUP = BACKUP
    release.BACKUP_NAME = f"papermind-{NAME}-backup"
    release.GUARD_NAME = f"papermind-{NAME}-guard"
    release.GUARD = (
        "from app.services.backup import BackupService\n" +
        release.h.GUARD.replace("rollout-guard", NAME + "-guard").replace(
            'with maintenance_mode("application_rollout"):',
            'with BackupService(None)._exclusive_operation(), maintenance_mode("application_rollout"):',
        )
    )
    release.READY = release.h.READY.replace("rollout-guard", NAME + "-guard")
    release.RELEASE = release.h.RELEASE.replace("rollout-guard", NAME + "-guard")
    release.candidate_tag = lambda service: f"papermind-cover-view-{service}:{TARGET[:12]}"
    release.idle = check_idle
    release.verify_services = verify_services


if __name__ == "__main__":
    configure()
    release.main()
