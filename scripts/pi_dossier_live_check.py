"""Verify dossiers on the single already-running bfdeab4 checkout."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


ROOT = Path("/home/jan/papermind")
REVISION = "bfdeab431a639a579857f4e2ba0ef9339a7ce347"
SCHEMA = "132_case_file_last_view"
SERVICES = ("backend", "frontend", "worker", "db", "ai", "caddy")
ASSET_NAME = r"[a-zA-Z0-9._~-]+\.js"
MARKER = "case-ideas-title"
BACKEND_FILES = ("routers/case_files.py", "services/case_file_discovery.py",
                 "services/case_file_rules.py", "services/smart_folder_query.py")
COMPOSE = ("docker", "compose", "-p", "papermind", "--env-file", ".env.prod",
           "-f", "docker-compose.prod.yml")


def read(*args, timeout=30):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{args[0]} returned exit {result.returncode}")
    return result.stdout


def snapshot():
    assert read("git", "rev-parse", "HEAD").decode().strip() == REVISION, "active revision differs"
    assert not read("git", "status", "--porcelain", "--untracked-files=no"), "tracked source differs"
    containers = {}
    for service in SERVICES:
        identifier = read(*COMPOSE, "ps", "-q", service).decode().strip()
        assert re.fullmatch(r"[a-f0-9]{64}", identifier), f"{service} missing"
        state = read("docker", "inspect", "--format",
                     '{{.State.Running}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}',
                     identifier).decode().strip()
        assert state in {"true healthy", "true none"}, f"{service} unhealthy"
        containers[service] = identifier
    return containers


def check_images(containers):
    for path in BACKEND_FILES:
        expected = read("git", "show", f"{REVISION}:backend/app/{path}")
        installed = read("docker", "exec", containers["backend"], "cat", f"/app/app/{path}")
        assert sha256(expected).digest() == sha256(installed).digest(), f"deployed API file differs: {path}"

    files = read("docker", "exec", containers["frontend"], "sh", "-c",
                 "grep -l -F 'case-ideas-title' /opt/papermind-dist/assets/*.js").decode().splitlines()
    assert len(files) == 1, "expected one deployed dossier asset"
    selected = files[0].removeprefix("/opt/papermind-dist/assets/")
    assert re.fullmatch(ASSET_NAME, selected), "unexpected dossier asset name"
    manifest = json.loads(read("docker", "exec", containers["frontend"], "cat",
                               "/opt/papermind-dist/.vite/manifest.json"))
    entries = [item["file"].removeprefix("assets/") for item in manifest.values() if item.get("isEntry")]
    assert len(entries) == 1 and re.fullmatch(ASSET_NAME, entries[0]), "unexpected app entry asset"
    assert any(item["file"] == "assets/" + selected for item in manifest.values()), "dossier asset not in build"
    return entries[0], selected


NETWORK_CHECK = """
import json
import urllib.error
import urllib.request
from app.services.maintenance import is_maintenance_active
assert not is_maintenance_active(), "maintenance active"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
def get(url, size=1):
    with opener.open(url, timeout=10) as response:
        assert response.status == 200
        return response.read(size)

assert get("http://127.0.0.1:8040/health/ready")
page = get("http://frontend/dossiers", 262144)
assert ("/assets/" + ENTRY).encode() in page, "deployed application entry missing"
assert MARKER.encode() in get("http://frontend/assets/" + ASSET, 2 * 1024 * 1024), "dossier UI not delivered"
try:
    get("http://frontend/api/case-files/suggestions")
except urllib.error.HTTPError as error:
    assert error.code == 401, "anonymous production route status"
else:
    raise RuntimeError("anonymous production route accessible")
print(json.dumps({"frontend_route": True, "frontend_dossier_asset": True, "anonymous_http_401": True}))
"""


def main():
    phase = "production state"
    try:
        before = snapshot()
        phase = "deployed source and frontend bundle"
        entry, asset = check_images(before)
        phase = "HTTP routing"
        parameters = f"ENTRY = {entry!r}\nASSET = {asset!r}\nMARKER = {MARKER!r}\n"
        network = json.loads(read("docker", "exec", before["backend"], "python", "-c",
                                  parameters + NETWORK_CHECK, timeout=65))
        phase = "synthetic dossier workflow"
        probe = ("from app.services.maintenance import write_activity\n"
                 "namespace = {'__name__': 'dossier_live_workflow'}\n"
                 f"exec(compile({PROBE_SOURCE!r}, '<fixed dossier workflow>', 'exec'), namespace)\n"
                 f"namespace['EXPECTED_SCHEMA'] = {SCHEMA!r}\n"
                 "with write_activity(wait=False):\n"
                 "    namespace['main']()\n")
        workflow = json.loads(read("docker", "exec", before["backend"], "python", "-c", probe,
                                   timeout=130).decode().splitlines()[-1])
        assert all(workflow.values()), "synthetic workflow incomplete"
        phase = "production state after verification"
        assert snapshot() == before, "production changed during verification"
    except (AssertionError, KeyError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        # Only fixed verifier checks supply assertion strings. Never echo
        # application output, database errors, or command arguments here.
        details = str(error) if isinstance(error, (AssertionError, RuntimeError)) else type(error).__name__
        print(json.dumps({"ok": False, "phase": phase, "reason": details}))
        raise SystemExit(1) from None

    print(json.dumps({"ok": True, "head": REVISION, "schema": SCHEMA, **network, **workflow,
                      "same_service_containers": True}))


if __name__ == "__main__":
    main()
