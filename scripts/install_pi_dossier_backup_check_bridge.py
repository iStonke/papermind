#!/usr/bin/env python3
"""Install the explicitly approved read-only NAS dossier restore checks."""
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
BASE_REVISION = "bfdeab431a639a579857f4e2ba0ef9339a7ce347"
ACTIONS = {
    "dossier_backup_check_bfdeab4": BASE_REVISION,
    "dossier_backup_check_45b0d92": "45b0d92127ffaa3e2028d222873933cdec751ba8",
    "dossier_backup_check_55ae596": "55ae5967cc077c063d16d96e3ab129220ecdea8e",
}
RUNNER_HASHES = {
    "pi_dossier_backup_check.py": "4d64d92ad84f21c82698f17d561af6e6307ac9c3a426a6f0637b974940aa484b",
    "pi_dossier_backup_probe.py": "2f096d1ae94b6781a88a5e7fab39be3543e391a46e3872e1784890744c407d62",
}
BEGIN = "# BEGIN fixed dossier backup check bfdeab4\n"
END = "# END fixed dossier backup check bfdeab4\n"


def install(check):
    assert not BRIDGE.is_symlink() and BRIDGE.stat().st_uid == os.getuid()
    mode = stat.S_IMODE(BRIDGE.stat().st_mode)
    assert mode & 0o077 == 0
    files = {name: (ROOT / "scripts" / name).read_bytes() for name in RUNNER_HASHES}
    assert all(hashlib.sha256(value).hexdigest() == RUNNER_HASHES[name] for name, value in files.items())
    packed = base64.b64encode(zlib.compress(json.dumps({
        name: base64.b64encode(value).decode() for name, value in files.items()
    }).encode(), 9)).decode()
    commands = {}
    for action, revision in ACTIONS.items():
        program = f"""import base64, hashlib, json, zlib
files = json.loads(zlib.decompress(base64.b64decode({packed!r})))
expected = {RUNNER_HASHES!r}
assert files.keys() == expected.keys()
files = {{name: base64.b64decode(data, validate=True) for name, data in files.items()}}
assert all(hashlib.sha256(data).hexdigest() == expected[name] for name, data in files.items())
scope = {{'__name__': '__main__', 'PROBE_SOURCE': files['pi_dossier_backup_probe.py'].decode()}}
source = files['pi_dossier_backup_check.py'].decode()
assert source.count({BASE_REVISION!r}) == 1
source = source.replace({BASE_REVISION!r}, {revision!r}, 1)
exec(compile(source, '<fixed dossier backup check>', 'exec'), scope)
"""
        compile(program, "<fixed dossier bridge action>", "exec")
        command = "python3 -c " + shlex.quote(program)
        assert len(command.encode()) < 50_000
        commands[action] = (command, 1050)

    source = BRIDGE.read_text()
    if BEGIN in source:
        before, tail = source.split(BEGIN, 1)
        _, after = tail.split(END, 1)
        source = before + after
    anchor = "\ndef configure_logging()"
    assert source.count(anchor) == 1
    before, after = source.split(anchor, 1)
    addition = BEGIN + f"ACTIONS.update({commands!r})\n" + END
    updated = before.rstrip("\n") + "\n\n" + addition + anchor + after
    compile(updated, str(BRIDGE), "exec")

    if not check:
        backup = BRIDGE.with_suffix(".before-dossier-backup-bfdeab4.bak")
        assert not backup.is_symlink()
        if not backup.exists():
            shutil.copy2(BRIDGE, backup)
        temporary = BRIDGE.with_suffix(f".{os.getpid()}.dossier-backup.part")
        with temporary.open("x", encoding="utf-8") as file:
            os.fchmod(file.fileno(), mode)
            file.write(updated)
        temporary.replace(BRIDGE)
    print(json.dumps({"actions": ACTIONS, "installed": not check}))


if __name__ == "__main__":
    assert sys.argv[1:] in ([], ["--check"])
    install(check=bool(sys.argv[1:]))
