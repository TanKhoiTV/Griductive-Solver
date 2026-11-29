#!/usr/bin/env python3
"""Clean submission packager for CSC14003 Project 2 (Issue #29, §5).

Builds ``24120010_24120035_24120036_24120070_24120135.zip`` from a clean ``git archive``
export of the target git ref (default ``HEAD``) so leftover ``__pycache__``, ``.venv``,
``.git``, and temporary files can never leak into the graded archive.

Archive layout (§5):
    24120010_24120035_24120036_24120070_24120135/
    ├── Source/
    │   ├── main.py
    │   ├── README.md
    │   ├── requirements.txt
    │   └── griductive/...
    ├── README.md
    ├── requirements.txt
    ├── CREDITS.md
    ├── LICENSE
    └── Report.pdf
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

#: Team folder & archive stem per §5 (sorted student IDs).
DEFAULT_PACKAGE_NAME = "24120010_24120035_24120036_24120070_24120135"

#: Top-level files copied from the clean export into the submission root.
ROOT_FILES = ("README.md", "requirements.txt", "CREDITS.md", "LICENSE")

#: Files also mirrored inside ``Source/`` to satisfy the §5 tree diagram verbatim.
SOURCE_MIRROR_FILES = ("README.md", "requirements.txt")


def _export_clean_tree(repo_root: Path, ref: str, dest_dir: Path) -> None:
    """Export tracked files at ``ref`` via ``git archive`` into ``dest_dir``."""
    archive_zip = dest_dir / "_git_export.zip"
    subprocess.run(
        ["git", "-C", str(repo_root), "archive", "--format=zip", f"--output={archive_zip}", ref],
        check=True,
    )
    with zipfile.ZipFile(archive_zip, "r") as zf:
        zf.extractall(dest_dir / "clean")
    archive_zip.unlink()


def build_submission_zip(
    repo_root: Path,
    output_dir: Path,
    *,
    ref: str = "HEAD",
    package_name: str = DEFAULT_PACKAGE_NAME,
    verify: bool = True,
) -> Path:
    """Build and optionally verify the clean submission zip archive."""
    output_dir.mkdir(parents=True, exist_ok=True)
    zip_path = output_dir / f"{package_name}.zip"

    with tempfile.TemporaryDirectory(prefix="griductive_pkg_") as tmp_str:
        tmp_dir = Path(tmp_str)
        _export_clean_tree(repo_root, ref, tmp_dir)
        clean_root = tmp_dir / "clean"

        report_src = clean_root / "Report" / "main.pdf"
        if not report_src.is_file():
            raise FileNotFoundError(
                f"Compiled report not found at {report_src} in git ref {ref!r}."
            )

        staging = tmp_dir / package_name
        staging.mkdir()

        # Copy Source/ cleanly (excluding any .gitkeep placeholders)
        source_src = clean_root / "Source"
        source_dst = staging / "Source"
        shutil.copytree(
            source_src,
            source_dst,
            ignore=shutil.ignore_patterns(".gitkeep", "__pycache__", "*.pyc", "*.pyo"),
        )

        # Mirror README.md and requirements.txt into Source/ (matches §5 diagram)
        for name in SOURCE_MIRROR_FILES:
            src = clean_root / name
            if src.is_file():
                shutil.copy2(src, source_dst / name)

        # Copy root files
        for name in ROOT_FILES:
            src = clean_root / name
            if src.is_file():
                shutil.copy2(src, staging / name)

        # Copy compiled report as Report.pdf at submission root (§5)
        shutil.copy2(report_src, staging / "Report.pdf")

        # Write zip archive with deterministic sorted POSIX paths
        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for file_path in sorted(staging.rglob("*")):
                if file_path.is_file():
                    arcname = (Path(package_name) / file_path.relative_to(staging)).as_posix()
                    zf.write(file_path, arcname)

    if verify:
        verify_script = repo_root / "tools" / "verify_submission.py"
        result = subprocess.run(
            [sys.executable, str(verify_script), str(zip_path)],
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"verify_submission.py failed for {zip_path}")

    return zip_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Package clean CSC14003 Project 2 submission zip.")
    parser.add_argument(
        "--ref",
        default="HEAD",
        help="Git ref to export cleanly via git archive (default: HEAD).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("."),
        help="Directory where the submission .zip will be written (default: repo root).",
    )
    parser.add_argument(
        "--name",
        default=DEFAULT_PACKAGE_NAME,
        help=f"Archive stem matching StudentID1_StudentID2_... (default: {DEFAULT_PACKAGE_NAME}).",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip running tools/verify_submission.py after packaging.",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    zip_path = build_submission_zip(
        repo_root,
        args.output_dir.resolve(),
        ref=args.ref,
        package_name=args.name,
        verify=not args.no_verify,
    )
    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"\n[✓] Built clean submission archive: {zip_path} ({size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
