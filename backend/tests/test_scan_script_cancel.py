"""Abbruchsignal des Host-Scanskripts (deploy/scan-button/papermind-scan.sh).

Ein Abbruch ohne laufenden Scan hinterließ früher die Signaldatei; jeder
folgende Scan wurde dadurch sofort beendet. Das Skript läuft hier mit einem
simulierten ``scanimage`` - geprüft wird das Verhalten, nicht die Hardware.
"""
import os
import platform
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "scan-button" / "papermind-scan.sh"
JOB = "11111111-2222-3333-4444-555555555555"
FAKE_SCANIMAGE = """#!/bin/bash
[[ "${FAKE_SCAN_FAIL:-}" == 1 ]] && { echo "scanimage: device busy" >&2; exit 1; }
trap 'exit 143' TERM
for i in $(seq 1 ${FAKE_SCAN_STEPS:-5}); do head -c 1024 /dev/zero; sleep 0.1; done
"""


@unittest.skipUnless(
    platform.system() == "Linux" and SCRIPT.is_file() and shutil.which("flock") and shutil.which("bash"),
    "Scanskript braucht Linux (GNU stat, flock)",
)
class ScanScriptCancelTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.inbox = root / "inbox"
        self.inbox.mkdir()
        bin_dir = root / "bin"
        bin_dir.mkdir()
        scanimage = bin_dir / "scanimage"
        scanimage.write_text(FAKE_SCANIMAGE)
        scanimage.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
                    "SCAN_INBOX_DIR": str(self.inbox), "SCAN_LIVE_PREVIEW": "false",
                    "PAPERMIND_SCAN_JOB_ID": JOB}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _scan(self, **env) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(SCRIPT), "page"], env={**self.env, **env},
                              capture_output=True, text=True, timeout=60)

    def _signal(self, job: str = "", *, age_seconds: float = 5) -> Path:
        signal = self.inbox / ".papermind-scan-cancel"
        signal.write_text(f"cancel\t{job}\n")
        stamp = time.time() - age_seconds
        os.utime(signal, (stamp, stamp))
        return signal

    def _pages(self) -> list[Path]:
        return sorted(self.inbox.glob(".papermind-batch-*/page-*.png"))

    def _result(self) -> str | None:
        path = self.inbox / f".papermind-scan-result-{JOB}"
        return path.read_text().strip() if path.exists() else None

    def test_leftover_signal_no_longer_blocks_the_next_scan(self) -> None:
        for job in ("", "99999999-2222-3333-4444-555555555555"):
            with self.subTest(job=job or "ohne Job"):
                signal = self._signal(job)
                result = self._scan()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(signal.exists())
                self.assertTrue(self._pages())
                self.assertIsNone(self._result())

    def test_signal_naming_the_waiting_job_cancels_it_cleanly(self) -> None:
        self._signal(JOB)
        result = self._scan()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self._pages(), [])
        self.assertEqual(self._result(), "cancelled")
        self.assertIn("SCANNING=false", (self.inbox / ".papermind-scanner-status").read_text())

    def test_signal_during_a_scan_cancels_it_and_the_next_scan_runs(self) -> None:
        process = subprocess.Popen(["bash", str(SCRIPT), "page"], env={**self.env, "FAKE_SCAN_STEPS": "60"},
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        time.sleep(1)
        self._signal(age_seconds=0)
        output, _ = process.communicate(timeout=60)
        self.assertEqual(process.returncode, 0, output)
        self.assertIn("Scan abgebrochen", output)
        self.assertEqual(self._pages(), [])
        follow_up = self._scan()
        self.assertEqual(follow_up.returncode, 0, follow_up.stdout + follow_up.stderr)
        self.assertEqual(len(self._pages()), 1)

    def test_hardware_failure_is_reported_for_the_job(self) -> None:
        result = self._scan(FAKE_SCAN_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self._result(), "failed")


if __name__ == "__main__":
    unittest.main()
