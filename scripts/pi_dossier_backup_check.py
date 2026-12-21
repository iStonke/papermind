"""Restore a signed database artifact into a disposable container on the Pi."""
import json
from pathlib import Path
import re
import secrets
import subprocess
import time


ROOT = Path("/home/jan/papermind")
REVISION = "bfdeab431a639a579857f4e2ba0ef9339a7ce347"
SERVICES = ("backend", "frontend", "worker", "db", "ai", "caddy")
COMPOSE = ("docker", "compose", "-p", "papermind", "--env-file", ".env.prod",
           "-f", "docker-compose.prod.yml")
DATABASE = "papermind_dossier_restore"
USER = "restore_check"


def run(*args, timeout=30, check=True):
    result = subprocess.run(args, cwd=ROOT, timeout=timeout, capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(f"{args[0]} returned exit {result.returncode}")
    return result.stdout.strip()


def snapshot():
    assert run("git", "rev-parse", "HEAD") == REVISION, "active revision differs"
    assert not run("git", "status", "--porcelain", "--untracked-files=no"), "tracked source differs"
    containers = {}
    for service in SERVICES:
        identifier = run(*COMPOSE, "ps", "-q", service)
        assert re.fullmatch(r"[a-f0-9]{64}", identifier), f"{service} missing"
        state = run("docker", "inspect", "--format",
                    '{{.State.Running}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}', identifier)
        assert state in {"true healthy", "true none"}, f"{service} unhealthy"
        containers[service] = identifier
    return containers


def image_id(container):
    image = run("docker", "inspect", "--format", "{{.Image}}", container)
    assert re.fullmatch(r"sha256:[a-f0-9]{64}", image)
    return image


def wait_database(container):
    expires = time.monotonic() + 100
    while time.monotonic() < expires:
        if "accepting connections" in run("docker", "exec", container, "pg_isready",
                                          "-h", "127.0.0.1", "-U", USER, "-d", DATABASE, check=False):
            return
        time.sleep(2)
    raise RuntimeError("temporary database startup timed out")


def restore(backend_id, database_container, directory):
    with subprocess.Popen(("docker", "exec", backend_id, "cat", directory + "/database.dump"), cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as reader:
        assert reader.stdout is not None
        try:
            restored = subprocess.run(("docker", "exec", "-i", database_container, "pg_restore",
                                       "--exit-on-error", "--single-transaction", "--no-owner", "--no-acl",
                                       "-U", USER, "-d", DATABASE), cwd=ROOT, stdin=reader.stdout,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=360)
        finally:
            reader.stdout.close()
            if reader.poll() is None:
                try:
                    reader.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    reader.kill()
        assert restored.returncode == 0 and reader.wait() == 0, "temporary pg_restore failed"


def probe_call(function, arg):
    assert function in ("download", "validate_restored")
    return "scope = {}\n" + f"exec(compile({PROBE_SOURCE!r}, '<fixed dossier backup probe>', 'exec'), scope)\n" + (
        f"scope[{function!r}]({arg!r})\n"
    )


def main():
    before = None
    phase = "production state"
    token = secrets.token_hex(6)
    network = "papermind-dossier-restore-net-" + token
    database = "papermind-dossier-restore-db-" + token
    checker = "papermind-dossier-restore-check-" + token
    directory = "/tmp/papermind-dossier-restore-" + token
    backup_started = network_created = False
    result = {}
    try:
        before = snapshot()
        backend_id = before["backend"]
        # The dump is decrypted only in a private temporary path of the live
        # container. That directory must not be a production data mount.
        mounts = json.loads(run("docker", "inspect", "--format", "{{json .Mounts}}", backend_id))
        assert not any(Path(item["Destination"]) in (Path(directory), *Path(directory).parents) for item in mounts)
        phase = "read and verify archived database"
        backup_started = True
        payload = run("docker", "exec", backend_id, "python", "-c", probe_call("download", directory), timeout=200)
        archive = json.loads(payload.splitlines()[-1])
        if "backup_error" in archive:
            raise RuntimeError(archive["backup_error"])
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{6}", archive["archive"])
        assert re.fullmatch(r"\d{3}_[a-z0-9_]+", archive["schema"])
        assert archive["target"] in ("primary", "secondary")
        phase = "restore into disposable PostgreSQL"
        password = secrets.token_hex(24)
        run("docker", "network", "create", "--internal", network)
        network_created = True
        run("docker", "run", "-d", "--rm", "--pull", "never", "--name", database,
            "--network", network, "--memory", "768m", "--cpus", "0.75",
            "-e", "POSTGRES_DB=" + DATABASE, "-e", "POSTGRES_USER=" + USER,
            "-e", "POSTGRES_PASSWORD=" + password, image_id(before["db"]), timeout=60)
        wait_database(database)
        restore(backend_id, database, directory)
        phase = "verify restored dossier"
        url = f"postgresql://{USER}:{password}@{database}:5432/{DATABASE}"
        outcomes = run("docker", "run", "--rm", "--pull", "never", "--name", checker,
                       "--network", network, "--memory", "384m", "--cpus", "0.5",
                       "-e", "DATABASE_URL=" + url, "-e", "APP_DATABASE_URL=" + url,
                       "-e", "WORKER_DATABASE_URL=" + url, "--entrypoint", "python",
                       image_id(backend_id), "-c", probe_call("validate_restored", archive["schema"]),
                       timeout=140)
        checked = json.loads(outcomes.splitlines()[-1])
        result = {**archive, **checked, "ok": checked["dossier"], "database_restored": True}
    except (AssertionError, KeyError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        # Application errors and SQL output stay inside the test environment.
        reason = str(error) if isinstance(error, (AssertionError, RuntimeError)) else type(error).__name__
        result = {"ok": False, "phase": phase, "reason": reason}
    finally:
        cleanup = []
        if network_created:
            cleanup.append(("docker", "rm", "-f", checker, database))
            cleanup.append(("docker", "network", "rm", network))
        if backup_started:
            cleanup.append(("docker", "exec", before["backend"], "python", "-c",
                            f"import shutil; shutil.rmtree({directory!r}, ignore_errors=True)"))
        for command in cleanup:
            try:
                run(*command, check=False)
            except subprocess.TimeoutExpired:
                pass

    if cleanup:
        try:
            containers = run("docker", "ps", "-a", "--filter", f"name=^/papermind-dossier-restore-.*-{token}$", "-q")
            networks = run("docker", "network", "ls", "--filter", f"name=^{network}$", "-q")
            temp_removed = not backup_started or run(
                "docker", "exec", before["backend"], "python", "-c",
                f"from pathlib import Path; print(not Path({directory!r}).exists())",
            ) == "True"
            result["temporary_resources_removed"] = not containers and not networks and temp_removed
        except (RuntimeError, subprocess.TimeoutExpired):
            result["temporary_resources_removed"] = False
        result["ok"] = result["ok"] and result["temporary_resources_removed"]
    if before is not None:
        try:
            result["same_service_containers"] = snapshot() == before
        except (RuntimeError, AssertionError, subprocess.TimeoutExpired):
            result["same_service_containers"] = False
        result["ok"] = result["ok"] and result["same_service_containers"]
    print(json.dumps(result))
    if not result["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
