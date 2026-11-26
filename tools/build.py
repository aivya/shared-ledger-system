"""Build a portable Python zipapp using only the standard library."""

import compileall
import shutil
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    if not compileall.compile_dir(ROOT / "shared_ledger", quiet=1):
        raise SystemExit("Python compilation failed")
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    destination = ROOT / "dist" / "shared_ledger.pyz"
    destination.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="package-", dir=build) as directory:
        stage = Path(directory)
        shutil.copytree(
            ROOT / "shared_ledger",
            stage / "shared_ledger",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        (stage / "__main__.py").write_text(
            "from shared_ledger.app import main\nraise SystemExit(main())\n", encoding="utf-8"
        )
        zipapp.create_archive(
            stage, destination, interpreter="/usr/bin/env python3", compressed=True
        )
    print(f"Built: {destination}")
    print("Run: python dist/shared_ledger.pyz --demo")


if __name__ == "__main__":
    main()
