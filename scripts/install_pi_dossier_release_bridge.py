#!/usr/bin/env python3
"""Add the five fixed actions for b7e503c to the existing PaperMind bridge."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = Path("/Users/admin/Library/Application Support/PaperMind/papermind-pi-bridge.py")
PAYLOAD = BRIDGE.with_name("papermind-dossier-b7e503c.json")
TARGET = "b7e503c73fed8db28e91def1bfcadd35c2d8b0ae"
BUNDLE_SHA = "3067513d90ec76ee2b023bca599a13c7eee688f3c80bd63c70b67976ddb2e3db"
RUNNER_HASHES = {
    "pi_dossier_release.py": "8333f1dd471308783a21d97e7598cfc10f70c91be7dcc9798ec71b6fabe7a59e",
    "pi_dossier_release_probe.py": "9e43df43318da566762868b05a6a07197af6a9eaf346b9fbb58be510a0ba4568",
    "pi_rollout.py": "a59adea3a209bfbccb2da8bc35f3e748f76b5d961129b5608082f9645464449a",
}
PREVIOUS_RUNNERS = (
    "b5f7c5115ca795f266e3b36781663cf8dc7935fac017c290208ccbc51d45fb0c",
    "c5c6c6dca6b2769a765e8ee0704a5f099b15b6724dd50c40a395aa0f8eb5ff3e",
)
BASE = "7e04d50e87017f4811d3f512ab710799e0e4bd8d"
BEGIN = "# BEGIN fixed dossier release b7e503c\n"
END = "# END fixed dossier release b7e503c\n"
MODES = {"inspect": 110, "prepare": 110, "apply": 110, "status": 45, "verify": 200}


def load_inputs():
    bundle = (ROOT / ".runtime/pi-dossier-discovery/release.bundle").read_bytes()
    assert hashlib.sha256(bundle).hexdigest() == BUNDLE_SHA
    files = {name: (ROOT / "scripts" / name).read_bytes() for name in RUNNER_HASHES}
    assert all(hashlib.sha256(data).hexdigest() == RUNNER_HASHES[name] for name, data in files.items())
    packed = base64.b64encode(zlib.compress(json.dumps({
        name: base64.b64encode(data).decode() for name, data in files.items()
    }).encode(), 9)).decode()
    payload = json.dumps({"bundle": base64.b64encode(bundle).decode(), "sha256": BUNDLE_SHA})
    return packed, payload


def fixed_commands(packed):
    commands = {}
    for mode, timeout in MODES.items():
        program = f"""import base64, fcntl, hashlib, json, os, runpy, subprocess, sys, zlib
from pathlib import Path
sys.dont_write_bytecode = True
directory = Path('/home/jan/papermind/.runtime/dossier-release-b7e503c')
assert not directory.is_symlink() and not directory.parent.is_symlink()
directory.mkdir(parents=True, mode=0o700, exist_ok=True)
assert directory.stat().st_uid == os.getuid() and directory.stat().st_mode & 0o077 == 0
expected = {RUNNER_HASHES!r}
entries = json.loads(zlib.decompress(base64.b64decode({packed!r})))
assert entries.keys() == expected.keys()
for name, value in entries.items():
    data = base64.b64decode(value, validate=True)
    assert hashlib.sha256(data).hexdigest() == expected[name]
    path = directory / name
    assert not path.is_symlink()
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]:
        assert name == "pi_dossier_release.py"
        assert hashlib.sha256(path.read_bytes()).hexdigest() in {PREVIOUS_RUNNERS!r}
        with (directory / "release.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            state = json.loads((directory / "state.json").read_text())
            assert state.get("status") == "failed" and state.get("rollback_ok") is True
            assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd="/home/jan/papermind", text=True, timeout=15).strip() == {BASE!r}
            temporary = directory / ('.' + name + '.' + str(os.getpid()))
            with temporary.open('xb') as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(data)
            temporary.replace(path)
    if not path.exists():
        temporary = directory / ('.' + name + '.' + str(os.getpid()))
        with temporary.open('xb') as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
        temporary.replace(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected[name]
sys.path.insert(0, str(directory))
runner = directory / 'pi_dossier_release.py'
sys.argv = [str(runner), {('--' + mode)!r}]
runpy.run_path(str(runner), run_name='__main__')
"""
        compile(program, "<fixed bridge action>", "exec")
        command = "python3 -c " + shlex.quote(program)
        assert len(command.encode()) < 100000
        commands["dossier_release_" + mode] = (command, timeout)
    return commands


def bridged(source, commands):
    if BEGIN in source:
        before, tail = source.split(BEGIN, 1)
        _, after = tail.split(END, 1)
        source = before + after
    anchor = "\ndef configure_logging()"
    assert source.count(anchor) == 1 and "ACTION_INPUT_PATHS" in source
    before, after = source.split(anchor, 1)
    addition = (BEGIN + "ACTIONS.update(" + repr(commands) + ")\n"
                + "ACTION_INPUT_PATHS.update({'dossier_release_prepare': Path(" + repr(str(PAYLOAD)) + ")})\n" + END)
    updated = before.rstrip("\n") + "\n\n" + addition + anchor + after
    compile(updated, str(BRIDGE), "exec")
    return updated


def private_replace(path, content, mode):
    assert not path.is_symlink()
    temporary = path.with_name(path.name + f".{os.getpid()}.part")
    with temporary.open("x", encoding="utf-8") as file:
        os.fchmod(file.fileno(), mode)
        file.write(content)
    temporary.replace(path)


def main():
    assert sys.argv[1:] in ([], ["--check"])
    packed, payload = load_inputs()
    assert not BRIDGE.is_symlink() and not PAYLOAD.is_symlink()
    assert BRIDGE.stat().st_uid == os.getuid()
    commands = fixed_commands(packed)
    source = BRIDGE.read_text()
    updated = bridged(source, commands)
    if not sys.argv[1:]:
        backup = BRIDGE.with_suffix(".before-dossier-b7e503c.bak")
        assert not backup.is_symlink()
        if not backup.exists():
            shutil.copy2(BRIDGE, backup)
        private_replace(PAYLOAD, payload, 0o600)
        private_replace(BRIDGE, updated, stat.S_IMODE(BRIDGE.stat().st_mode))
    print(json.dumps({"target": TARGET, "actions": list(commands), "installed": not sys.argv[1:]}))


if __name__ == "__main__":
    main()
