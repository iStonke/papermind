#!/usr/bin/env python3
"""Add fixed actions for the approved backup-admission release c40d0de."""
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
PAYLOAD = BRIDGE.with_name("papermind-backup-admission-c40d0de.json")
TARGET = "c40d0dea7ebb6767b3efb4e881276f06ca24e92e"
BUNDLE_SHA = "637a4b77121671f5da6edd0097821deb32e6d29c705bcea1467675011e88ec93"
RUNNER_HASHES = {
    "pi_backup_admission_release.py": "4ab204c0479958c5969d8a5ee0e4045992bd3433aa5b7b090db3d010c2c53e26",
    "pi_backup_admission_probe.py": "b4d85c480775ae0653595200282f5a86126705f251ece0d2b34308fccb17eab9",
    "pi_dossier_release.py": "8333f1dd471308783a21d97e7598cfc10f70c91be7dcc9798ec71b6fabe7a59e",
    "pi_rollout.py": "a59adea3a209bfbccb2da8bc35f3e748f76b5d961129b5608082f9645464449a",
}
PREVIOUS = {
    "pi_backup_admission_release.py": "62ca5d9934c55366b00142438160c6453cafc704427d18a4ba635f725f0b9a90",
    "pi_backup_admission_probe.py": "0dcf24d984b8e601ea9b34cd87f6212dfc1460ff55b8d67d4c7b42b380244dd4",
}
BASE = "55ae5967cc077c063d16d96e3ab129220ecdea8e"
BEGIN = "# BEGIN fixed backup admission release c40d0de\n"
END = "# END fixed backup admission release c40d0de\n"
MODES = {"inspect": 110, "prepare": 110, "apply": 110, "status": 45, "verify": 200}


def load_inputs():
    bundle = (ROOT / ".runtime/pi-backup-admission/release.bundle").read_bytes()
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
directory = Path('/home/jan/papermind/.runtime/backup-admission-c40d0de')
assert not directory.is_symlink() and not directory.parent.is_symlink()
directory.mkdir(parents=True, mode=0o700, exist_ok=True)
assert directory.stat().st_uid == os.getuid() and directory.stat().st_mode & 0o077 == 0
expected = {RUNNER_HASHES!r}
previous = {PREVIOUS!r}
entries = json.loads(zlib.decompress(base64.b64decode({packed!r})))
assert entries.keys() == expected.keys()
for name, value in entries.items():
    data = base64.b64decode(value, validate=True)
    assert hashlib.sha256(data).hexdigest() == expected[name]
    path = directory / name
    assert not path.is_symlink()
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == previous.get(name)
        with (directory / "release.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            state = json.loads((directory / "state.json").read_text())
            assert state.get("status") == "failed" and state.get("rollback_ok") is True
            assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd="/home/jan/papermind", text=True, timeout=15).strip() == {BASE!r}
            temporary = directory / ('.' + name + '.' + str(os.getpid()))
            with temporary.open("xb") as handle:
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
runner = directory / 'pi_backup_admission_release.py'
sys.argv = [str(runner), {('--' + mode)!r}]
runpy.run_path(str(runner), run_name='__main__')
"""
        compile(program, "<fixed bridge action>", "exec")
        command = "python3 -c " + shlex.quote(program)
        assert len(command.encode()) < 100000
        commands["backup_admission_release_" + mode] = (command, timeout)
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
                + "ACTION_INPUT_PATHS.update({'backup_admission_release_prepare': Path(" + repr(str(PAYLOAD)) + ")})\n" + END)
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
        backup = BRIDGE.with_suffix(".before-backup-admission-c40d0de.bak")
        assert not backup.is_symlink()
        if not backup.exists():
            shutil.copy2(BRIDGE, backup)
        private_replace(PAYLOAD, payload, 0o600)
        private_replace(BRIDGE, updated, stat.S_IMODE(BRIDGE.stat().st_mode))
    print(json.dumps({"target": TARGET, "actions": list(commands), "installed": not sys.argv[1:]}))


if __name__ == "__main__":
    main()
