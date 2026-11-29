"""Tests for the clean submission packager (Issue #29, §5)."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGER = ROOT / "tools" / "package_submission.py"
VERIFIER = ROOT / "tools" / "verify_submission.py"
EXPECTED_NAME = "24120010_24120035_24120036_24120070_24120135"


def test_package_submission_builds_verified_clean_zip(tmp_path: Path) -> None:
    """Issue #29: packager creates a clean <20 MB zip that passes verify_submission.py."""
    proc = subprocess.run(
        [sys.executable, str(PACKAGER), "--output-dir", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"packager failed:\n{proc.stdout}\n{proc.stderr}"

    zip_path = tmp_path / f"{EXPECTED_NAME}.zip"
    assert zip_path.is_file()
    assert zip_path.stat().st_size < 20 * 1024 * 1024

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())

    assert f"{EXPECTED_NAME}/Source/main.py" in names
    assert f"{EXPECTED_NAME}/Source/README.md" in names
    assert f"{EXPECTED_NAME}/Source/requirements.txt" in names
    assert f"{EXPECTED_NAME}/README.md" in names
    assert f"{EXPECTED_NAME}/requirements.txt" in names
    assert f"{EXPECTED_NAME}/Report.pdf" in names
    assert not any("__pycache__" in n or ".venv" in n or ".git" in n for n in names)

    verify_proc = subprocess.run(
        [sys.executable, str(VERIFIER), str(zip_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert verify_proc.returncode == 0, f"verifier failed:\n{verify_proc.stdout}"
    assert "ALL CHECKS PASSED" in verify_proc.stdout
    assert "WARNING" not in verify_proc.stdout
