"""Verify that the distributable contains application sources only and can start."""

import contextlib
import io
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

from tools.build import main

ROOT = Path(__file__).resolve().parents[1]


class BuildTests(unittest.TestCase):
    def test_archive_and_entrypoint(self):
        with contextlib.redirect_stdout(io.StringIO()):
            main()
        archive = ROOT / "dist/shared_ledger.pyz"
        with zipfile.ZipFile(archive) as package:
            names = package.namelist()
            self.assertIn("__main__.py", names)
            self.assertIn("shared_ledger/app.py", names)
            self.assertFalse(
                any(
                    "tests/" in name or "__pycache__" in name or ".sqlite3" in name
                    for name in names
                )
            )
        result = subprocess.run(
            [sys.executable, str(archive), "--help"], capture_output=True, check=False, timeout=15
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr.decode("utf-8", errors="replace"))
        self.assertIn(b"--demo", result.stdout)


if __name__ == "__main__":
    unittest.main()
