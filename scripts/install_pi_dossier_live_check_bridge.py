#!/usr/bin/env python3
"""Install one parameter-free dossier check for the approved bfdeab4 checkout."""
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
ACTION = "dossier_live_check_bfdeab4"
REVISION = "bfdeab431a639a579857f4e2ba0ef9339a7ce347"
RUNNER_HASHES = {
    "pi_dossier_live_check.py": "d1d71d7b1a7a793bfce0b0371b2a56aedac2b912211b51c8327a7e36c3342f69",
    "pi_dossier_release_probe.py": "9e43df43318da566762868b05a6a07197af6a9eaf346b9fbb58be510a0ba4568",
}
BEGIN = "# BEGIN fixed dossier live check bfdeab4\n"
END = "# END fixed dossier live check bfdeab4\n"


def install(check):
    assert not BRIDGE.is_symlink() and BRIDGE.stat().st_uid == os.getuid()
    mode = stat.S_IMODE(BRIDGE.stat().st_mode)
    assert mode & 0o077 == 0
    files = {name: (ROOT / "scripts" / name).read_bytes() for name in RUNNER_HASHES}
    assert all(hashlib.sha256(value).hexdigest() == RUNNER_HASHES[name] for name, value in files.items())
    packed = base64.b64encode(zlib.compress(json.dumps({
        name: base64.b64encode(value).decode() for name, value in files.items()
    }).encode(), 9)).decode()
    program = f"""import base64, hashlib, json, zlib
files = json.loads(zlib.decompress(base64.b64decode({packed!r})))
expected = {RUNNER_HASHES!r}
assert files.keys() == expected.keys()
files = {{name: base64.b64decode(data, validate=True) for name, data in files.items()}}
assert all(hashlib.sha256(data).hexdigest() == expected[name] for name, data in files.items())
scope = {{'__name__': '__main__', 'PROBE_SOURCE': files['pi_dossier_release_probe.py'].decode()}}
exec(compile(files['pi_dossier_live_check.py'], '<fixed dossier live check>', 'exec'), scope)
"""
    compile(program, "<fixed dossier bridge action>", "exec")
    command = "python3 -c " + shlex.quote(program)
    assert len(command.encode()) < 50_000

    source = BRIDGE.read_text()
    if BEGIN in source:
        before, tail = source.split(BEGIN, 1)
        _, after = tail.split(END, 1)
        source = before + after
    anchor = "\ndef configure_logging()"
    assert source.count(anchor) == 1
    before, after = source.split(anchor, 1)
    addition = BEGIN + f"ACTIONS[{ACTION!r}] = {(command, 240)!r}\n" + END
    updated = before.rstrip("\n") + "\n\n" + addition + anchor + after
    compile(updated, str(BRIDGE), "exec")

    if not check:
        backup = BRIDGE.with_suffix(".before-dossier-live-bfdeab4.bak")
        assert not backup.is_symlink()
        if not backup.exists():
            shutil.copy2(BRIDGE, backup)
        temporary = BRIDGE.with_suffix(f".{os.getpid()}.dossier-live.part")
        with temporary.open("x", encoding="utf-8") as file:
            os.fchmod(file.fileno(), mode)
            file.write(updated)
        temporary.replace(BRIDGE)
    print(json.dumps({"action": ACTION, "target": REVISION, "installed": not check}))


if __name__ == "__main__":
    assert sys.argv[1:] in ([], ["--check"])
    install(check=bool(sys.argv[1:]))
