#!/usr/bin/env python3
"""Install the fixed local bridge actions for the cover-view removal."""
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

from pi_cover_view_release import BUNDLE_SHA, NAME, TARGET


ROOT = Path(__file__).resolve().parents[1]
BRIDGE = Path("/Users/admin/Library/Application Support/PaperMind/papermind-pi-bridge.py")
PAYLOAD = BRIDGE.with_name(f"papermind-{NAME}.json")
RUNNERS = {
    "pi_cover_view_release.py": "91f357eeb9a0a7ad7a7b1017ffafa86e2c5879943faaf07a5c0fa819e784d046",
    "pi_dossier_release.py": "8333f1dd471308783a21d97e7598cfc10f70c91be7dcc9798ec71b6fabe7a59e",
    "pi_rollout.py": "a59adea3a209bfbccb2da8bc35f3e748f76b5d961129b5608082f9645464449a",
}
BEGIN = f"# BEGIN fixed release {NAME}\n"
END = f"# END fixed release {NAME}\n"


def actions():
    files = {}
    for name, digest in RUNNERS.items():
        data = (ROOT / "scripts" / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        files[name] = base64.b64encode(data).decode()
    packed = base64.b64encode(zlib.compress(json.dumps(files).encode(), 9)).decode()
    commands = {}
    for mode, timeout in {"inspect": 120, "prepare": 45, "apply": 45, "status": 30, "verify": 150}.items():
        program = f"""import base64, hashlib, json, os, runpy, sys, zlib
from pathlib import Path
sys.dont_write_bytecode = True
directory = Path('/home/jan/papermind/.runtime') / {NAME!r}
assert not directory.is_symlink() and not directory.parent.is_symlink()
directory.mkdir(mode=0o700, exist_ok=True)
assert directory.stat().st_uid == os.getuid() and directory.stat().st_mode & 0o077 == 0
expected = {RUNNERS!r}
files = json.loads(zlib.decompress(base64.b64decode({packed!r})))
assert files.keys() == expected.keys()
for name, encoded in files.items():
    data = base64.b64decode(encoded, validate=True)
    assert hashlib.sha256(data).hexdigest() == expected[name]
    path = directory / name
    assert not path.is_symlink()
    if not path.exists():
        temporary = path.with_name('.' + name + '.' + str(os.getpid()))
        with temporary.open('xb') as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
        temporary.replace(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected[name]
sys.path.insert(0, str(directory))
runner = directory / 'pi_cover_view_release.py'
sys.argv = [str(runner), {('--' + mode)!r}]
runpy.run_path(str(runner), run_name='__main__')
"""
        compile(program, "<fixed bridge action>", "exec")
        commands[f"cover_view_release_{mode}"] = ("python3 -c " + shlex.quote(program), timeout)
    return commands


def private_replace(path, content, mode):
    assert not path.is_symlink()
    temporary = path.with_name(f".{path.name}.{os.getpid()}.part")
    with temporary.open("x", encoding="utf-8") as file:
        os.fchmod(file.fileno(), mode)
        file.write(content)
    temporary.replace(path)


def main():
    assert sys.argv[1:] in ([], ["--check"])
    bundle = (ROOT / ".runtime/cover-view-release/release.bundle").read_bytes()
    assert hashlib.sha256(bundle).hexdigest() == BUNDLE_SHA
    assert not BRIDGE.is_symlink() and BRIDGE.stat().st_uid == os.getuid()
    assert not PAYLOAD.is_symlink()
    source = BRIDGE.read_text()
    if BEGIN in source:
        before, tail = source.split(BEGIN, 1)
        _, after = tail.split(END, 1)
        source = before + after
    anchor = "\ndef configure_logging()"
    assert source.count(anchor) == 1 and "ACTION_INPUT_PATHS" in source
    before, after = source.split(anchor, 1)
    commands = actions()
    addition = (f"{BEGIN}ACTIONS.update({commands!r})\n"
                f"ACTION_INPUT_PATHS.update({{'cover_view_release_prepare': Path({str(PAYLOAD)!r})}})\n{END}")
    updated = before.rstrip("\n") + "\n\n" + addition + anchor + after
    compile(updated, str(BRIDGE), "exec")
    if not sys.argv[1:]:
        backup = BRIDGE.with_suffix(f".before-{NAME}.bak")
        assert not backup.is_symlink()
        if not backup.exists():
            shutil.copy2(BRIDGE, backup)
        payload = json.dumps({"bundle": base64.b64encode(bundle).decode(), "sha256": BUNDLE_SHA})
        private_replace(PAYLOAD, payload, 0o600)
        private_replace(BRIDGE, updated, stat.S_IMODE(BRIDGE.stat().st_mode))
    print(json.dumps({"target": TARGET, "actions": list(commands), "installed": not sys.argv[1:]}))


if __name__ == "__main__":
    main()
