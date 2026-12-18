"""Run only the user-approved dossier discovery release b7e503c on the Pi."""
from __future__ import annotations

import base64
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timezone

import pi_rollout as h


ROOT = Path("/home/jan/papermind")
CONTROL = ROOT / ".runtime/dossier-release-b7e503c"
STATE = CONTROL / "state.json"
SOURCE = CONTROL / "source"
BUNDLE = CONTROL / "release.bundle"
BASE = "7e04d50e87017f4811d3f512ab710799e0e4bd8d"
TARGET = "b7e503c73fed8db28e91def1bfcadd35c2d8b0ae"
BUNDLE_SHA = "3067513d90ec76ee2b023bca599a13c7eee688f3c80bd63c70b67976ddb2e3db"
SCHEMA = "128_case_file_summaries"
SERVICES = ("backend", "frontend", "worker")
UNTOUCHED = ("db", "ai", "caddy")
ALL = SERVICES + UNTOUCHED
REF = "refs/heads/release/dossier-discovery"
CANDIDATE = CONTROL / "candidate.json"
PREVIOUS = CONTROL / "previous.json"
LIVE = CONTROL / "live.json"
GUARD_NAME = "papermind-dossier-b7e503c-guard"
BACKUP_NAME = "papermind-dossier-b7e503c-backup"
GUARD = h.GUARD.replace("rollout-guard", "dossier-b7e503c-guard")
READY = h.READY.replace("rollout-guard", "dossier-b7e503c-guard")
RELEASE = h.RELEASE.replace("rollout-guard", "dossier-b7e503c-guard")

BASE_CHECK = """
import os
from sqlalchemy import text, select
from app.core.config import get_settings
from app.core.production import validate_production_security
from app.db.session import AppSessionLocal, SessionLocal
from app.models.scanner import ScannerDevice
from app.services.backup_crypto import backup_encryption_key
from app.services.maintenance import is_maintenance_active
from app.services.scanners import is_scanning_active
validate_production_security(get_settings(), AppSessionLocal)
assert backup_encryption_key() is not None, 'backup encryption key unavailable'
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 assert db.scalars(text("SELECT version_num FROM alembic_version")).all() == [SCHEMA], 'unexpected database revision'
"""

IDLE = BASE_CHECK + """
 assert db.scalar(text("SELECT EXISTS (SELECT 1 FROM jobs WHERE status IN ('queued','running'))")) is False, 'active jobs'
 assert db.scalar(text("SELECT EXISTS (SELECT 1 FROM backup_runs WHERE status='running')")) is False, 'active backup'
 assert db.scalar(text("SELECT EXISTS (SELECT 1 FROM scanner_scan_jobs WHERE state IN ('queued','scanning','processing'))")) is False, 'active scanner jobs'
 assert not any(is_scanning_active(scanner) for scanner in db.scalars(select(ScannerDevice))), 'active scanner'
assert not is_maintenance_active(), 'active maintenance'
print('idle database and backup encryption confirmed')
"""

BACKUP = h.BACKUP[:h.BACKUP.index("with SessionLocal() as db:")] + """
from app.services.maintenance import system_state_dir
assert not is_maintenance_active()
directory = system_state_dir() / "dossier-release-b7e503c-backups" / ATTEMPT
assert not directory.exists() and not directory.parent.is_symlink()
directory.mkdir(parents=True, mode=0o700)
with SessionLocal() as db:
    run = BackupService(db).run_backup(kind="manual", apply_retention=False, preserve_to=directory)
    verify_preserved_backup(directory, run, backup_encryption_key(), SCHEMA, datetime.now(timezone.utc))
    print(json.dumps({"backup_id": str(run.id), "bytes": run.size_bytes, "verified_encrypted": True}))
"""
BACKUP = "from app.services.maintenance import is_maintenance_active\n" + BACKUP

NETWORK_CHECK = BASE_CHECK + """
import urllib.error, urllib.request
from urllib.parse import quote
assert os.environ.get("APP_REVISION") == TARGET, "wrong application revision"
assert is_maintenance_active() is EXPECT_MAINTENANCE, "unexpected maintenance state"
assert urllib.request.urlopen("http://127.0.0.1:8040/health/ready", timeout=10).status == 200
assert urllib.request.urlopen("http://frontend/healthz", timeout=10).status == 200
index = urllib.request.urlopen("http://frontend/dossiers", timeout=10).read(262144)
assert b"/assets/" in index, "dossiers route did not return the application"
asset_url = "http://frontend/assets/" + quote(ASSET, safe="")
asset = urllib.request.urlopen(asset_url, timeout=10).read(2 * 1024 * 1024)
assert b"Dossiers vorschlagen" in asset, "served asset does not contain dossier suggestions"
for url in ("http://127.0.0.1:8040/api/case-files/suggestions", "http://frontend/api/case-files/suggestions"):
 try: urllib.request.urlopen(url, timeout=10)
 except urllib.error.HTTPError as error:
  assert error.code == (503 if EXPECT_MAINTENANCE else 401), f"unexpected HTTP status {error.code}"
 else: raise RuntimeError("anonymous suggestions accepted")
print('health, frontend dossiers route and production asset, anonymous denial confirmed')
"""


def command(*args, **kwargs):
    return h.command(list(args), log=False, **kwargs).strip()


def git(*args):
    return command("git", *args, timeout=60)


def compose(*args, override=None, **kwargs):
    prefix = ("docker", "compose", "-p", "papermind", "--project-directory", str(ROOT),
              "--env-file", str(ROOT / ".env.prod"), "-f", str(ROOT / "docker-compose.prod.yml"))
    if override is not None:
        prefix += ("-f", str(override))
    return command(*prefix, *args, **kwargs)


def state():
    return json.loads(STATE.read_text()) if STATE.exists() else {"status": "not_started"}


def update(phase, **fields):
    value = state()
    value.update(phase=phase, updated_at=datetime.now(timezone.utc).isoformat(), **fields)
    h.atomic_json(STATE, value)


def production(expected):
    assert git("rev-parse", "HEAD") == expected, "source revision changed"
    assert not git("status", "--porcelain", "--untracked-files=no"), "tracked source changed"
    assert os.getuid() == 1000 and os.getgid() == 1000, "production user differs"
    result = {}
    for service in ALL:
        container = compose("ps", "-q", service, timeout=15)
        assert re.fullmatch(r"[a-f0-9]{64}", container), "service missing: " + service
        image, running, health = command(
            "docker", "inspect", "--format",
            '{{.Image}} {{.State.Running}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}',
            container, timeout=15,
        ).split()
        assert running == "true" and health in {"healthy", "none"}, "unhealthy: " + service
        assert re.fullmatch(r"sha256:[a-f0-9]{64}", image)
        result[service] = {"id": container, "image": image}
    return result


def code(text, **constants):
    return "\n".join(f"{key} = {value!r}" for key, value in {"SCHEMA": SCHEMA, **constants}.items()) + "\n" + text


def execute(container, script, *, timeout=60):
    return command("docker", "exec", container, "python", "-c", script, timeout=timeout)


def idle(before):
    execute(before["backend"]["id"], code(IDLE), timeout=60)


def current_image(name):
    return command("docker", "image", "inspect", "--format", "{{.Id}}", name, timeout=20)


def candidate_tag(service):
    return f"papermind-dossier-{service}:{TARGET[:12]}"


def live_tag(service):
    return f"papermind-{service}:latest"


def base_files(path):
    archive = subprocess.check_output(["git", "archive", BASE, "--", path], cwd=ROOT, timeout=30)
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        return {member.name: hashlib.sha256(files.extractfile(member).read()).hexdigest()
                for member in files if member.isfile()}


def dependency_image(service, existing):
    """Build against the unchanged dependency layer of the verified live base."""
    identifier = existing["image"]
    tag = f"papermind-dossier-base-{service}:{identifier[7:23]}"
    if service == "frontend":
        paths = {
            "frontend/nginx.conf": "/etc/nginx/conf.d/default.conf",
            "frontend/nginx-main.conf": "/etc/nginx/nginx.conf",
            "frontend/docker-entrypoint.d/40-install-frontend-assets.sh":
                "/docker-entrypoint.d/40-install-frontend-assets.sh",
        }
        expected = {target: base_files(source)[source] for source, target in paths.items()}
        checksums = command("docker", "exec", existing["id"], "sha256sum", *expected, timeout=30)
        actual = {name: checksum for checksum, name in (line.split(maxsplit=1) for line in checksums.splitlines())}
        assert actual == expected, "previous nginx runtime files differ from the pinned base"
        dockerfile = (SOURCE / "frontend/Dockerfile.prod").read_text()
        builder, separator, _ = dockerfile.partition("\nFROM nginx:")
        assert separator and "RUN npm run build" in builder, "unexpected frontend builder"
        source = (builder + f"\nFROM {tag}\nRUN rm -rf /opt/papermind-dist\n"
                  "COPY --from=build /app/dist /opt/papermind-dist\n")
    else:
        requirements = f"{service}/requirements.txt"
        installed = "/app/requirements.txt" if service == "backend" else "/tmp/requirements.txt"
        expected = base_files(requirements)[requirements]
        existing_hash = execute(existing["id"], "import hashlib; from pathlib import Path; "
                                f"print(hashlib.sha256(Path({installed!r}).read_bytes()).hexdigest())")
        assert existing_hash == expected, "dependency lock differs in the previous " + service
        assert hashlib.sha256((SOURCE / requirements).read_bytes()).hexdigest() == expected
        source = (f"FROM {tag}\nRUN rm -rf /app/app\n"
                  f"COPY {'app' if service == 'backend' else 'backend/app'} /app/app\n")
    command("docker", "tag", identifier, tag, timeout=20)
    path = CONTROL / f"candidate-{service}.Dockerfile"
    path.write_text(source)
    path.chmod(0o600)
    return path


def write_overrides(before):
    previous, candidate, live = {}, {}, {}
    for service in SERVICES:
        previous[service] = {"image": before[service]["image"]}
        candidate[service] = {"image": candidate_tag(service), "build": {
            "context": str(SOURCE if service == "worker" else SOURCE / service),
            "dockerfile": str(dependency_image(service, before[service])),
        }}
        live[service] = {"image": live_tag(service)}
        if service != "frontend":
            revision = command("docker", "exec", before[service]["id"], "printenv", "APP_REVISION",
                               timeout=15, check=False)
            assert re.fullmatch(r"[a-zA-Z0-9._-]{0,80}", revision), "unexpected previous application revision"
            previous[service]["environment"] = {"APP_REVISION": revision or "unknown"}
            live[service]["environment"] = {"APP_REVISION": TARGET}
    for path, data in ((PREVIOUS, previous), (CANDIDATE, candidate), (LIVE, live)):
        h.atomic_json(path, {"services": data})


def receive():
    payload = json.loads(sys.stdin.read(65537))
    assert set(payload) == {"bundle", "sha256"} and payload["sha256"] == BUNDLE_SHA
    bundle = base64.b64decode(payload["bundle"], validate=True)
    assert len(bundle) <= 32768 and hashlib.sha256(bundle).hexdigest() == BUNDLE_SHA
    if BUNDLE.exists():
        assert not BUNDLE.is_symlink() and BUNDLE.read_bytes() == bundle
    else:
        with BUNDLE.open("xb") as file:
            os.fchmod(file.fileno(), 0o600)
            file.write(bundle)


def prepare():
    before = production(BASE)
    idle(before)
    assert shutil.disk_usage(ROOT).free >= 8 * 1024**3, "insufficient disk space"
    assert hashlib.sha256(BUNDLE.read_bytes()).hexdigest() == BUNDLE_SHA
    assert git("bundle", "list-heads", str(BUNDLE)) == f"{TARGET} {REF}"
    git("bundle", "verify", str(BUNDLE))
    if not SOURCE.exists():
        git("clone", "--shared", "--no-checkout", "--no-tags", str(ROOT), str(SOURCE))
    assert not SOURCE.is_symlink()
    git("-C", str(SOURCE), "fetch", "--no-tags", str(BUNDLE), REF)
    assert git("-C", str(SOURCE), "rev-parse", "FETCH_HEAD") == TARGET
    assert git("-C", str(SOURCE), "rev-parse", TARGET + "^") == BASE
    git("-C", str(SOURCE), "switch", "--detach", TARGET)
    assert not git("-C", str(SOURCE), "status", "--porcelain"), "staging source was altered"
    update("checking_dependency_images")
    write_overrides(before)
    images = {}
    for service in SERVICES:
        update("building_" + service)
        compose("build", service, override=CANDIDATE, timeout=2400)
        images[service] = current_image(candidate_tag(service))
        assert re.fullmatch(r"sha256:[a-f0-9]{64}", images[service])
    compose("run", "--rm", "--no-deps", "backend", "python", "-c", code(BASE_CHECK),
            override=CANDIDATE, timeout=120)
    assert production(BASE) == before, "production changed during staging"
    update("prepared", status="prepared", before=before, images=images)


def release_guard():
    if not command("docker", "ps", "-a", "--filter", f"name=^/{GUARD_NAME}$", "--format", "{{.Names}}", timeout=15):
        return
    running = command("docker", "inspect", "--format", "{{.State.Running}}", GUARD_NAME, timeout=15)
    if running == "true":
        execute(GUARD_NAME, RELEASE, timeout=15)
        code_value = command("docker", "wait", GUARD_NAME, timeout=30)
        assert code_value == "0", "maintenance helper did not release cleanly"
    command("docker", "rm", GUARD_NAME, timeout=20)


def acquire_guard():
    compose("run", "-d", "--no-deps", "--name", GUARD_NAME, "backend", "python", "-c", GUARD,
            override=PREVIOUS, timeout=50)
    deadline = time.monotonic() + 960
    while time.monotonic() < deadline:
        try:
            execute(GUARD_NAME, READY, timeout=10)
            return
        except RuntimeError:
            if command("docker", "inspect", "--format", "{{.State.Running}}", GUARD_NAME, timeout=10) != "true":
                break
            time.sleep(2)
    raise RuntimeError("write barrier did not become ready")


def verify_services(installed, *, maintenance, smoke):
    asset = command("docker", "exec", installed["frontend"]["id"], "sh", "-c",
                    "grep -l 'Dossiers vorschlagen' /opt/papermind-dist/assets/CaseFilesWorkspace*.js",
                    timeout=20).removeprefix("/opt/papermind-dist/assets/")
    assert re.fullmatch(r"CaseFilesWorkspace[-~.a-zA-Z0-9_]+\.js", asset), "unexpected dossier frontend asset"
    backend = installed["backend"]["id"]
    execute(backend, code(NETWORK_CHECK, TARGET=TARGET, EXPECT_MAINTENANCE=maintenance, ASSET=asset))
    if smoke:
        script = (CONTROL / "pi_dossier_release_probe.py").read_text()
        result = json.loads(execute(backend, script, timeout=120).splitlines()[-1])
        assert len(result) == 6 and all(value is True for value in result.values()), "dossier smoke incomplete"
        return result
    return None


def up(override):
    compose("up", "-d", "--wait", "--wait-timeout", "180", "--no-build", "--no-deps",
            "--pull", "never", *SERVICES, override=override, timeout=240)


def apply():
    prepared = state()
    before = prepared["before"]
    images = prepared["images"]
    guard = switched = False
    try:
        assert production(BASE) == before, "production changed since staging"
        assert all(current_image(candidate_tag(name)) == images[name] for name in SERVICES)
        idle(before)
        update("backup")
        attempt = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + f"-{os.getpid()}"
        backup = compose("run", "--rm", "--no-deps", "--name", BACKUP_NAME,
                         "backend", "python", "-c", code(BACKUP, ATTEMPT=attempt),
                         override=PREVIOUS, timeout=3600)
        verified = json.loads(backup.splitlines()[-1])
        assert verified["verified_encrypted"] and verified["bytes"] > 0
        update("draining_writes", backup=verified)
        idle(before)
        guard = True
        acquire_guard()
        assert production(BASE) == before, "production changed before switch"
        assert all(current_image(candidate_tag(name)) == images[name] for name in SERVICES)
        assert hashlib.sha256(BUNDLE.read_bytes()).hexdigest() == BUNDLE_SHA
        git("fetch", "--no-tags", str(BUNDLE), REF)
        assert git("rev-parse", "FETCH_HEAD") == TARGET
        assert git("rev-parse", TARGET + "^") == BASE
        update("switching")
        switched = True
        git("merge", "--ff-only", TARGET)
        for name in SERVICES:
            command("docker", "tag", images[name], live_tag(name), timeout=20)
        up(LIVE)
        installed = production(TARGET)
        assert all(installed[name]["image"] == images[name] for name in SERVICES), "unexpected candidate image"
        assert all(installed[name] == before[name] for name in UNTOUCHED), "unrelated service switched"
        update("verifying")
        smoke = verify_services(installed, maintenance=True, smoke=True)
        release_guard()
        guard = False
        verify_services(production(TARGET), maintenance=False, smoke=False)
        h.atomic_json(CONTROL / "installed.json", {"head": TARGET, "schema": SCHEMA, "bundle_sha256": BUNDLE_SHA,
                                                  "backup": verified, "smoke": smoke})
        update("complete", status="success", head=TARGET, schema=SCHEMA, smoke=smoke)
    except Exception as error:
        failed_phase = state().get("phase")
        rollback_ok = not switched
        if switched:
            update("rolling_back")
            try:
                if not guard:
                    guard = True
                    acquire_guard()
                head = git("rev-parse", "HEAD")
                assert head in (TARGET, BASE) and not git("status", "--porcelain", "--untracked-files=no")
                if head == TARGET:
                    git("reset", "--keep", BASE)
                for name in SERVICES:
                    command("docker", "tag", before[name]["image"], live_tag(name), timeout=20)
                up(PREVIOUS)
                restored = production(BASE)
                assert all(restored[name]["image"] == before[name]["image"] for name in SERVICES)
                assert all(restored[name] == before[name] for name in UNTOUCHED)
                rollback_ok = True
            except Exception:
                rollback_ok = False
        if guard:
            try:
                release_guard()
            except Exception:
                rollback_ok = False
        update("failed", status="failed", failed_phase=failed_phase, error_type=type(error).__name__,
               error=str(error)[:250], rollback_ok=rollback_ok)
        raise


def start(mode):
    with (CONTROL / "release.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = state()
        if mode == "prepare":
            assert current["status"] in {"not_started", "prepared", "failed"}
            assert current["status"] != "failed" or current.get("rollback_ok") is True
            receive()
        else:
            assert current["status"] == "prepared"
        update("starting_" + mode, status="running")
        with (CONTROL / "release.log").open("w") as log:
            os.fchmod(log.fileno(), 0o600)
            subprocess.Popen([sys.executable, __file__, "--run-" + mode], cwd=ROOT, stdin=subprocess.DEVNULL,
                             stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                             pass_fds=(lock.fileno(),))
    print(json.dumps({"started": mode, "target": TARGET}))


def main():
    args = sys.argv[1:]
    if args in (["--prepare"], ["--apply"]):
        start(args[0][2:])
    elif args == ["--run-prepare"]:
        try:
            prepare()
        except Exception as error:
            update("failed", status="failed", failed_phase=state().get("phase"),
                   error_type=type(error).__name__, error=str(error)[:250], rollback_ok=True)
            raise
    elif args == ["--run-apply"]:
        apply()
    elif args == ["--status"]:
        data = state()
        data.pop("before", None)
        data.pop("images", None)
        print(json.dumps(data))
    elif args == ["--inspect"]:
        before = production(BASE)
        idle(before)
        print(json.dumps({"head": BASE, "schema": SCHEMA, "healthy_services": list(before),
                          "free_bytes": shutil.disk_usage(ROOT).free}))
    elif args == ["--verify"]:
        assert state()["status"] == "success"
        installed = production(TARGET)
        assert all(installed[name]["image"] == state()["images"][name] for name in SERVICES)
        result = verify_services(installed, maintenance=False, smoke=True)
        print(json.dumps({"head": TARGET, "schema": SCHEMA, "healthy_services": list(installed), **result}))
    else:
        raise ValueError("unsupported fixed dossier release operation")


if __name__ == "__main__":
    main()
